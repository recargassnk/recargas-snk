import base64
import binascii
import csv
import hashlib
import hmac
import io
import json
import logging
import os
import re
import secrets
import sqlite3
import subprocess
import time
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from http.cookies import SimpleCookie
from pathlib import Path
from threading import BoundedSemaphore

from PIL import Image, ImageOps, ImageStat, UnidentifiedImageError
from socketserver import ThreadingMixIn
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from wsgiref.simple_server import WSGIServer, make_server

from catalogo_inicial import ROBUX_INTERNA, ROBUX_USUARIO, TASA_BS, productos

ROOT = Path(__file__).resolve().parent
DATA = Path(os.environ.get("SNK_DATA", ROOT / "data"))
PASSWORD = os.environ.get("SNK_ADMIN_PASSWORD", "")
SECURE = os.environ.get("SNK_SECURE_COOKIE") == "1"
HOURS = 8
FREE_FIRE_LOOKUP = BoundedSemaphore(2)
FREE_FIRE_LOG = logging.getLogger("snk.free_fire")
OCR_WORKER = BoundedSemaphore(1)
OCR_PENDING = BoundedSemaphore(2)
REFERENCE_LABEL = re.compile(
    r"^\W*(?:(?:n[uú]mero|nro\.?|núm\.?|n[°ºo]\.?)\s*(?:de\s+)?)?referencia\b[. :#|—-]*",
    re.IGNORECASE,
)
PAYMENT_ROW_LABEL = re.compile(
    REFERENCE_LABEL.pattern + r"|^\W*(?:(?:n[uú]mero|nro\.?|núm\.?|n[°ºo]\.?)\s*(?:de\s+)?)?operaci[oó]n\b[. :#|—-]*",
    re.IGNORECASE,
)
ORDER_ID_LABEL = re.compile(
    r"^\W*(?:(?:[il]d|n[uú]mero|nro\.?|núm\.?|n[.°ºo]+|n\.2)\s*(?:de\s+)?(?:la\s+)?(?:orden|pedido)"
    r"|order\s+(?:id|number|no\.?))\b[. :#|—-]*",
    re.IGNORECASE,
)
ORDER_ID_NUMBER = re.compile(
    r"([0-9]{10,30})(?:\s*(?:[^\w\s]{1,3}|copiar|copy))?", re.IGNORECASE
)
REFERENCE_NUMBER = re.compile(r"([0-9]{4,24})(?:\s*[^\w\s]{1,3})?")

STORE_IMAGES = {
    "logo": "/logo-navidad.png",
    "portada": "/portadas/inicio.webp",
    "fondo": "/portadas/fondo-tienda.webp",
}
STORE_IMAGE_SLOTS = {path: slot for slot, path in STORE_IMAGES.items()}
GAMES = ("Free Fire", ROBUX_USUARIO, ROBUX_INTERNA, "Roblox", "Blood Strike", "PUBG Mobile", "Mobile Legends", "Fortnite", "Cuentas de streaming", "Otro")


@contextmanager
def database():
    conn = sqlite3.connect(DATA / "catalogo.sqlite3")
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    if len(PASSWORD) < 12:
        raise SystemExit("Configura SNK_ADMIN_PASSWORD con al menos 12 caracteres.")
    DATA.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.executescript("""
          PRAGMA journal_mode=WAL;
          CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, game TEXT NOT NULL,
            description TEXT NOT NULL, usd INTEGER, ves INTEGER, active INTEGER NOT NULL,
            image BLOB, mime TEXT, revision TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, whatsapp TEXT NOT NULL);
          INSERT OR IGNORE INTO settings VALUES (1, '584127270559');
          CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, expires INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS store_images (
            slot TEXT PRIMARY KEY, image BLOB NOT NULL, mime TEXT NOT NULL
          );
          CREATE TABLE IF NOT EXISTS exchange_rate (id INTEGER PRIMARY KEY, cents INTEGER NOT NULL);
          CREATE TABLE IF NOT EXISTS catalog_setup (id INTEGER PRIMARY KEY);
          CREATE TABLE IF NOT EXISTS login_rate (slot INTEGER PRIMARY KEY, attempts INTEGER NOT NULL);
        """)
        setup = db.execute("INSERT OR IGNORE INTO catalog_setup VALUES (1)")
        if setup.rowcount and db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
            db.executemany(
                """INSERT INTO products (name,game,description,usd,ves,active,revision)
                   VALUES (?,?,?,?,?,1,?)""",
                [(*product, secrets.token_hex(8)) for product in reversed(list(productos()))],
            )
        rate_setup = db.execute("INSERT OR IGNORE INTO exchange_rate VALUES (1, ?)", (TASA_BS * 100,))
        if rate_setup.rowcount:
            # Switch original seed prices to conversion. Preserve customized Bs prices.
            db.executemany(
                "UPDATE products SET ves=NULL WHERE name=? AND game=? AND description=? AND usd=? AND ves=?",
                productos(),
            )


class Error(Exception):
    def __init__(self, message, status="400 Bad Request", code=None):
        self.message = message
        self.status = status
        self.code = code


DEFAULT_CSP = "default-src 'self'; connect-src 'self' https://verificar-freefire.recargassnk.workers.dev; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' blob:"
RD_CSP = "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' blob: data:; worker-src blob:; script-src 'self' 'sha256-ZnlG8HhBPq8g2VlXQA1yhMcc9QBUkhhonrt/rrfLGB4=' https://cdn.jsdelivr.net; style-src 'self' 'sha256-oL6JbUWKafPfUcxp0HdN5Qnx/n+69gxtBK0tsEUlpQI='; connect-src 'self' https://cdn.jsdelivr.net https://tessdata.projectnaptha.com"


def respond(start, status, body, mime, extra=(), *, csp=DEFAULT_CSP):
    start(status, [
        ("Content-Type", mime), ("Content-Length", str(len(body))),
        ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
        ("Referrer-Policy", "no-referrer"),
        ("Content-Security-Policy", csp),
        ("Cache-Control", "no-store"), *extra,
    ])
    return [body]


def output(start, value, status="200 OK", extra=()):
    return respond(start, status, json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", extra)


def request_json(env):
    if env.get("CONTENT_TYPE", "").split(";")[0] != "application/json":
        raise Error("Formato de solicitud inválido.")
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        if not 0 < size <= 7_100_000:
            raise Error("La solicitud excede el tamaño permitido.", "413 Payload Too Large")
        body = json.loads(env["wsgi.input"].read(size))
        if isinstance(body, dict):
            return body
    except (ValueError, RecursionError):
        pass
    raise Error("Solicitud inválida.")


def session_hash(env):
    cookie = SimpleCookie()
    cookie.load(env.get("HTTP_COOKIE", ""))
    token = cookie.get("snk_session")
    if token and re.fullmatch(r"[\w-]{43}", token.value):
        return hashlib.sha256((token.value + PASSWORD).encode()).hexdigest()
    return ""


def cookie_header(token, age):
    secure = "; Secure" if SECURE else ""
    return [("Set-Cookie", f"snk_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}")]


def login(env, db, start):
    body = request_json(env)
    password = body.get("password")
    slot = int(time.time()) // 900
    db.execute("DELETE FROM login_rate WHERE slot < ?", (slot,))
    db.execute("INSERT OR IGNORE INTO login_rate VALUES (?, 0)", (slot,))
    if db.execute("SELECT attempts FROM login_rate WHERE slot=?", (slot,)).fetchone()[0] >= 12:
        db.commit()
        return output(start, {"error": "Demasiados intentos. Vuelve a intentar en unos minutos."}, "429 Too Many Requests")
    if not isinstance(password, str) or not hmac.compare_digest(password.encode(), PASSWORD.encode()):
        db.execute("UPDATE login_rate SET attempts=attempts+1 WHERE slot=?", (slot,))
        db.commit()
        return output(start, {"error": "Contraseña incorrecta."}, "401 Unauthorized")
    db.execute("DELETE FROM login_rate")
    db.execute("DELETE FROM sessions WHERE expires <= ?", (time.time(),))
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256((token + PASSWORD).encode()).hexdigest()
    db.execute("INSERT INTO sessions VALUES (?, ?)", (digest, int(time.time()) + HOURS * 3600))
    db.commit()
    return output(start, {"ok": True}, extra=cookie_header(token, HOURS * 3600))


def text_field(body, field, limit, required=False):
    value = body.get(field, "")
    if isinstance(value, str):
        value = value.strip()
        if len(value) <= limit and (value or not required):
            return value
    raise Error("Revisa el nombre, juego o descripción del producto.")


def cents(body, field):
    value = body.get(field, "")
    if value == "":
        return None
    try:
        if isinstance(value, str) and re.fullmatch(r"\d{1,9}(?:[.,]\d{1,2})?", value):
            amount = Decimal(value.replace(",", "."))
            if amount > 0:
                return int(amount * 100)
    except InvalidOperation:
        pass
    raise Error("Ingresa un precio mayor que cero con hasta dos decimales.")


def decode_image(value):
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, TypeError, binascii.Error):
        raise Error("La imagen es inválida.")
    if len(data) > 5 * 1024 * 1024:
        raise Error("La foto puede pesar hasta 5 MB.")
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return data, "image/jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return data, "image/webp"
    raise Error("Sube una imagen JPG, PNG o WebP.")


def receipt_numbers(transcript, label_pattern, number_pattern):
    lines = [line.strip() for line in transcript.splitlines() if line.strip()]
    references = set()
    for index, line in enumerate(lines):
        label = label_pattern.match(line)
        if not label:
            continue
        tail = line[label.end():].strip()
        if not tail and index + 1 < len(lines):
            tail = lines[index + 1]
        number = number_pattern.fullmatch(tail)
        if number:
            references.add(number[1])
    return references


def receipt_number_on_same_row(transcript, label_pattern, number_pattern):
    """Match a receipt label to a numeric word on its visual row."""
    lines = {}
    for record in csv.DictReader(io.StringIO(transcript), delimiter="\t"):
        word = (record.get("text") or "").strip()
        if record.get("level") != "5" or not word:
            continue
        key = tuple(record[name] for name in ("page_num", "block_num", "par_num", "line_num"))
        left, top, width, height = (int(record[name]) for name in ("left", "top", "width", "height"))
        lines.setdefault(key, []).append((left, top, width, height, word))

    numbers = set()
    for key, words in lines.items():
        words.sort()
        prefix = []
        for left, top, width, height, word in words[:6]:
            prefix.append(word)
            if not label_pattern.fullmatch(" ".join(prefix)):
                continue
            center = top + height / 2
            edge = left + width
            for other_key, other_words in lines.items():
                if key[0] != other_key[0]:
                    continue
                for number_left, number_top, _, number_height, candidate in other_words:
                    number_center = number_top + number_height / 2
                    if number_left < edge or abs(number_center - center) > max(height, number_height) * .55:
                        continue
                    match = number_pattern.fullmatch(candidate)
                    if match:
                        numbers.add(match[1])
            break
    return numbers


def read_receipt_number(value, label_pattern, number_pattern):
    busy = Error("El lector está ocupado. Puedes reintentar o escribir el número.",
                 "503 Service Unavailable", "ocr_busy")
    if not OCR_PENDING.acquire(blocking=False):
        raise busy
    try:
        if not OCR_WORKER.acquire(timeout=1):
            raise busy
        try:
            return process_receipt_number(value, label_pattern, number_pattern)
        finally:
            OCR_WORKER.release()
    finally:
        OCR_PENDING.release()


def bdv_receipt_operations(transcript):
    if not re.search(r"pago\s*m[oóée]vil\s*bdv\b", transcript, re.IGNORECASE):
        return set()
    # En el modo disperso, la etiqueta y los dígitos pueden quedar en líneas separadas.
    lines = [line.strip() for line in transcript.splitlines() if line.strip()]
    numbers = set()
    for index, line in enumerate(lines):
        label = re.match(r"operaci[oóée]n\s*[:#]\s*", line, re.IGNORECASE)
        if not label:
            continue
        tail = line[label.end():]
        if not tail and index + 1 < len(lines):
            tail = lines[index + 1]
        # El icono de copiar puede convertirse en uno o varios caracteres de OCR.
        match = re.fullmatch(
            r"([0-9]{12})(?:\s*(?:[\[\]{|'\"(▢□]\S{0,3}|copiar|copy))?",
            tail, re.IGNORECASE,
        )
        if match:
            numbers.add(match[1])
    return numbers


def process_receipt_number(value, label_pattern, number_pattern):
    data, _ = decode_image(value)
    try:
        try:
            with Image.open(io.BytesIO(data)) as source:
                if source.width * source.height > 25_000_000:
                    raise Error("El capture es demasiado grande. Usa una imagen de hasta 25 megapíxeles.")
                image = ImageOps.exif_transpose(source).convert("L")
                limit = 2100 if label_pattern is ORDER_ID_LABEL and image.width >= image.height else 1600
                image.thumbnail((limit, limit), Image.Resampling.LANCZOS)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
            raise Error("No se pudo abrir el capture. Prueba con otra imagen.") from error

        dark_mobile = label_pattern is REFERENCE_LABEL and ImageStat.Stat(image).median[0] < 100
        passes = [(image, "6", dark_mobile, False)]
        if image.height >= image.width * 1.5:
            # Reduce el espacio vacío inferior en capturas verticales.
            upper = image.crop((0, 0, image.width, round(image.height * .68)))
            if label_pattern is REFERENCE_LABEL:
                passes.append((upper, "11", True, False))
            passes.append((upper, "11", True, True))
        passes.append((image, "11", True, True))
        row_label = PAYMENT_ROW_LABEL if label_pattern is REFERENCE_LABEL else label_pattern
        deadline = time.monotonic() + 9
        for scan, mode, enhance, use_positions in passes:
            prepared = io.BytesIO()
            if enhance:
                scan = ImageOps.autocontrast(scan, cutoff=1)
                if ImageStat.Stat(scan).median[0] < 100:
                    scan = ImageOps.invert(scan)
                if max(scan.size) < 1400:
                    scale = 1400 / max(scan.size)
                    scan = scan.resize(tuple(round(side * scale) for side in scan.size), Image.Resampling.LANCZOS)
            scan.save(prepared, format="PNG")
            command = ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", mode]
            if use_positions:
                command.append("tsv")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                result = subprocess.run(
                    command,
                    input=prepared.getvalue(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    timeout=min(3.5, remaining), check=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                )
            except subprocess.TimeoutExpired:
                continue
            transcript = result.stdout.decode("utf-8", errors="replace")
            if label_pattern is REFERENCE_LABEL and not use_positions:
                operations = bdv_receipt_operations(transcript)
                if len(operations) == 1:
                    return operations.pop()
                if len(operations) > 1:
                    break
            references = (receipt_number_on_same_row(transcript, row_label, number_pattern) if use_positions else
                          receipt_numbers(transcript, label_pattern, number_pattern))
            if len(references) == 1:
                return references.pop()
            if len(references) > 1:
                break
    except (OSError, subprocess.SubprocessError) as error:
        raise Error("No se pudo leer el capture ahora. Puedes escribir el número.", "503 Service Unavailable") from error
    raise Error("No encontré el número junto a su etiqueta. Prueba otro capture o escríbelo.", "422 Unprocessable Content")


def product_write(db, body, product_id):
    name = text_field(body, "name", 100, True)
    game = text_field(body, "game", 50, True)
    description = text_field(body, "description", 300)
    if game not in GAMES:
        raise Error("Selecciona un juego de la lista.")
    usd, ves = cents(body, "usd"), cents(body, "ves")
    if usd is None and ves is None:
        raise Error("Ingresa el precio en USDT o en Bs.")
    fields = (name, game, description, usd, ves, int(body.get("active") is True), secrets.token_hex(8))
    if product_id is None:
        product_id = db.execute("""
          INSERT INTO products (name,game,description,usd,ves,active,revision)
          VALUES (?,?,?,?,?,?,?)
        """, fields).lastrowid
    else:
        updated = db.execute("""
          UPDATE products SET name=?,game=?,description=?,usd=?,ves=?,active=?,revision=? WHERE id=?
        """, (*fields, product_id))
        if not updated.rowcount:
            raise Error("El producto ya no existe.", "404 Not Found")
    if body.get("image"):
        db.execute("UPDATE products SET image=?,mime=? WHERE id=?", (*decode_image(body["image"]), product_id))
    elif body.get("removeImage") is True:
        db.execute("UPDATE products SET image=NULL,mime=NULL WHERE id=?", (product_id,))
    return product_id


def catalog(db, admin):
    query = "SELECT id,name,game,description,usd,ves,active,image IS NOT NULL AS photo,revision FROM products"
    if not admin:
        query += " WHERE active=1"
    rate = db.execute("SELECT cents FROM exchange_rate WHERE id=1").fetchone()[0]
    products = []
    for row in db.execute(query + " ORDER BY id DESC"):
        product = dict(row)
        if admin:
            product["vesOverride"] = product["ves"]
        if product["ves"] is None and product["usd"] is not None:
            product["ves"] = (product["usd"] * rate + 50) // 100
        products.append(product)
    whatsapp = db.execute("SELECT whatsapp FROM settings WHERE id=1").fetchone()[0]
    result = {"products": products, "whatsapp": whatsapp, "games": GAMES}
    if admin:
        result["rate"] = rate
    return result


def verify_free_fire(uid):
    if not isinstance(uid, str) or not re.fullmatch(r"[0-9]{5,20}", uid):
        raise Error("Escribe un ID de Free Fire válido, solo números.")
    unavailable = Error("El verificador no está disponible ahora. Puedes confirmar el ID por WhatsApp.",
                        "503 Service Unavailable")

    try:
        endpoint = urlsplit(os.getenv("FREE_FIRE_WORKER_URL", "").strip())
        if (
            endpoint.scheme != "https" or not endpoint.hostname
            or endpoint.username is not None or endpoint.password is not None
            or endpoint.query or endpoint.fragment
        ):
            raise ValueError("URL del Worker no válida")
        url = urlunsplit(endpoint._replace(query=urlencode({"uid": uid})))
    except ValueError as error:
        FREE_FIRE_LOG.warning("Verificador Free Fire: revisa FREE_FIRE_WORKER_URL")
        raise unavailable from error

    if not FREE_FIRE_LOOKUP.acquire(blocking=False):
        raise unavailable
    try:
        request = Request(url, headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=18) as response:
                payload = json.loads(response.read(65_536))
        except HTTPError as error:
            with error:
                if error.code == 429:
                    raise Error("Hay muchas verificaciones. Espera un momento y vuelve a intentar.",
                                "429 Too Many Requests") from error
                if error.code == 404:
                    try:
                        rejected = json.loads(error.read(65_536))
                    except (OSError, ValueError):
                        rejected = None
                    if isinstance(rejected, dict) and rejected.get("status") == "invalid" and rejected.get("uid") == uid:
                        raise Error("No se encontró ese ID para Free Fire LATAM. Revisa el número.",
                                    "422 Unprocessable Content") from error
                FREE_FIRE_LOG.warning("Verificador Free Fire: Cloudflare HTTP=%d", error.code)
                raise unavailable from error
        except (OSError, ValueError) as error:
            FREE_FIRE_LOG.warning("Verificador Free Fire: Cloudflare causa=%s", type(error).__name__)
            raise unavailable from error
    finally:
        FREE_FIRE_LOOKUP.release()

    if (
        not isinstance(payload, dict) or payload.get("success") is not True
        or payload.get("status") != "valid" or payload.get("uid") != uid
    ):
        FREE_FIRE_LOG.warning("Verificador Free Fire: respuesta inesperada de Cloudflare")
        raise unavailable
    nickname, region = payload.get("nickname"), payload.get("region")
    if not isinstance(nickname, str) or not nickname.strip():
        raise unavailable
    return {"id": uid, "nombre": nickname.strip()[:100],
            "region": region.strip()[:12] if isinstance(region, str) else ""}


def fetch_rd_offers(path, query, start):
    uid = parse_qs(query).get("uid", [""])[0]
    if not re.fullmatch(r"[0-9]{5,20}", uid):
        raise Error("Escribe un ID de Free Fire válido, solo números.")
    if path == "/api/free-fire/ofertas-rd":
        endpoint = "https://verificar-ofertas-ff-rd.recargassnk.workers.dev/ofertas"
        params = {"uid": uid}
    else:
        endpoint = "https://verificar-freefire.yordinrecarga.workers.dev/"
        params = {"uid": uid, "region": "us"}

    if not FREE_FIRE_LOOKUP.acquire(blocking=False):
        raise Error("Hay muchas consultas.", "429 Too Many Requests")
    try:
        request = Request(
            endpoint + "?" + urlencode(params),
            headers={"Accept": "application/json", "User-Agent": "RecargasSNK-Render/1.0"},
        )
        with urlopen(request, timeout=12) as response:
            payload = json.loads(response.read(65_536))
        return output(start, payload)
    except HTTPError as error:
        with error:
            FREE_FIRE_LOG.warning("Ofertas RD: ruta=%s upstream_http=%s", path, error.code)
            status = "429 Too Many Requests" if error.code == 429 else "502 Bad Gateway"
            raise Error("La consulta no está disponible.", status) from error
    except (OSError, ValueError) as error:
        cause = getattr(error, "reason", error)
        FREE_FIRE_LOG.warning("Ofertas RD: ruta=%s causa=%s", path, type(cause).__name__)
        raise Error("La consulta no está disponible.", "502 Bad Gateway") from error
    finally:
        FREE_FIRE_LOOKUP.release()


def route(env, start):
    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
    static = {"/": ("index.html", "text/html"), "/admin": ("admin.html", "text/html"),
              "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript")}
    static["/ofertas-rd"] = ("ofertas-rd.html", "text/html")
    if method == "GET" and path in ("/api/free-fire/ofertas-rd", "/api/free-fire/ofertas-cuenta"):
        return fetch_rd_offers(path, env.get("QUERY_STRING", ""), start)
    if method == "POST" and path == "/api/free-fire/verificar-id":
        return output(start, verify_free_fire(request_json(env).get("uid")))
    if method == "POST" and path == "/api/leer-referencia":
        reference = read_receipt_number(request_json(env).get("image"), REFERENCE_LABEL, REFERENCE_NUMBER)
        return output(start, {"referencia": reference})
    if method == "POST" and path == "/api/leer-orden-binance":
        order_id = read_receipt_number(request_json(env).get("image"), ORDER_ID_LABEL, ORDER_ID_NUMBER)
        return output(start, {"orden": order_id})
    if method == "GET" and path in STORE_IMAGE_SLOTS:
        with database() as db:
            image = db.execute(
                "SELECT image,mime FROM store_images WHERE slot=?", (STORE_IMAGE_SLOTS[path],)
            ).fetchone()
        if image:
            return respond(start, "200 OK", image["image"], image["mime"])
    if method == "GET" and path == "/logo-navidad.png":
        logo = ROOT / "public" / "public" / "logo-navidad.png"
        if not logo.is_file():
            raise Error("Logo no encontrado.", "404 Not Found")
        return respond(start, "200 OK", logo.read_bytes(), "image/png")
    icon = re.fullmatch(r"/portadas/(robux-dorado|gold-(?:100|300|500|1000|2000|5000)|ff-(?:110|220|341|451|572|682|792|913|1166|1507|1738|2398|2970|3564|4796|5368|6160|12320|semanal|mensual))\.png", path)
    if method == "GET" and icon:
        filename = icon[1] + ".png"
        asset = ROOT / "public" / "portadas" / filename
        if not asset.is_file():
            asset = ROOT / "public" / "public" / filename
        if not asset.is_file():
            raise Error("Portada no encontrada.", "404 Not Found")
        return respond(start, "200 OK", asset.read_bytes(), "image/png")
    cover = re.fullmatch(r"/portadas/(free-fire|blood-strike|robux|streaming|inicio|fondo-tienda|netflix|disney|paramount|ofertas-rd)\.webp", path)
    if method == "GET" and cover:
        asset = ROOT / "public" / "portadas" / (cover[1] + ".webp")
        if not asset.is_file():
            asset = ROOT / "public" / "public" / (cover[1] + ".webp")
        if not asset.is_file():
            raise Error("Portada no encontrada.", "404 Not Found")
        return respond(start, "200 OK", asset.read_bytes(), "image/webp")
    if method == "GET" and path in static:
        filename, mime = static[path]
        csp = RD_CSP if path == "/ofertas-rd" else DEFAULT_CSP
        return respond(start, "200 OK", (ROOT / "public" / filename).read_bytes(),
                       mime + "; charset=utf-8", csp=csp)
    with database() as db:
        if method == "GET" and path == "/api/free-fire/ofertas-config":
            whatsapp = db.execute("SELECT whatsapp FROM settings WHERE id=1").fetchone()[0]
            return output(start, {"whatsapp": whatsapp})
        if method == "GET" and path == "/api/catalog":
            return output(start, catalog(db, False))
        if method == "POST" and path == "/api/admin/login":
            return login(env, db, start)
        digest = session_hash(env)
        admin = bool(digest and db.execute(
            "SELECT 1 FROM sessions WHERE token=? AND expires>?", (digest, time.time())
        ).fetchone())
        image = re.fullmatch(r"/media/([0-9]{1,15})", path)
        if image and method == "GET":
            row = db.execute("SELECT image,mime,active FROM products WHERE id=?", (int(image[1]),)).fetchone()
            if row and row["image"] and (row["active"] or admin):
                return respond(start, "200 OK", row["image"], row["mime"])
        if path.startswith("/api/admin/"):
            if not admin:
                raise Error("Inicia sesión para continuar.", "401 Unauthorized")
            if method == "GET" and path == "/api/admin/catalog":
                return output(start, catalog(db, True))
            if method == "POST" and path == "/api/admin/logout":
                request_json(env)
                db.execute("DELETE FROM sessions WHERE token=?", (digest,))
                db.commit()
                return output(start, {"ok": True}, extra=cookie_header("", 0))
            image_upload = re.fullmatch(r"/api/admin/store-images/(logo|portada|fondo)", path)
            if method == "PUT" and image_upload:
                image, mime = decode_image(request_json(env).get("image"))
                db.execute(
                    """INSERT INTO store_images (slot,image,mime) VALUES (?,?,?)
                       ON CONFLICT(slot) DO UPDATE SET image=excluded.image, mime=excluded.mime""",
                    (image_upload[1], image, mime),
                )
                db.commit()
                return output(start, {"ok": True})
            if method == "POST" and path == "/api/admin/rate":
                rate = cents(request_json(env), "rate")
                if rate is None:
                    raise Error("Ingresa la tasa en Bs por 1 USDT.")
                db.execute("UPDATE exchange_rate SET cents=? WHERE id=1", (rate,))
                db.commit()
                return output(start, {"ok": True})
            if method == "POST" and path == "/api/admin/settings":
                whatsapp = request_json(env).get("whatsapp", "")
                if not isinstance(whatsapp, str) or not re.fullmatch(r"(?:[1-9][0-9]{7,14})?", whatsapp):
                    raise Error("Escribe el número completo con código de país, solo dígitos.")
                db.execute("UPDATE settings SET whatsapp=? WHERE id=1", (whatsapp,))
                db.commit()
                return output(start, {"ok": True})
            product = re.fullmatch(r"/api/admin/products(?:/([0-9]{1,15}))?", path)
            if product and ((method == "POST" and not product[1]) or (method == "PUT" and product[1])):
                product_id = product_write(db, request_json(env), int(product[1]) if product[1] else None)
                db.commit()
                return output(start, {"id": product_id})
            if product and method == "DELETE" and product[1]:
                request_json(env)
                db.execute("DELETE FROM products WHERE id=?", (int(product[1]),))
                db.commit()
                return output(start, {"ok": True})
    raise Error("Página no encontrada.", "404 Not Found")


def application(env, start):
    try:
        return route(env, start)
    except Error as error:
        payload = {"error": error.message}
        if error.code:
            payload["code"] = error.code
        return output(start, payload, error.status)
    except sqlite3.OperationalError:
        return output(start, {"error": "No se pudo acceder al catálogo. Intenta de nuevo."}, "503 Service Unavailable")


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


if __name__ == "__main__":
    initialize()
    host = os.environ.get("SNK_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    with make_server(host, port, application, server_class=Server) as server:
        print(f"RECARGAS SNK disponible en http://{host}:{port}", flush=True)
        server.serve_forever()
