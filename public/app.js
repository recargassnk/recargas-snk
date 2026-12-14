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

async function api(path, method = "GET", body) {
  const response = await fetch(path, {
    method,
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  const result = await response.json();
  if (!response.ok) {
    throw Object.assign(new Error(result.error || "Ocurrió un error."), { status: response.status });
  }
  return result;
}

async function store() {
  const filter = find("filter");
  const grid = find("products");
  const dialog = find("order-dialog");
  const order = find("order");
  let selected;
  status("store-status", "Cargando catálogo…");
  try {
    const data = await api("/api/catalog");
    const games = [...new Set(data.products.map((product) => product.game))].sort();
    filter.append(...games.map((game) => new Option(game, game)));

    function render() {
      const visible = data.products.filter((product) => !filter.value || product.game === filter.value);
      status("store-status", visible.length ? "" : "Aún no hay recargas disponibles.");
      grid.replaceChildren(...visible.map((product) => {
        const card = element("article", "", "card");
        const media = product.photo ? element("img", "", "card-media") : element("div", product.game, "card-media placeholder");
        if (product.photo) {
          media.src = photoURL(product);
          media.alt = product.game;
          media.loading = "lazy";
        }
        const body = element("div", "", "card-body");
        body.append(element("h3", product.name), element("p", product.game, "muted"));
        if (product.description) body.append(element("p", product.description));
        body.append(element("p", prices(product).join(" · "), "price"));
        if (data.whatsapp) {
          body.append(button("Pedir recarga ↗", "button", () => {
            selected = product;
            order.reset();
            order.elements.currency.replaceChildren(...prices(product).map((item) => new Option(item, item)));
            find("order-product").textContent = product.game + " · " + product.name;
            dialog.showModal();
          }));
        } else {
          body.append(element("small", "Pedidos por WhatsApp próximamente"));
        }
        card.append(media, body);
        return card;
      }));
    }

    filter.addEventListener("change", render);
    find("close-order").addEventListener("click", () => dialog.close());
    order.addEventListener("submit", (event) => {
      event.preventDefault();
      const player = order.elements.player.value.trim();
      if (!player) {
        order.elements.player.focus();
        return;
      }
      const message = [
        "Hola, RECARGAS SNK. Quiero una recarga.",
        "Juego: " + selected.game,
        "Paquete: " + selected.name,
        "Precio: " + order.elements.currency.value,
        "ID o usuario: " + player,
      ].join("\n");
      window.open("https://wa.me/" + data.whatsapp + "?text=" + encodeURIComponent(message), "_blank", "noopener,noreferrer");
      dialog.close();
    });
    render();
  } catch (error) {
    status("store-status", error.message, true);
  }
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
    for (const key of ["usd", "ves"]) editor.elements[key].value = product[key] === null ? "" : (product[key] / 100).toFixed(2);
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

if (document.body.dataset.page === "store") store();
else admin();
