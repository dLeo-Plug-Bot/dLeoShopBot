let allProducts = [];
let activeCategory = "All";

function showPage(page) {
  document.querySelectorAll(".page").forEach(function (section) {
    section.classList.remove("active");
  });

  document.querySelectorAll(".nav-btn").forEach(function (button) {
    button.classList.remove("active");
  });

  const pageEl = document.getElementById("page-" + page);
  const btnEl = document.querySelector('[data-page="' + page + '"]');

  if (pageEl) pageEl.classList.add("active");
  if (btnEl) btnEl.classList.add("active");

  window.scrollTo({ top: 0, behavior: "smooth" });
}

function escapeHtml(text) {
  return String(text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatPrice(price) {
  return "₦" + Number(price || 0).toLocaleString("en-NG");
}

function getProductGrid() {
  const firstCard = document.querySelector(".card");
  return firstCard ? firstCard.parentElement : null;
}

function renderCategories() {
  const firstChip = document.querySelector(".chip");
  if (!firstChip) return;

  const chipBox = firstChip.parentElement;
  const categories = ["All", ...new Set(allProducts.map(p => p.category || "Other"))];

  chipBox.innerHTML = categories.map(function (cat) {
    return `<button class="chip ${cat === activeCategory ? "active" : ""}" data-category="${escapeHtml(cat)}">${escapeHtml(cat)}</button>`;
  }).join("");

  chipBox.querySelectorAll(".chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      activeCategory = chip.dataset.category;
      renderCategories();
      renderProducts();
    });
  });
}

function renderProducts() {
  const grid = getProductGrid();
  if (!grid) return;

  const searchInput = document.querySelector(".search");
  const searchText = searchInput ? searchInput.value.toLowerCase().trim() : "";

  const filtered = allProducts.filter(function (p) {
    const categoryOk = activeCategory === "All" || p.category === activeCategory;
    const searchOk = !searchText ||
      String(p.title || "").toLowerCase().includes(searchText) ||
      String(p.category || "").toLowerCase().includes(searchText);
    return categoryOk && searchOk;
  });

  if (!filtered.length) {
    grid.innerHTML = `<div class="card"><h3>No product found</h3><p>Try another search or category.</p></div>`;
    return;
  }

  grid.innerHTML = filtered.map(function (p) {
    const stock = Number(p.stock || 0);
    const soldOut = stock <= 0;

    return `
      <div class="card">
        <p>${escapeHtml(p.category || "Other")}</p>
        <h3>${escapeHtml(p.title)}</h3>
        <p><strong>${formatPrice(p.price)}</strong></p>
        <p>${soldOut ? "Out of stock" : stock + " available"}</p>
        <button ${soldOut ? "disabled" : ""} onclick="buyProduct(${Number(p.id)})">
          ${soldOut ? "Sold Out" : "Buy Now"}
        </button>
      </div>
    `;
  }).join("");
}

function buyProduct(productId) {
  const product = allProducts.find(p => Number(p.id) === Number(productId));
  if (!product) return;
  alert(product.title + " - " + formatPrice(product.price) + "\n\nLogin/wallet checkout na next step.");
}

async function loadProducts() {
  const grid = getProductGrid();
  if (grid) grid.innerHTML = `<div class="card"><h3>Loading products...</h3></div>`;

  try {
    const res = await fetch("/api/products");
    const data = await res.json();

    if (!data.ok) throw new Error(data.error || "Could not load products");

    allProducts = data.products || [];
    renderCategories();
    renderProducts();
  } catch (err) {
    if (grid) {
      grid.innerHTML = `<div class="card"><h3>Could not load products</h3><p>${escapeHtml(err.message)}</p></div>`;
    }
  }
}

const searchInput = document.querySelector(".search");
if (searchInput) {
  searchInput.addEventListener("input", renderProducts);
}

loadProducts();
