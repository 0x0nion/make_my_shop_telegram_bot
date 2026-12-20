/* SHOPCRM web catalog: загрузка каталога, плашки категорий, сетка карточек.
 * Язык берётся из параметра ?lang= (ru/en/es), дефолт — en.
 * Язык передаёт бот в ссылке на веб-каталог (язык юзера).
 */
"use strict";

const I18N = {
  en: { logo: "▞ CATALOG", all: "All", empty: "No products", loading: "Loading…" },
  ru: { logo: "▞ КАТАЛОГ", all: "Все", empty: "Нет товаров", loading: "Загрузка…" },
  es: { logo: "▞ CATÁLOGO", all: "Todo", empty: "Sin productos", loading: "Cargando…" },
};

const LANGS = ["ru", "en", "es"];
const params = new URLSearchParams(location.search);
const LANG = LANGS.includes(params.get("lang")) ? params.get("lang") : "en";
const T = I18N[LANG];

let catalog = { categories: [], products: [] };
let activeCategory = null; // null — все товары

// --- Инициализация интерфейса ---
document.title = T.logo;
document.getElementById("logo").textContent = T.logo;
document.getElementById("empty-text").textContent = T.empty;
document.getElementById("loading-text").textContent = T.loading;

async function load() {
  try {
    const res = await fetch(`/api/catalog?lang=${LANG}`);
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    catalog = await res.json();
  } catch (e) {
    console.error("Failed to load catalog:", e);
  }
  renderChips();
  renderGrid();
  document.getElementById("loading").classList.add("hidden");
}

// --- Категории ---

// ID категории + все её вложенные подкатегории (по parent_id).
function categoryIdsWithDescendants(categoryId) {
  const ids = new Set([categoryId]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const c of catalog.categories) {
      if (c.parent_id !== null && ids.has(c.parent_id) && !ids.has(c.id)) {
        ids.add(c.id);
        changed = true;
      }
    }
  }
  return ids;
}

function visibleProducts() {
  if (activeCategory === null) {
    return catalog.products;
  }
  const ids = categoryIdsWithDescendants(activeCategory);
  return catalog.products.filter(
    (p) => p.category_id !== null && ids.has(p.category_id)
  );
}

function renderChips() {
  const nav = document.getElementById("chips");
  nav.innerHTML = "";

  const top = catalog.categories.filter((c) => c.parent_id === null);
  const chips = [{ id: null, name: T.all }, ...top];

  for (const c of chips) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip" + (activeCategory === c.id ? " active" : "");
    btn.textContent = c.name;
    btn.addEventListener("click", () => {
      activeCategory = c.id;
      renderChips();
      renderGrid();
    });
    nav.appendChild(btn);
  }
}

// --- Карточки товаров ---

function formatPrice(price) {
  return Number(price).toFixed(2);
}

function makePlaceholder() {
  const div = document.createElement("div");
  div.className = "placeholder";
  div.textContent = "▚";
  return div;
}

function renderGrid() {
  const grid = document.getElementById("grid");
  const products = visibleProducts();
  grid.innerHTML = "";
  document.getElementById("empty").classList.toggle("hidden", products.length > 0);

  for (const p of products) {
    const card = document.createElement("article");
    card.className = "card";

    if (p.image_url) {
      const img = document.createElement("img");
      img.loading = "lazy";
      img.alt = p.name;
      img.src = p.image_url;
      img.addEventListener("error", () => img.replaceWith(makePlaceholder()));
      card.appendChild(img);
    } else {
      card.appendChild(makePlaceholder());
    }

    const name = document.createElement("h2");
    name.className = "card-name";
    name.textContent = p.name;
    card.appendChild(name);

    const price = document.createElement("div");
    price.className = "card-price";
    price.textContent = `${formatPrice(p.price)} ${p.unit}`;
    card.appendChild(price);

    grid.appendChild(card);
  }
}

load();
