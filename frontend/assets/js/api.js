/**
 * GlowCart REST API Client
 * Routes via reverse proxy prefixes (/api/products, /api/inventory, /api/orders)
 * across Local Gateway, Docker Compose, and Kubernetes.
 */

const GlowAPI = (() => {
  const BASE = {
    products: "/api/products",
    inventory: "/api/inventory",
    orders: "/api/orders",
  };

  function getToken() {
    return localStorage.getItem("glowcart_token") || "";
  }

  function getUser() {
    try {
      const raw = localStorage.getItem("glowcart_user");
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  function saveAuth(token, user) {
    localStorage.setItem("glowcart_token", token);
    localStorage.setItem("glowcart_user", JSON.stringify(user));
  }

  function clearAuth() {
    localStorage.removeItem("glowcart_token");
    localStorage.removeItem("glowcart_user");
  }

  async function request(service, path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.body && !(options.body instanceof FormData)) {
      headers["Content-Type"] = "application/json";
    }
    const token = getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const res = await fetch(`${BASE[service]}${path}`, {
      ...options,
      headers,
    });

    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }

    if (!res.ok) {
      if (res.status === 401 && token && !path.startsWith("/auth/login")) {
        clearAuth();
      }
      const message = data.detail || data.message || `Request failed (${res.status})`;
      const err = new Error(message);
      err.status = res.status;
      throw err;
    }
    return data;
  }

  return {
    getToken,
    getUser,
    saveAuth,
    clearAuth,

    // Product Service
    getCategories: () => request("products", "/categories"),
    createCategory: (payload) => request("products", "/categories", { method: "POST", body: JSON.stringify(payload) }),
    deleteCategory: (id) => request("products", `/categories/${id}`, { method: "DELETE" }),

    getProducts: (params = {}) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      });
      const query = qs.toString() ? `?${qs.toString()}` : "";
      return request("products", `/products${query}`);
    },
    getProduct: (id) => request("products", `/products/${id}`),
    createProduct: (payload) => request("products", "/products", { method: "POST", body: JSON.stringify(payload) }),
    updateProduct: (id, payload) => request("products", `/products/${id}`, { method: "PUT", body: JSON.stringify(payload) }),
    deleteProduct: (id) => request("products", `/products/${id}`, { method: "DELETE" }),

    // Inventory Service
    getInventory: () => request("inventory", "/inventory"),
    getLowStock: () => request("inventory", "/inventory/low-stock"),
    getTransactions: (productId = "") =>
      request("inventory", productId ? `/inventory/transactions?product_id=${productId}` : "/inventory/transactions"),
    stockIn: (payload) => request("inventory", "/inventory/stock-in", { method: "POST", body: JSON.stringify(payload) }),
    stockOut: (payload) => request("inventory", "/inventory/stock-out", { method: "POST", body: JSON.stringify(payload) }),

    // Order & Auth Service
    register: (payload) => request("orders", "/auth/register", { method: "POST", body: JSON.stringify(payload) }),
    login: (payload) => request("orders", "/auth/login", { method: "POST", body: JSON.stringify(payload) }),
    me: () => request("orders", "/auth/me"),

    getCart: () => request("orders", "/cart"),
    addToCart: (productId, quantity = 1) =>
      request("orders", "/cart/items", { method: "POST", body: JSON.stringify({ product_id: productId, quantity }) }),
    updateCartItem: (productId, quantity) =>
      request("orders", `/cart/items/${productId}`, { method: "PUT", body: JSON.stringify({ quantity }) }),
    removeCartItem: (productId) => request("orders", `/cart/items/${productId}`, { method: "DELETE" }),
    clearCart: () => request("orders", "/cart", { method: "DELETE" }),

    checkout: (payload) => request("orders", "/orders/checkout", { method: "POST", body: JSON.stringify(payload) }),
    getMyOrders: () => request("orders", "/orders"),
    getOrder: (id) => request("orders", `/orders/${id}`),
    getAdminOrders: () => request("orders", "/admin/orders"),
    updateOrderStatus: (id, status) =>
      request("orders", `/admin/orders/${id}/status`, { method: "PATCH", body: JSON.stringify({ status }) }),
  };
})();
