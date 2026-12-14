"""Catálogo inicial de RECARGAS SNK, con precios expresados en céntimos."""

TASA_BS = 1120
ROBUX_USUARIO = "Robux por usuario"
ROBUX_INTERNA = "Robux · Recarga interna"

FREE_FIRE = (
    ("110 diamantes", "100 + 10 de bono", 74),
    ("220 diamantes", "", 150),
    ("341 diamantes", "310 + 31 de bono", 227),
    ("451 diamantes", "", 299),
    ("572 diamantes", "520 + 52 de bono", 378),
    ("682 diamantes", "", 452),
    ("792 diamantes", "", 527),
    ("913 diamantes", "", 605),
    ("1.166 diamantes", "1.060 + 106 de bono", 703),
    ("1.507 diamantes", "", 928),
    ("1.738 diamantes", "", 1083),
    ("2.398 diamantes", "2.180 + 218 de bono", 1386),
    ("2.970 diamantes", "", 1756),
    ("3.564 diamantes", "", 2078),
    ("4.796 diamantes", "", 2762),
    ("5.368 diamantes", "", 3142),
    ("6.160 diamantes", "5.600 + 560 de bono", 3611),
    ("12.320 diamantes", "", 7221),
    ("Membresía semanal", "340 diamantes", 215),
    ("Membresía mensual", "1.800 diamantes", 1020),
)

POR_USUARIO = (
    ("100 Robux", "18+ / U18", 103),
    ("200 Robux", "18+ / U18", 198),
    ("400 Robux", "18+ / U18", 391),
    ("500 Robux", "18+ / U18", 466),
    ("800 Robux (18+)", "", 753),
    ("800 Robux (U18)", "", 774),
    ("1.000 Robux", "18+ / U18", 946),
    ("1.500 Robux", "18+ / U18", 1419),
    ("1.700 Robux", "18+", 1631),
    ("2.000 Robux", "", 1875),
    ("2.500 Robux", "18+ / U18", 2365),
    ("4.500 Robux", "18+ / U18", 4258),
    ("5.000 Robux (U18)", "", 4426),
    ("5.000 Robux (18+)", "", 4732),
)

INTERNA = (
    ("40 Robux", "", 56),
    ("80 Robux", "", 114),
    ("400 Robux", "", 573),
    ("800 Robux", "", 1148),
    ("1.200 Robux", "", 1723),
    ("1.700 Robux", "", 2297),
    ("3.150 Robux", "", 4021),
    ("4.500 Robux", "", 5744),
    ("10.000 Robux", "", 11490),
    ("22.500 Robux", "", 22981),
)


BLOOD_STRIKE = (
    ("100 Gold", "+5 de bono", 83),
    ("300 Gold", "+20 de bono", 249),
    ("500 Gold", "+40 de bono", 416),
    ("1.000 Gold", "+100 de bono", 832),
    ("2.000 Gold", "+260 de bono", 1663),
    ("5.000 Gold", "+800 de bono", 4157),
)

STREAMING = (
    ("Netflix · 1 perfil", "", 410),
    ("Netflix · Cuenta completa", "", 1612),
    ("Disney+ · Cuenta completa", "", 1500),
    ("Disney+ · Pantalla individual", "", 380),
    ("Paramount+", "", 380),
)


def productos():
    for grupo, paquetes in (
        ("Free Fire", FREE_FIRE),
        ("Blood Strike", BLOOD_STRIKE),
        (ROBUX_USUARIO, POR_USUARIO),
        (ROBUX_INTERNA, INTERNA),
        ("Cuentas de streaming", STREAMING),
    ):
        for nombre, descripcion, usd in paquetes:
            yield nombre, grupo, descripcion, usd, usd * TASA_BS
