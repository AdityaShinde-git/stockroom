const currency = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" });
const byId = (id) => document.getElementById(id);
const state = {
  products: [],
  orders: [],
  movements: [],
  suppliers: [],
  purchaseOrders: [],
  productFilter: "all",
  productSearch: "",
  orderSearch: "",
};

async function request(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail || "Request failed");
  return payload;
}

function escapeHTML(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function dateLabel(value) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(parsed);
}

function statusFor(product) {
  if (product.stock_quantity <= 0) return { text: "Out of stock", className: "status-out" };
  if (product.stock_quantity <= product.reorder_level) return { text: "Low stock", className: "status-low" };
  return { text: "In stock", className: "status-in" };
}

function productAvatar(name) {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  return escapeHTML(parts.slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "?");
}

function productRows(products, includeReorder = true) {
  const columns = includeReorder ? 7 : 6;
  if (!products.length) {
    return `<tr><td class="empty-cell" colspan="${columns}">No products match this view. Add a product to get started.</td></tr>`;
  }
  return products.map((product) => {
    const status = statusFor(product);
    const controls = `<div class="row-actions">
      <button class="icon-button" data-action="adjust" data-product-id="${product.id}" title="Adjust stock" aria-label="Adjust stock for ${escapeHTML(product.name)}">↕</button>
      <button class="icon-button" data-action="edit" data-product-id="${product.id}" title="Edit product" aria-label="Edit ${escapeHTML(product.name)}">✎</button>
    </div>`;
    return `<tr>
      <td><div class="product-cell"><span class="product-thumb">${productAvatar(product.name)}</span><span class="product-copy"><strong>${escapeHTML(product.name)}</strong><small>Product #${product.id}</small></span></div></td>
      <td class="sku-cell">${escapeHTML(product.sku)}</td>
      <td>${currency.format(product.unit_price)}</td>
      <td><strong>${product.stock_quantity}</strong></td>
      ${includeReorder ? `<td>${product.reorder_level} units</td>` : ""}
      <td><span class="status-pill ${status.className}">${status.text}</span></td>
      <td>${controls}</td>
    </tr>`;
  }).join("");
}

function visibleProducts() {
  const search = state.productSearch.trim().toLowerCase();
  return state.products.filter((product) => {
    const matchesSearch = !search
      || product.name.toLowerCase().includes(search)
      || product.sku.toLowerCase().includes(search);
    const matchesFilter = state.productFilter === "all"
      || (state.productFilter === "low" && product.stock_quantity <= product.reorder_level)
      || (state.productFilter === "out" && product.stock_quantity <= 0);
    return matchesSearch && matchesFilter;
  });
}

function renderProductSelects() {
  const available = state.products.filter((product) => product.stock_quantity > 0);
  const orderSelect = byId("order-product");
  const adjustSelect = byId("adjust-product");
  const selectedOrder = orderSelect.value;
  const selectedAdjust = adjustSelect.value;
  orderSelect.innerHTML = available.length
    ? available.map((product) => `<option value="${product.id}">${escapeHTML(product.name)} · ${product.stock_quantity} available · ${currency.format(product.unit_price)}</option>`).join("")
    : '<option value="">Add an in-stock product first</option>';
  adjustSelect.innerHTML = state.products.length
    ? state.products.map((product) => `<option value="${product.id}">${escapeHTML(product.name)} · ${product.stock_quantity} on hand</option>`).join("")
    : '<option value="">Add a product first</option>';
  if (available.some((product) => String(product.id) === selectedOrder)) orderSelect.value = selectedOrder;
  if (state.products.some((product) => String(product.id) === selectedAdjust)) adjustSelect.value = selectedAdjust;
}

function renderDashboard() {
  const lowProducts = state.products.filter((product) => product.stock_quantity <= product.reorder_level);
  byId("product-count").textContent = state.products.length;
  byId("units-in-stock").textContent = state.products.reduce((sum, product) => sum + product.stock_quantity, 0);
  byId("low-stock-count").textContent = lowProducts.length;
  byId("sales-total").textContent = currency.format(state.summary.sales_total || 0);
  byId("order-count").textContent = state.summary.order_count || 0;
  byId("nav-product-count").textContent = state.products.length;
  byId("nav-order-count").textContent = state.orders.length;
  byId("nav-low-count").textContent = lowProducts.length;

  const lowRows = lowProducts.slice(0, 5);
  byId("low-stock-body").innerHTML = lowRows.length
    ? lowRows.map((product) => {
      const status = statusFor(product);
      return `<tr>
        <td><div class="product-cell"><span class="product-thumb">${productAvatar(product.name)}</span><span class="product-copy"><strong>${escapeHTML(product.name)}</strong><small>Product #${product.id}</small></span></div></td>
        <td class="sku-cell">${escapeHTML(product.sku)}</td><td><strong>${product.stock_quantity}</strong></td><td>${product.reorder_level}</td>
        <td><span class="status-pill ${status.className}">${status.text}</span></td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="5">You’re all caught up. No products need replenishing.</td></tr>';

  const search = state.orderSearch.trim().toLowerCase();
  const recentOrders = state.orders.filter((order) => (
    !search
    || String(order.id).includes(search)
    || order.customer_name.toLowerCase().includes(search)
  )).slice(0, 5);
  byId("recent-orders").innerHTML = recentOrders.length
    ? recentOrders.map((order) => `<div class="order-row">
        <span class="order-avatar">${escapeHTML(String(order.customer_name).trim().slice(0, 1).toUpperCase() || "?")}</span>
        <span class="order-copy"><strong>${escapeHTML(order.customer_name)}</strong><small>Order #${order.id} · ${dateLabel(order.created_at)}</small></span>
        <strong class="order-total">${currency.format(order.total)}</strong>
      </div>`).join("")
    : '<div class="empty-cell">Your recent orders will appear here.</div>';

  byId("dashboard-products").innerHTML = productRows(visibleProducts().slice(0, 5), false);
}

function renderProducts() {
  const filtered = visibleProducts();
  const lowCount = state.products.filter((product) => product.stock_quantity <= product.reorder_level).length;
  const outCount = state.products.filter((product) => product.stock_quantity <= 0).length;
  byId("products-body").innerHTML = productRows(filtered);
  byId("all-products-count").textContent = state.products.length;
  byId("low-products-count").textContent = lowCount;
  byId("out-products-count").textContent = outCount;
  byId("product-results").textContent = `Showing ${filtered.length} of ${state.products.length} products`;
  document.querySelectorAll("[data-product-filter]").forEach((button) => {
    button.classList.toggle("active", button.dataset.productFilter === state.productFilter);
  });
}

function renderOrders() {
  const search = state.orderSearch.trim().toLowerCase();
  const filtered = state.orders.filter((order) => (
    !search
    || String(order.id).includes(search)
    || order.customer_name.toLowerCase().includes(search)
  ));
  byId("orders-body").innerHTML = filtered.length
    ? filtered.map((order) => {
      const count = order.items.reduce((sum, item) => sum + item.quantity, 0);
      return `<tr><td><strong>#${order.id}</strong></td><td>${escapeHTML(order.customer_name)}</td><td>${count} ${count === 1 ? "item" : "items"}</td><td>${dateLabel(order.created_at)}</td><td><strong>${currency.format(order.total)}</strong></td><td><span class="status-pill status-in">${escapeHTML(order.status)}</span></td></tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="6">No orders match your search.</td></tr>';
  byId("order-results").textContent = `Showing ${filtered.length} of ${state.orders.length} orders`;
}

function renderMovements() {
  byId("movements-body").innerHTML = state.movements.length
    ? state.movements.map((movement) => {
      const increase = movement.quantity_change > 0;
      return `<tr>
        <td><div class="product-cell"><span class="product-thumb">${productAvatar(movement.product_name)}</span><span class="product-copy"><strong>${escapeHTML(movement.product_name)}</strong><small>Product #${movement.product_id}</small></span></div></td>
        <td><strong class="${increase ? "movement-positive" : "movement-negative"}">${increase ? "+" : ""}${movement.quantity_change}</strong></td>
        <td>${escapeHTML(movement.reason)}</td><td>${dateLabel(movement.created_at)}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="4">Stock changes will be recorded here.</td></tr>';
  byId("movement-results").textContent = `Showing ${state.movements.length} recent movements`;
}

function renderPurchasingInputs() {
  const supplierSelect = byId("purchase-supplier");
  supplierSelect.innerHTML = state.suppliers.length
    ? state.suppliers.map((supplier) => `<option value="${supplier.id}">${escapeHTML(supplier.name)}</option>`).join("")
    : '<option value="">Add a supplier first</option>';
  const productSelect = byId("purchase-product");
  productSelect.innerHTML = state.products.length
    ? state.products.map((product) => `<option value="${product.id}">${escapeHTML(product.name)} · ${escapeHTML(product.sku)}</option>`).join("")
    : '<option value="">Add a product first</option>';
}

function renderPurchasing() {
  byId("nav-purchase-count").textContent = state.purchaseOrders.length;
  byId("purchase-orders-body").innerHTML = state.purchaseOrders.length
    ? state.purchaseOrders.map((order) => {
      const items = order.items.map((item) => (
        `${escapeHTML(item.product_name)} · ${item.quantity_received}/${item.quantity_ordered}`
      )).join("<br>");
      const receivable = order.items.some((item) => item.quantity_received < item.quantity_ordered);
      return `<tr>
        <td><strong>${escapeHTML(order.po_number)}</strong></td>
        <td>${escapeHTML(order.supplier_name)}</td>
        <td>${items}</td>
        <td>${dateLabel(order.expected_at)}</td>
        <td><span class="status-pill ${order.status === "received" ? "status-in" : "status-low"}">${escapeHTML(order.status.replaceAll("_", " "))}</span></td>
        <td>${receivable ? `<button class="text-button" data-receive-order="${order.id}">Receive remaining →</button>` : "—"}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="6">Create a purchase order to plan replenishment.</td></tr>';
  byId("purchase-results").textContent = `Showing ${state.purchaseOrders.length} purchase orders`;
  byId("suppliers-body").innerHTML = state.suppliers.length
    ? state.suppliers.map((supplier) => `<tr>
      <td><strong>${escapeHTML(supplier.name)}</strong></td>
      <td>${escapeHTML(supplier.email || "—")}</td>
      <td>${escapeHTML(supplier.phone || "—")}</td>
      <td><span class="status-pill ${supplier.is_active ? "status-in" : "status-out"}">${supplier.is_active ? "Active" : "Inactive"}</span></td>
    </tr>`).join("")
    : '<tr><td class="empty-cell" colspan="4">No suppliers yet.</td></tr>';
  renderPurchasingInputs();
}

async function refresh() {
  const [products, orders, summary, movements, suppliers, purchaseOrders] = await Promise.all([
    request("/api/products"),
    request("/api/orders"),
    request("/api/summary"),
    request("/api/stock-movements"),
    request("/api/suppliers"),
    request("/api/purchase-orders"),
  ]);
  state.products = products;
  state.orders = orders;
  state.summary = summary;
  state.movements = movements;
  state.suppliers = suppliers;
  state.purchaseOrders = purchaseOrders;
  renderDashboard();
  renderProducts();
  renderOrders();
  renderMovements();
  renderPurchasing();
  renderProductSelects();
}

function toast(message, isError = false) {
  const notice = document.createElement("div");
  notice.className = `toast${isError ? " error" : ""}`;
  notice.textContent = message;
  byId("toast-region").append(notice);
  window.setTimeout(() => notice.remove(), 3600);
}

function openProductDialog(product = null) {
  const form = byId("product-form");
  form.reset();
  form.elements.id.value = product ? product.id : "";
  byId("product-dialog-title").textContent = product ? "Edit product" : "Add product";
  byId("save-product").textContent = product ? "Save changes" : "Save product";
  byId("initial-stock-field").hidden = Boolean(product);
  byId("product-dialog-hint").hidden = Boolean(product);
  if (product) {
    form.elements.name.value = product.name;
    form.elements.sku.value = product.sku;
    form.elements.barcode.value = product.barcode || "";
    form.elements.description.value = product.description || "";
    form.elements.unit_price.value = product.unit_price;
    form.elements.unit_cost.value = product.unit_cost || 0;
    form.elements.reorder_level.value = product.reorder_level;
  } else {
    form.elements.barcode.value = "";
    form.elements.description.value = "";
    form.elements.unit_cost.value = 0;
    form.elements.reorder_level.value = 5;
    form.elements.stock_quantity.value = 0;
  }
  byId("product-message").textContent = "";
  byId("product-message").classList.remove("error");
  byId("product-dialog").showModal();
  form.elements.name.focus();
}

function openAdjustDialog(productId = null) {
  renderProductSelects();
  byId("adjust-form").reset();
  byId("adjust-message").textContent = "";
  byId("adjust-message").classList.remove("error");
  if (productId) byId("adjust-product").value = String(productId);
  byId("adjust-dialog").showModal();
}

function showFormError(id, message) {
  const element = byId(id);
  element.textContent = message;
  element.classList.add("error");
}

function changeView(name, filter = null) {
  const view = document.getElementById(`view-${name}`);
  if (!view) return;
  document.querySelectorAll(".view").forEach((element) => element.classList.remove("active"));
  view.classList.add("active");
  document.querySelectorAll(".nav-link").forEach((element) => {
    element.classList.toggle("active", element.dataset.view === name && (!filter || element.dataset.filter === filter));
  });
  const labels = { dashboard: "Overview", products: "Products", orders: "Orders", purchasing: "Purchasing", movements: "Stock history" };
  byId("current-section").textContent = labels[name] || "Overview";
  if (filter) {
    state.productFilter = filter;
    renderProducts();
  } else if (name === "products") {
    state.productFilter = "all";
    renderProducts();
  }
  byId("sidebar").classList.remove("open");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => changeView(button.dataset.view, button.dataset.filter || null));
});

document.querySelectorAll("[data-open-product]").forEach((button) => {
  button.addEventListener("click", () => openProductDialog());
});
document.querySelectorAll("[data-open-adjust]").forEach((button) => {
  button.addEventListener("click", () => openAdjustDialog());
});
document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});

byId("mobile-menu").addEventListener("click", () => byId("sidebar").classList.toggle("open"));
document.querySelectorAll("[data-product-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    state.productFilter = button.dataset.productFilter;
    renderProducts();
  });
});
byId("product-search").addEventListener("input", (event) => {
  state.productSearch = event.target.value;
  renderProducts();
});
byId("order-search").addEventListener("input", (event) => {
  state.orderSearch = event.target.value;
  renderOrders();
});
byId("global-search").addEventListener("input", (event) => {
  state.productSearch = event.target.value;
  state.orderSearch = event.target.value;
  byId("product-search").value = event.target.value;
  byId("order-search").value = event.target.value;
  renderProducts();
  renderOrders();
  renderDashboard();
});
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    byId("global-search").focus();
  }
});

byId("product-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = byId("save-product");
  const id = form.elements.id.value;
  const data = Object.fromEntries(new FormData(form));
  data.unit_price = Number(data.unit_price);
  data.unit_cost = Number(data.unit_cost);
  data.reorder_level = Number(data.reorder_level);
  data.barcode = data.barcode.trim() || null;
  data.description = data.description.trim() || null;
  if (id) {
    delete data.id;
  } else {
    data.stock_quantity = Number(data.stock_quantity);
  }
  button.disabled = true;
  byId("product-message").textContent = "";
  try {
    await request(id ? `/api/products/${id}` : "/api/products", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(data),
    });
    byId("product-dialog").close();
    toast(id ? "Product details updated." : "Product added to your catalog.");
    await refresh();
  } catch (error) {
    showFormError("product-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("adjust-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  const productId = data.product_id;
  const quantity = Number(data.quantity);
  data.quantity_change = data.direction === "increase" ? quantity : -quantity;
  delete data.product_id;
  delete data.quantity;
  delete data.direction;
  button.disabled = true;
  try {
    await request(`/api/products/${productId}/adjust`, {
      method: "POST",
      body: JSON.stringify(data),
    });
    byId("adjust-dialog").close();
    toast("Stock adjustment saved to history.");
    await refresh();
  } catch (error) {
    showFormError("adjust-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.items = [{ product_id: Number(data.product_id), quantity: Number(data.quantity) }];
  delete data.product_id;
  delete data.quantity;
  button.disabled = true;
  byId("order-message").textContent = "";
  byId("order-message").classList.remove("error");
  try {
    const order = await request("/api/orders", { method: "POST", body: JSON.stringify(data) });
    form.reset();
    toast(`Order #${order.id} placed successfully.`);
    await refresh();
  } catch (error) {
    showFormError("order-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("supplier-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.email = data.email.trim() || null;
  data.phone = data.phone.trim() || null;
  button.disabled = true;
  try {
    const supplier = await request("/api/suppliers", {
      method: "POST",
      body: JSON.stringify(data),
    });
    form.reset();
    toast(`${supplier.name} added as a supplier.`);
    await refresh();
  } catch (error) {
    showFormError("supplier-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("purchase-order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  const payload = {
    supplier_id: Number(data.supplier_id),
    items: [{
      product_id: Number(data.product_id),
      quantity: Number(data.quantity),
      unit_cost: Number(data.unit_cost),
    }],
  };
  button.disabled = true;
  try {
    const order = await request("/api/purchase-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    form.reset();
    toast(`Purchase order ${order.po_number} created.`);
    await refresh();
  } catch (error) {
    showFormError("purchase-message", error.message);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener("click", (event) => {
  const receiveButton = event.target.closest("[data-receive-order]");
  if (receiveButton) {
    const order = state.purchaseOrders.find((item) => item.id === Number(receiveButton.dataset.receiveOrder));
    if (!order) return;
    const items = order.items
      .filter((item) => item.quantity_received < item.quantity_ordered)
      .map((item) => ({
        item_id: item.id,
        quantity: item.quantity_ordered - item.quantity_received,
      }));
    request(`/api/purchase-orders/${order.id}/receive`, {
      method: "POST",
      body: JSON.stringify({ items }),
    }).then(async () => {
      toast(`Stock received for ${order.po_number}.`);
      await refresh();
    }).catch((error) => toast(`Could not receive stock: ${error.message}`, true));
    return;
  }
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const product = state.products.find((item) => item.id === Number(button.dataset.productId));
  if (!product) return;
  if (button.dataset.action === "edit") openProductDialog(product);
  if (button.dataset.action === "adjust") openAdjustDialog(product.id);
});

byId("export-products").addEventListener("click", () => {
  const rows = [
    ["Name", "SKU", "Unit price", "Available stock", "Reorder point", "Status"],
    ...visibleProducts().map((product) => [
      product.name,
      product.sku,
      product.unit_price,
      product.stock_quantity,
      product.reorder_level,
      statusFor(product).text,
    ]),
  ];
  const csv = rows.map((row) => row.map((value) => `"${String(value).replace(/"/g, '""')}"`).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "stockroom-products.csv";
  link.click();
  URL.revokeObjectURL(url);
});

byId("today-label").textContent = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
}).format(new Date());

refresh().catch((error) => {
  toast(`Could not load inventory: ${error.message}`, true);
});
