"use strict";

const find = (id) => document.getElementById(id);
const money = new Intl.NumberFormat("es-VE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const price = (cents, label) => money.format(cents / 100) + " " + label;
const prices = (product) => [
  product.usd !== null ? price(product.usd, "USDT") : "",
  product.ves !== null ? price(product.ves, "Bs") : "",
].filter(Boolean);

function element(tag, content = "", style = "") {
  const node = document.createElement(tag);
  node.textContent = content;
  node.className = style;
  return node;
}

function button(label, style, action) {
  const node = element("button", label, style);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}

function status(id, message = "", error = false) {
  const node = find(id);
  node.textContent = message;
  node.classList.toggle("error", error);
}

function photoURL(product) {
  return "/media/" + product.id + "?v=" + product.revision;
}

async function consultarFreeFire(uid) {
  const endpoint = new URL("https://verificar-freefire.recargassnk.workers.dev/");
  endpoint.searchParams.set("uid", uid);
  let response;
  let result;
  try {
    response = await fetch(endpoint, {
      credentials: "omit",
      signal: AbortSignal.timeout(19000),
    });
    result = await response.json();
  } catch {
    throw new Error("El verificador no está disponible ahora. Puedes confirmar el ID por WhatsApp.");
  }

  if (!response.ok) {
    throw new Error(result?.error || "No se pudo verificar el ID.");
  }
  if (result?.pendiente === true) return result;
  if (result?.success !== true || result.status !== "valid" || result.uid !== uid ||
      typeof result.nickname !== "string" || !result.nickname.trim()) {
    throw new Error("No se pudo confirmar el nombre del jugador.");
  }
  return { id: uid, nombre: result.nickname, region: result.region };
}

async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  const result = await response.json();
  if (!response.ok) {
    throw Object.assign(new Error(result.error || "Ocurrió un error."), { status: response.status, code: result.code });
  }
  return result;
}

const sections = [
  { id: "free-fire", name: "Free Fire", detail: "Diamantes y membresías", icon: "◆", games: ["Free Fire"] },
  { id: "blood-strike", name: "Blood Strike", detail: "Gold y pases", icon: "ϟ", games: ["Blood Strike"] },
  { id: "robux", name: "Robux", detail: "Por usuario y recarga interna", icon: "⬡",
    games: ["Robux por usuario", "Robux · Recarga interna", "Roblox"] },
  { id: "streaming", name: "Cuentas de streaming", detail: "Planes y suscripciones", icon: "▶",
    games: ["Cuentas de streaming"] },
];

async function store() {
  const categories = find("categories");
  const grid = find("products");
  const title = find("catalog-title");
  const back = find("catalog-back");
  const dialog = find("order-dialog");
  const order = find("order");
  const mobilePayment = find("mobile-payment");
  const binancePayment = find("binance-payment");
  const paymentMethods = find("payment-methods");
  const paymentFeedback = find("payment-feedback");
  function resetReceipt() {
    resetMobileReader?.();
    resetBinanceReader?.();
  }

  const resetMobileReader = setupReceiptReader(order, "receipt", "reference", "receipt-status", "/api/leer-referencia", "referencia");
  const resetBinanceReader = setupReceiptReader(order, "binanceReceipt", "binanceOrder", "binance-reader-status", "/api/leer-orden-binance", "orden");

  function updateAccount() {
    if (!paymentFeedback) return;
    const option = order.elements.paymentAccount.selectedOptions[0];
    find("payment-identity").textContent = option.dataset.identity;
    find("payment-phone").textContent = option.dataset.phone;
    status("payment-feedback", "Envía el comprobante por WhatsApp después de pagar.");
  }


  function updatePayment() {
    const currency = paymentMethods.querySelector(":checked")?.value;
    if (binancePayment) {
      binancePayment.hidden = currency !== "usd";
      binancePayment.disabled = binancePayment.hidden;
      if (!binancePayment.hidden) status("binance-feedback", "Envía el comprobante por WhatsApp después de pagar.");
    }
    if (!mobilePayment) return;
    const isBolivars = currency === "ves";
    mobilePayment.hidden = !isBolivars;
    mobilePayment.disabled = !isBolivars;
    if (isBolivars) updateAccount();
  }
  const freeFireCheck = find("free-fire-verify");
  const verifyButton = find("verify-free-fire");
  const playerField = order.elements.player;
  let verifiedPlayer;
  let lookupRevision = 0;
  let lookupTimer;

  const verificationStatus = find("free-fire-status");

  function showVerification(state = "", message = "", player = null) {
    verificationStatus.dataset.state = state;
    verificationStatus.replaceChildren();
    verifyButton.textContent = state === "loading" ? "Verificando…" : "Verificar ID";

    if (!state) return;

    const icon = element("span", { loading: "", success: "✓", error: "!" }[state], "verification-icon");
    icon.setAttribute("aria-hidden", "true");
    const text = element("span", "", "verification-details");
    text.append(element("strong", message, "verification-title"));
    if (player) {
      text.append(element("span", player.nombre, "verification-name"));
      const region = player.region === "SAC" ? "SUR" : player.region;
      const details = ["ID " + player.id, region && "Región " + region].filter(Boolean);
      text.append(element("span", details.join(" · "), "verification-meta"));
    }
    verificationStatus.append(icon, text);
  }

  function resetPlayerCheck() {
    clearTimeout(lookupTimer);
    lookupRevision++;
    verifiedPlayer = null;
    if (!verifyButton) return;
    verifyButton.disabled = false;
    showVerification();
  }

  async function verifyPlayer() {
    const uid = playerField.value.trim();
    if (freeFireCheck.hidden || verifyButton.disabled || verifiedPlayer?.id === uid) return;
    resetPlayerCheck();
    if (!/^[0-9]{5,20}$/.test(uid)) {
      showVerification("error", "Ingresa un ID de Free Fire de 5 a 20 números.");
      return;
    }
    const current = lookupRevision;
    verifyButton.disabled = true;
    showVerification("loading", "Buscando jugador…");
    try {
      let result;
      const deadline = Date.now() + 40000;
      do {
        result = await consultarFreeFire(uid);
        if (current !== lookupRevision || playerField.value.trim() !== uid) return;
        if (!result.pendiente) break;
        const delay = result.reintentarEn * 1000;
        if (Date.now() + delay > deadline) throw new Error("La verificación está tardando. Vuelve a intentar.");
        showVerification("loading", "Verificando la cuenta…");
        await new Promise((resolve) => setTimeout(resolve, delay));
        if (current !== lookupRevision || playerField.value.trim() !== uid) return;
      } while (result.pendiente);
      verifiedPlayer = result;
      showVerification("success", "Jugador verificado", result);
    } catch (error) {
      if (current === lookupRevision) showVerification("error", error.message);
    } finally {
      if (current === lookupRevision) verifyButton.disabled = false;
    }
  }

  if (verifyButton) {
    playerField.addEventListener("input", () => {
      resetPlayerCheck();
      if (!freeFireCheck.hidden && /^[0-9]{5,20}$/.test(playerField.value.trim())) {
        lookupTimer = setTimeout(verifyPlayer, 1000);
      }
    });
    dialog.addEventListener("close", resetPlayerCheck);
    verifyButton.addEventListener("click", verifyPlayer);
  }
  let selected;

  status("store-status", "Cargando catálogo…");
  try {
    const data = await api("/api/catalog");
    const supportLink = find("footer-whatsapp");
    if (supportLink && data.whatsapp) {
      supportLink.href = "https://wa.me/" + data.whatsapp;
      supportLink.hidden = false;
    }
    const extraGames = [...new Set(data.products.map((product) => product.game))]
      .filter((game) => !sections.some((section) => section.games.includes(game)));
    const groups = sections.concat(extraGames.map((game, index) => ({
      id: "otros-" + index, name: game, detail: "Ver paquetes", icon: "＋", games: [game],
    })));
    const offers = { id: "ofertas-rd", name: "Oferta de diamantes por ID",
      detail: "Free Fire · Verifica tu ID", icon: "💎", href: "/ofertas-rd" };
    const catalogCards = groups.flatMap((group) => group.id === "free-fire" ? [group, offers] : [group]);
    categories.replaceChildren(...catalogCards.map((group) => {
      const card = element("a", "", "category-card");
      card.href = group.href || "#catalogo/" + group.id;
      card.dataset.category = group.id;
      const icon = element("span", group.icon, "category-icon");
      const arrow = element("span", "↗", "category-arrow");
      icon.setAttribute("aria-hidden", "true");
      arrow.setAttribute("aria-hidden", "true");
      card.append(icon, element("h3", group.name), element("p", group.detail), arrow);
      return card;
    }));

    let returningTo;
    function render(focus = false) {
      const group = groups.find((item) => location.hash === "#catalogo/" + item.id);
      title.textContent = group?.name || "Catálogo";
      categories.hidden = Boolean(group);
      back.hidden = !group;
      grid.hidden = !group;
      grid.classList.toggle("free-fire-mobile-grid", group?.id === "free-fire");
      grid.classList.toggle("robux-grid", group?.id === "robux");
      const visible = group ? data.products.filter((product) => group.games.includes(product.game)) : [];
      status("store-status", group && !visible.length ? "Aún no hay paquetes disponibles en esta categoría." : "");
      grid.replaceChildren(...visible.map(renderProduct));
      if (focus && group) {
        returningTo = group.id;
        title.focus({ preventScroll: true });
        find("catalogo").scrollIntoView();
      } else if (focus && returningTo) {
        categories.querySelector('[data-category="' + returningTo + '"]')?.focus({ preventScroll: true });
        find("catalogo").scrollIntoView();
        returningTo = null;
      }
    }

    function renderProduct(product) {
      const card = element("article", "", "card");
      const robux = groups.find((group) => group.id === "robux")?.games.includes(product.game);
      if (robux) card.classList.add("robux-card");
      const streamingCovers = {
        "Netflix": "/portadas/netflix.webp",
        "Disney+": "/portadas/disney.webp",
        "Paramount+": "/portadas/paramount.webp",
      };
      const brand = product.name.split(" · ", 1)[0];
      const gold = product.game === "Blood Strike" &&
        /^(100|300|500|1\.000|2\.000|5\.000) Gold$/.exec(product.name);
      const goldCover = gold && !product.photo ? "/portadas/gold-" + gold[1].replace(".", "") + ".png" : null;
      let freeFireCover = null;
      if (product.game === "Free Fire" && !product.photo) {
        const diamondPackage = /^([0-9.]+) diamantes$/i.exec(product.name);
        if (diamondPackage) {
          freeFireCover = "/portadas/ff-" + diamondPackage[1].replaceAll(".", "") + ".png";
        } else if (product.name === "Membresía semanal") {
          freeFireCover = "/portadas/ff-semanal.png";
        } else if (product.name === "Membresía mensual") {
          freeFireCover = "/portadas/ff-mensual.png";
        }
      }
      const cover = robux ? "/portadas/robux-dorado.png" : goldCover || freeFireCover ||
        (product.photo ? photoURL(product) :
        product.game === "Cuentas de streaming" && Object.hasOwn(streamingCovers, brand)
          ? streamingCovers[brand] : null);
      const media = cover ? element("img", "", "card-media") :
        element("div", product.game, "card-media placeholder");
      if (cover) {
        media.src = cover;
        media.alt = robux || goldCover || freeFireCover ? "" : product.game;
        if (goldCover || freeFireCover) media.classList.add("gold-package-icon");
        media.loading = "lazy";
      }
      const body = element("div", "", "card-body");
      body.append(element("h3", product.name), element("p", product.game, "muted"));
      if (product.description) body.append(element("p", product.description));
      body.append(element("p", prices(product).join(" · "), "price"));
      if (data.whatsapp) {
        body.append(button(product.game === "Cuentas de streaming" ? "Pedir plan ↗" : "Pedir recarga ↗", "button", () => {
          selected = product;
          const streaming = product.game === "Cuentas de streaming";
          order.reset();
          resetReceipt();
          find("player-field").hidden = streaming;
          order.elements.player.required = !streaming;
          resetPlayerCheck();
          if (freeFireCheck) {
            const freeFire = product.game === "Free Fire";
            freeFireCheck.hidden = !freeFire;
            find("player-label").textContent = freeFire ? "ID de Free Fire" : "ID de jugador o usuario";
            playerField.inputMode = freeFire ? "numeric" : "text";
            playerField.maxLength = freeFire ? 20 : 80;
            playerField.pattern = freeFire ? "[0-9]{5,20}" : "";
            if (!freeFire) playerField.removeAttribute("pattern");
          }
          const methods = [
            { id: "ves", name: "Pago Móvil", amount: product.ves, unit: "Bs" },
            { id: "usd", name: "Binance Pay", amount: product.usd, unit: "USDT" },
          ].filter((method) => method.amount !== null);
          paymentMethods.replaceChildren(...methods.map((method, index) => {
            const label = element("label", "", "method-choice");
            const input = element("input");
            input.type = "radio";
            input.name = "currency";
            input.value = method.id;
            input.required = true;
            input.checked = index === 0;
            input.dataset.total = price(method.amount, method.unit);
            const caption = element("span");
            caption.append(element("strong", method.name), element("small", input.dataset.total));
            label.append(input, caption);
            return label;
          }));
          updatePayment();
          find("order-product").textContent = product.game + " · " + product.name;
          dialog.showModal();
          dialog.scrollTop = 0;
        }));
      } else {
        body.append(element("small", "Pedidos por WhatsApp próximamente"));
      }
      card.append(media, body);
      return card;
    }

    window.addEventListener("hashchange", () => render(true));
    find("close-order").addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", resetReceipt);
    paymentMethods.addEventListener("change", () => {
      updatePayment();
      resetReceipt();
    });
    if (paymentFeedback) {
      order.elements.paymentAccount.addEventListener("change", updateAccount);
      const copyAllPaymentDetails = button("Copiar todos los datos", "ghost payment-copy", async () => {
        const bank = mobilePayment.querySelector(".payment-bank strong").textContent.trim();
        const account = order.elements.paymentAccount.selectedOptions[0];
        const total = paymentMethods.querySelector('input[value="ves"]:checked')?.dataset.total;
        if (!account || !total) return;

        const details = [
          "Banco: " + bank,
          "Cédula: " + account.dataset.identity,
          "Teléfono: " + account.dataset.phone.replace(/-/g, ""),
          "Monto: " + total,
        ].join("\n");

        try {
          await navigator.clipboard.writeText(details);
          status("payment-feedback", "Datos de Pago Móvil copiados.");
        } catch {
          status("payment-feedback", "No se pudo copiar todo. Usa los botones de cédula y teléfono.", true);
        }
      });
      paymentFeedback.before(copyAllPaymentDetails);
      mobilePayment.querySelectorAll("[data-copy]").forEach((control) => {
        control.addEventListener("click", async () => {
          const copyingPhone = control.dataset.copy === "payment-phone";
          const value = find(control.dataset.copy).textContent;
          try {
            await navigator.clipboard.writeText(copyingPhone ? value.replace(/-/g, "") : value);
            status("payment-feedback", copyingPhone ? "Teléfono copiado." : "Cédula copiada.");
          } catch {
            status("payment-feedback", "Selecciona el dato y cópialo manualmente.", true);
          }
        });
      });
    }
    if (binancePayment) {
      find("copy-binance-pay").addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(find("binance-pay-id").textContent);
          status("binance-feedback", "Pay ID copiado.");
        } catch {
          status("binance-feedback", "Selecciona el Pay ID y cópialo manualmente.", true);
        }
      });
    }
    order.addEventListener("submit", (event) => {
      event.preventDefault();
      const streaming = selected.game === "Cuentas de streaming";
      const player = order.elements.player.value.trim();
      if (!streaming && !player) {
        order.elements.player.focus();
        return;
      }
      const details = [
        streaming ? "Hola, RECARGAS SNK. Quiero un plan de streaming." : "Hola, RECARGAS SNK. Quiero una recarga.",
        "Categoría: " + selected.game,
        "Paquete: " + selected.name,
        "Precio: " + paymentMethods.querySelector(":checked").dataset.total,
      ];
      if (!streaming) details.push("ID o usuario: " + player);
      if (selected.game === "Free Fire" && verifiedPlayer?.id === player && verifiedPlayer.nombre) {
        details.push("Jugador: " + verifiedPlayer.nombre);
      }
      if (mobilePayment && !mobilePayment.disabled) {
        details.push("Método: Pago Móvil · Cuenta " + order.elements.paymentAccount.value);
        const reference = order.elements.reference?.value.trim();
        if (reference) details.push("Referencia: " + reference);

      }
      if (binancePayment && !binancePayment.hidden) {
        details.push("Método: Binance Pay");
        const orderId = order.elements.binanceOrder?.value.trim();
        if (orderId) details.push("ID de orden: " + orderId);
      }
      const message = details.join("\n");
      window.open("https://wa.me/" + data.whatsapp + "?text=" + encodeURIComponent(message), "_blank", "noopener,noreferrer");
      dialog.close();
    });
    render(Boolean(location.hash.startsWith("#catalogo/")));
  } catch (error) {
    status("store-status", error.message, true);
  }
}

async function scanReceipt(endpoint, image, isCurrent, feedback) {
  for (let attempt = 0; attempt < 3 && isCurrent(); attempt++) {
    try {
      return await api(endpoint, "POST", { image });
    } catch (error) {
      if (error.code !== "ocr_busy" || attempt === 2) throw error;
      if (!isCurrent()) return;
      status(feedback, "Esperando turno para leer la captura…");
      await new Promise((resolve) => setTimeout(resolve, 1200 * (attempt + 1) + Math.random() * 350));
    }
  }
}

function setupReceiptReader(form, fileName, valueName, feedback, endpoint, key) {
  const capture = form.elements[fileName];
  const field = form.elements[valueName];
  if (!capture || !field) return;
  let revision = 0;

  function reset() {
    revision++;
    status(feedback);
  }

  field.addEventListener("input", reset);
  capture.addEventListener("change", async () => {
    reset();
    const current = revision;
    const file = capture.files[0];
    if (!file) return;
    field.value = "";
    if (file.size > 5 * 1024 * 1024) {
      status(feedback, "La captura puede pesar hasta 5 MB.", true);
      return;
    }
    status(feedback, "Leyendo captura…");
    try {
      const image = await readFile(file);
      if (current !== revision) return;
      const result = await scanReceipt(endpoint, image, () => current === revision, feedback);
      if (!result || current !== revision) return;
      field.value = result[key];
      status(feedback, "Número leído. Revísalo antes de enviar.");
    } catch (error) {
      if (current === revision) {
        capture.value = "";
        status(feedback, error.message, true);
      }
    }
  });
  return reset;
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = () => reject(new Error("No se pudo leer la foto."));
    reader.readAsDataURL(file);
  });
}

async function admin() {
  const login = find("login");
  const editor = find("editor");
  const settings = find("settings");
  const rateForm = find("rate-form");
  const storeImageForm = find("store-image-form");
  const preview = find("photo-preview");
  let editing = null;
  let previewURL;

  function showPreview(url) {
    if (previewURL) URL.revokeObjectURL(previewURL);
    previewURL = url?.startsWith("blob:") ? url : null;
    preview.hidden = !url;
    if (url) preview.src = url;
    else preview.removeAttribute("src");
  }

  function edit(product = null) {
    editing = product;
    editor.reset();
    find("editor-title").textContent = product ? "Editar producto" : "Nuevo producto";
    find("cancel-edit").hidden = !product;
    find("remove-photo").hidden = !product?.photo;
    status("editor-status");
    showPreview(product?.photo ? photoURL(product) : null);
    if (!product) return;
    for (const key of ["name", "game", "description"]) editor.elements[key].value = product[key];
    editor.elements.usd.value = product.usd === null ? "" : (product.usd / 100).toFixed(2);
    const fixedBs = "vesOverride" in product ? product.vesOverride : product.ves;
    editor.elements.ves.value = fixedBs == null ? "" : (fixedBs / 100).toFixed(2);
    editor.elements.active.checked = Boolean(product.active);
    editor.scrollIntoView({ block: "nearest" });
    editor.elements.name.focus({ preventScroll: true });
  }

  function view(loggedIn) {
    find("login-box").hidden = loggedIn;
    find("dashboard").hidden = !loggedIn;
  }

  function onError(error, target) {
    if (error.status === 401 && target !== "admin-status") {
      view(false);
      status("admin-status", error.message, true);
      return;
    }
    status(target, error.message, true);
  }

  async function refresh() {
    const data = await api("/api/admin/catalog");
    if (!editor.elements.game.options.length) {
      editor.elements.game.append(...data.games.map((game) => new Option(game, game)));
      settings.elements.whatsapp.value = data.whatsapp;
    }
    if (rateForm && data.rate !== undefined) rateForm.elements.rate.value = (data.rate / 100).toFixed(2);
    find("product-count").textContent = data.products.length;
    const rows = data.products.map((product) => {
      const row = element("article", "", "admin-row");
      const thumb = product.photo ? element("img", "", "thumb") : element("div", "", "thumb");
      if (product.photo) {
        thumb.src = photoURL(product);
        thumb.alt = "";
      }
      const details = element("div");
      details.append(element("strong", product.name), element("p", prices(product).join(" · "), "price"));
      details.append(element("small", product.game + (product.active ? " · Visible" : " · Oculto")));
      const actions = element("div", "", "row-actions");
      actions.append(button("Editar", "ghost", () => edit(product)), button("Eliminar", "ghost", async (event) => {
        if (!window.confirm("¿Eliminar «" + product.name + "» del catálogo?")) return;
        event.currentTarget.disabled = true;
        try {
          await api("/api/admin/products/" + product.id, "DELETE", {});
          if (editing?.id === product.id) edit();
          await refresh();
          status("admin-status", "Producto eliminado.");
        } catch (error) {
          onError(error, "editor-status");
        }
      }));
      row.append(thumb, details, actions);
      return row;
    });
    find("admin-products").replaceChildren(...(rows.length ? rows : [element("p", "Agrega tu primer producto desde el formulario.", "muted")]));
    view(true);
  }

  function submit(form, target, task) {
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const submitter = event.submitter || form.querySelector("button");
      submitter.disabled = true;
      status(target);
      try {
        await task();
      } catch (error) {
        onError(error, target);
      } finally {
        submitter.disabled = false;
      }
    });
  }

  submit(login, "admin-status", async () => {
    await api("/api/admin/login", "POST", { password: login.elements.password.value });
    login.reset();
    await refresh();
  });

  submit(editor, "editor-status", async () => {
    const productId = editing?.id;
    const fields = editor.elements;
    const values = Object.fromEntries(["name", "game", "description", "usd", "ves"].map((key) => [key, fields[key].value.trim()]));
    values.active = fields.active.checked;
    values.removeImage = fields.removeImage.checked;
    const file = fields.photo.files[0];
    if (file) {
      if (file.size > 5 * 1024 * 1024) throw new Error("La foto puede pesar hasta 5 MB.");
      values.image = await readFile(file);
    }
    await api("/api/admin/products" + (productId ? "/" + productId : ""), productId ? "PUT" : "POST", values);
    if (editing?.id === productId) edit();
    await refresh();
    status("editor-status", "Producto guardado.");
  });

  if (rateForm) {
    if (storeImageForm) {
    const paths = {
      logo: "/logo-navidad.png",
      portada: "/portadas/inicio.webp",
      fondo: "/portadas/fondo-tienda.webp",
    };
    const { slot, photo } = storeImageForm.elements;
    const imagePreview = find("store-image-preview");
    let selectionURL;

    function showStoreImage() {
      if (selectionURL) URL.revokeObjectURL(selectionURL);
      selectionURL = photo.files[0] ? URL.createObjectURL(photo.files[0]) : null;
      imagePreview.src = selectionURL || paths[slot.value] + "?preview=" + Date.now();
    }

    slot.addEventListener("change", () => {
      photo.value = "";
      status("store-image-status");
      showStoreImage();
    });
    photo.addEventListener("change", showStoreImage);
    showStoreImage();

    submit(storeImageForm, "store-image-status", async () => {
      const selectedSlot = slot.value;
      const file = photo.files[0];
      if (!file) throw new Error("Selecciona una imagen.");
      if (file.size > 5 * 1024 * 1024) throw new Error("La foto puede pesar hasta 5 MB.");
      const image = await readFile(file);
      await api("/api/admin/store-images/" + selectedSlot, "PUT", { image });
      if (slot.value === selectedSlot && photo.files[0] === file) {
        photo.value = "";
        showStoreImage();
      }
      status("store-image-status", "Imagen guardada. Ya se muestra en la tienda.");
    });
  }

  submit(rateForm, "rate-status", async () => {
      await api("/api/admin/rate", "POST", { rate: rateForm.elements.rate.value.trim() });
      await refresh();
      status("rate-status", "Tasa guardada. Precios automáticos actualizados.");
    });
  }

  submit(settings, "settings-status", async () => {
    const whatsapp = settings.elements.whatsapp.value.trim();
    await api("/api/admin/settings", "POST", { whatsapp });
    status("settings-status", "Número guardado.");
  });

  find("cancel-edit").addEventListener("click", () => edit());
  editor.elements.photo.addEventListener("change", () => {
    const file = editor.elements.photo.files[0];
    showPreview(file ? URL.createObjectURL(file) : editing?.photo ? photoURL(editing) : null);
  });
  find("logout").addEventListener("click", async () => {
    try {
      await api("/api/admin/logout", "POST", {});
      edit();
      view(false);
      status("admin-status", "Sesión cerrada.");
    } catch (error) {
      if (error.status === 401) view(false);
      onError(error, "admin-status");
    }
  });

  try {
    await refresh();
  } catch (error) {
    view(false);
    if (error.status !== 401) onError(error, "admin-status");
  }
}

function showGroupInvite() {
  const dialog = find("group-invite");
  if (!dialog || typeof dialog.showModal !== "function") return;
  const key = "snk-group-invite-seen";

  try {
    if (sessionStorage.getItem(key)) return;
    sessionStorage.setItem(key, "1");
  } catch {
    // The invitation is still accessible if session storage is blocked.
  }

  find("group-invite-join").addEventListener("click", () => dialog.close());
  dialog.showModal();
}

if (document.body.dataset.page === "store") {
  showGroupInvite();
  store();
} else {
  admin();
}
