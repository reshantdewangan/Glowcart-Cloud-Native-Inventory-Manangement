/**
 * Shared UI chrome (navbar, footer, toasts, product cards, auth guards) for GlowCart.
 */

const GlowUI = (() => {
  function money(value) {
    return `$${Number(value || 0).toFixed(2)}`;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function toast(message, type = "success") {
    let box = document.getElementById("gc-toast-box");
    if (!box) {
      box = document.createElement("div");
      box.id = "gc-toast-box";
      box.className = "gc-toast-box";
      document.body.appendChild(box);
    }
    const el = document.createElement("div");
    el.className = `gc-toast ${type}`;
    el.textContent = message;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3400);
  }

  function stockBadge(product) {
    const qty = Number(product.available_quantity || 0);
    if (qty <= 0) {
      return `<span class="gc-badge-stock bg-danger-subtle text-danger">Out of Stock</span>`;
    }
    if (product.is_low_stock) {
      return `<span class="gc-badge-stock bg-warning-subtle text-warning-emphasis">Only ${qty} left</span>`;
    }
    return `<span class="gc-badge-stock bg-success-subtle text-success">In Stock (${qty})</span>`;
  }

  function renderProductCard(product) {
    const hasDiscount = product.discount_price !== null && product.discount_price !== undefined;
    const priceHtml = hasDiscount
      ? `<span class="fw-bold text-dark">${money(product.discount_price)}</span>
         <span class="text-muted text-decoration-line-through small ms-1">${money(product.price)}</span>`
      : `<span class="fw-bold text-dark">${money(product.price)}</span>`;

    const saleBadge = hasDiscount ? `<span class="gc-badge-sale">SAVE</span>` : "";
    const outOfStock = Number(product.available_quantity || 0) <= 0;

    return `
      <div class="col-12 col-sm-6 col-lg-3">
        <div class="gc-card h-100 d-flex flex-column">
          <a href="/product-detail.html?id=${product.id}" class="gc-product-img-wrap">
            <img src="${escapeHtml(product.image_url)}" alt="${escapeHtml(product.name)}" loading="lazy" />
            ${stockBadge(product)}
            ${saleBadge}
          </a>
          <div class="p-3 d-flex flex-column flex-grow-1">
            <div class="d-flex justify-content-between align-items-center mb-1">
              <small class="text-uppercase fw-semibold" style="color:var(--gc-rose-dark); font-size:0.72rem;">
                ${escapeHtml(product.category_name)}
              </small>
              <small class="text-muted">${escapeHtml(product.size_volume)}</small>
            </div>
            <a href="/product-detail.html?id=${product.id}" class="text-dark fw-semibold mb-1">
              ${escapeHtml(product.name)}
            </a>
            <small class="text-muted mb-2">${escapeHtml(product.brand)} &bull; ${escapeHtml(product.skin_type)}</small>
            <div class="mt-auto pt-2 d-flex align-items-center justify-content-between">
              <div>${priceHtml}</div>
              <button
                class="btn btn-sm ${outOfStock ? "btn-outline-secondary" : "btn-gc"}"
                ${outOfStock ? "disabled" : ""}
                onclick="GlowUI.quickAdd(${product.id})"
              >
                ${outOfStock ? "Sold Out" : "+ Add"}
              </button>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  async function quickAdd(productId) {
    if (!GlowAPI.getToken()) {
      toast("Please sign in to add items to your bag.", "error");
      setTimeout(() => {
        window.location.href = `/auth.html?next=${encodeURIComponent(window.location.pathname + window.location.search)}`;
      }, 700);
      return;
    }
    try {
      const cart = await GlowAPI.addToCart(productId, 1);
      updateCartBadge(cart.total_quantity);
      toast("Added to your GlowCart bag!");
    } catch (err) {
      toast(err.message, "error");
    }
  }

  async function updateCartBadge(knownCount = null) {
    const badge = document.getElementById("gc-cart-count");
    if (!badge) return;
    if (knownCount !== null) {
      badge.textContent = String(knownCount);
      badge.classList.toggle("d-none", Number(knownCount) <= 0);
      return;
    }
    if (!GlowAPI.getToken()) {
      badge.classList.add("d-none");
      return;
    }
    try {
      const cart = await GlowAPI.getCart();
      badge.textContent = String(cart.total_quantity);
      badge.classList.toggle("d-none", Number(cart.total_quantity) <= 0);
    } catch {
      badge.classList.add("d-none");
    }
  }

  function renderNavbar(activeKey = "") {
    const user = GlowAPI.getUser();
    const navTarget = document.getElementById("gc-navbar");
    if (!navTarget) return;

    const isAdmin = user && user.role === "admin";
    const userSection = user
      ? `
        <div class="dropdown">
          <button class="btn btn-gc-outline btn-sm dropdown-toggle" data-bs-toggle="dropdown">
            ${escapeHtml(user.full_name.split(" ")[0])} (${escapeHtml(user.role)})
          </button>
          <ul class="dropdown-menu dropdown-menu-end shadow-sm">
            <li><a class="dropdown-item" href="/orders.html">My Orders</a></li>
            ${isAdmin ? `<li><a class="dropdown-item" href="/admin-dashboard.html">Admin Dashboard</a></li>` : ""}
            <li><hr class="dropdown-divider"></li>
            <li><button class="dropdown-item text-danger" id="gc-logout-btn">Sign Out</button></li>
          </ul>
        </div>
      `
      : `<a href="/auth.html" class="btn btn-gc btn-sm">Sign In / Register</a>`;

    navTarget.innerHTML = `
      <nav class="navbar navbar-expand-lg gc-navbar py-2">
        <div class="container">
          <a class="navbar-brand gc-brand" href="/index.html">Glow<span>Cart</span></a>
          <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#gcNavMenu">
            <span class="navbar-toggler-icon"></span>
          </button>
          <div class="collapse navbar-collapse" id="gcNavMenu">
            <ul class="navbar-nav me-auto mb-2 mb-lg-0 ms-lg-3 gap-lg-2">
              <li class="nav-item"><a class="nav-link ${activeKey === "home" ? "active" : ""}" href="/index.html">Home</a></li>
              <li class="nav-item"><a class="nav-link ${activeKey === "products" ? "active" : ""}" href="/products.html">Shop All</a></li>
              <li class="nav-item"><a class="nav-link" href="/products.html?category=Skincare">Skincare</a></li>
              <li class="nav-item"><a class="nav-link" href="/products.html?category=Haircare">Haircare</a></li>
              <li class="nav-item"><a class="nav-link" href="/products.html?category=Body%20Care">Body Care</a></li>
              <li class="nav-item"><a class="nav-link" href="/products.html?category=Fragrances">Fragrances</a></li>
              ${isAdmin ? `<li class="nav-item"><a class="nav-link fw-semibold ${activeKey === "admin" ? "active" : ""}" href="/admin-dashboard.html">Admin</a></li>` : ""}
            </ul>
            <div class="d-flex align-items-center gap-3">
              <a href="/cart.html" class="btn btn-light border rounded-pill btn-sm position-relative px-3">
                Bag
                <span id="gc-cart-count" class="badge rounded-pill ms-1 d-none" style="background:var(--gc-rose);">0</span>
              </a>
              ${userSection}
            </div>
          </div>
        </div>
      </nav>
    `;

    const logoutBtn = document.getElementById("gc-logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", () => {
        GlowAPI.clearAuth();
        toast("Signed out successfully.");
        setTimeout(() => {
          window.location.href = "/index.html";
        }, 400);
      });
    }
    updateCartBadge();
  }

  function renderAdminSubnav(activePage) {
    const el = document.getElementById("gc-admin-subnav");
    if (!el) return;
    el.innerHTML = `
      <div class="nav gc-admin-nav mb-4">
        <a class="nav-link ${activePage === "dashboard" ? "active" : ""}" href="/admin-dashboard.html">Overview</a>
        <a class="nav-link ${activePage === "products" ? "active" : ""}" href="/admin-products.html">Products &amp; Categories</a>
        <a class="nav-link ${activePage === "inventory" ? "active" : ""}" href="/admin-inventory.html">Inventory &amp; Stock</a>
        <a class="nav-link ${activePage === "orders" ? "active" : ""}" href="/admin-orders.html">Customer Orders</a>
      </div>
    `;
  }

  function renderFooter() {
    const footer = document.getElementById("gc-footer");
    if (!footer) return;
    footer.innerHTML = `
      <footer class="gc-footer">
        <div class="container d-flex flex-column flex-md-row justify-content-between align-items-center gap-2">
          <div>
            <strong class="font-serif text-dark">GlowCart</strong> &mdash; Cloud-Native Cosmetics E-Commerce Platform
          </div>
          <div class="small">
            Microservices Architecture &bull; FastAPI &bull; PostgreSQL &bull; Docker &bull; Kubernetes HPA &bull; Prometheus
          </div>
        </div>
      </footer>
    `;
  }

  function requireAuth(adminOnly = false) {
    const user = GlowAPI.getUser();
    if (!GlowAPI.getToken() || !user) {
      window.location.href = `/auth.html?next=${encodeURIComponent(window.location.pathname)}`;
      return null;
    }
    if (adminOnly && user.role !== "admin") {
      toast("Admin access required.", "error");
      setTimeout(() => {
        window.location.href = "/index.html";
      }, 800);
      return null;
    }
    return user;
  }

  return {
    money,
    escapeHtml,
    toast,
    stockBadge,
    renderProductCard,
    quickAdd,
    updateCartBadge,
    renderNavbar,
    renderAdminSubnav,
    renderFooter,
    requireAuth,
  };
})();
