let currency = new Intl.NumberFormat(undefined, { style: "currency", currency: "INR" });
const byId = (id) => document.getElementById(id);
const state = {
  products: [],
  orders: [],
  movements: [],
  suppliers: [],
  purchaseOrders: [],
  stockCounts: [],
  activeStockCount: null,
  purchaseItems: [],
  selectedPurchaseSupplierId: null,
  purchasingPage: "orders",
  categories: [],
  editingCategoryId: null,
  units: [],
  teamMembers: [],
  teamInvitations: [],
  teamActivity: [],
  organizations: [],
  currentUser: null,
  currentOrganization: null,
  currentRole: null,
  productFilter: "all",
  productSearch: "",
  orderSearch: "",
};

function cookieValue(name) {
  const prefix = `${name}=`;
  const cookie = document.cookie.split("; ").find((item) => item.startsWith(prefix));
  return cookie ? decodeURIComponent(cookie.slice(prefix.length)) : "";
}

async function request(path, options = {}) {
  const csrf = cookieValue("stockroom_csrf");
  const response = await fetch(path, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...(options.headers || {}),
    },
  });
  if (response.status === 204) return null;
  const payload = await response.json();
  if (!response.ok) {
    const error = new Error(payload.detail || "Request failed");
    error.status = response.status;
    throw error;
  }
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

function dateTimeLabel(value) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(parsed);
}

function statusFor(product) {
  if (!product.is_active) return { text: "Inactive", className: "status-out" };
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
    const canManageCatalog = ["Owner", "Admin", "Manager"].includes(state.currentRole);
    const canAdjustInventory = ["Owner", "Admin", "Manager", "Staff"].includes(state.currentRole);
    const controls = `<div class="row-actions">
      ${canAdjustInventory ? `<button class="icon-button" data-action="adjust" data-product-id="${product.id}" title="Adjust stock" aria-label="Adjust stock for ${escapeHTML(product.name)}">↕</button>` : ""}
      ${canManageCatalog ? `<button class="icon-button" data-action="edit" data-product-id="${product.id}" title="Edit product" aria-label="Edit ${escapeHTML(product.name)}">✎</button>` : ""}
      ${canManageCatalog ? `<button class="icon-button" data-action="toggle-status" data-product-id="${product.id}" title="${product.is_active ? "Deactivate" : "Reactivate"} product" aria-label="${product.is_active ? "Deactivate" : "Reactivate"} ${escapeHTML(product.name)}">${product.is_active ? "◌" : "●"}</button>` : ""}
    </div>`;
    return `<tr>
      <td><div class="product-cell"><span class="product-thumb">${productAvatar(product.name)}</span><span class="product-copy"><strong>${escapeHTML(product.name)}</strong><small>${escapeHTML([product.brand, product.category_name].filter(Boolean).join(" · ") || `Product #${product.id}`)}</small></span></div></td>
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
      || product.sku.toLowerCase().includes(search)
      || (product.brand || "").toLowerCase().includes(search)
      || (product.category_name || "").toLowerCase().includes(search)
      || (product.barcode || "").toLowerCase().includes(search);
    const matchesFilter = state.productFilter === "all"
      || (state.productFilter === "low" && product.is_active && product.stock_quantity <= product.reorder_level)
      || (state.productFilter === "out" && product.is_active && product.stock_quantity <= 0);
    return matchesSearch && matchesFilter;
  });
}

function renderProductSelects() {
  const available = state.products.filter((product) => product.is_active && product.stock_quantity > 0);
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

function renderCatalogInputs() {
  const categories = state.categories.filter((category) => category.is_active);
  const categoryOptions = categories.map((category) => (
    `<option value="${category.id}">${escapeHTML(category.name)}</option>`
  )).join("");
  byId("product-category").innerHTML = `<option value="">Uncategorized</option>${categoryOptions}`;
  renderCategoryParentOptions();
  byId("product-unit").innerHTML = state.units
    .filter((unit) => unit.is_active)
    .map((unit) => `<option value="${unit.id}">${escapeHTML(unit.name)} (${escapeHTML(unit.abbreviation)})</option>`)
    .join("");
  const activeProducts = state.products.filter((product) => product.is_active);
  byId("catalog-supplier-product").innerHTML = activeProducts.length
    ? activeProducts.map((product) => `<option value="${product.id}">${escapeHTML(product.name)} · ${escapeHTML(product.sku)}</option>`).join("")
    : '<option value="">Add an active product first</option>';
  byId("catalog-supplier-id").innerHTML = state.suppliers.length
    ? state.suppliers.map((supplier) => `<option value="${supplier.id}">${escapeHTML(supplier.name)}</option>`).join("")
    : '<option value="">Add a supplier first</option>';
}

function categoryDescendants(categoryId) {
  const descendants = new Set([Number(categoryId)]);
  let changed = true;
  while (changed) {
    changed = false;
    state.categories.forEach((category) => {
      const categoryId = Number(category.id);
      if (category.parent_id && descendants.has(Number(category.parent_id)) && !descendants.has(categoryId)) {
        descendants.add(categoryId);
        changed = true;
      }
    });
  }
  return descendants;
}

function renderCategoryParentOptions() {
  const editingCategory = state.categories.find((category) => category.id === state.editingCategoryId);
  const excluded = editingCategory ? categoryDescendants(editingCategory.id) : new Set();
  const parentOptions = state.categories
    .filter((category) => !excluded.has(category.id) && category.is_active)
    .map((category) => `<option value="${category.id}">${escapeHTML(category.name)}</option>`)
    .join("");
  const existingInactiveParent = editingCategory
    ? state.categories.find((category) => (
      category.id === editingCategory.parent_id && !category.is_active
    ))
    : null;
  const inactiveOption = existingInactiveParent
    ? `<option value="${existingInactiveParent.id}">${escapeHTML(existingInactiveParent.name)} (inactive)</option>`
    : "";
  byId("category-parent").innerHTML = `<option value="">None (top level)</option>${parentOptions}${inactiveOption}`;
  if (editingCategory) byId("category-parent").value = editingCategory.parent_id || "";
}

function renderCategories() {
  const activeCategories = state.categories.filter((category) => category.is_active);
  const canManageCatalog = ["Owner", "Admin", "Manager"].includes(state.currentRole);
  byId("nav-category-count").textContent = activeCategories.length;
  byId("categories-body").innerHTML = state.categories.length
    ? state.categories.map((category) => {
      const productCount = state.products.filter((product) => product.category_id === category.id).length;
      const actions = canManageCatalog
        ? `<div class="row-actions">
            <button class="text-button" data-edit-category="${category.id}">Edit</button>
            <button class="text-button" data-category-status="${category.id}" data-active="${category.is_active}">${category.is_active ? "Deactivate" : "Reactivate"}</button>
          </div>`
        : "—";
      return `<tr>
        <td><div class="product-cell"><span class="product-thumb">${productAvatar(category.name)}</span><span class="product-copy"><strong>${escapeHTML(category.name)}</strong><small>${escapeHTML(category.description || `Category #${category.id}`)}</small></span></div></td>
        <td>${escapeHTML(category.parent_name || "Top level")}</td>
        <td>${productCount}</td>
        <td><span class="status-pill ${category.is_active ? "status-in" : "status-out"}">${category.is_active ? "Active" : "Inactive"}</span></td>
        <td>${actions}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="5">No categories yet. Add one to start organizing your catalog.</td></tr>';
  byId("category-results").textContent = `${state.categories.length} categories · ${activeCategories.length} active`;
}

function resetCategoryEditor() {
  state.editingCategoryId = null;
  byId("category-form").reset();
  byId("category-form-title").textContent = "Add a category";
  byId("category-submit-button").innerHTML = 'Add category <span>→</span>';
  byId("category-cancel-edit").hidden = true;
  byId("category-message").textContent = "";
  byId("category-message").classList.remove("error");
  renderCategoryParentOptions();
}

function openCategoryEditor(category) {
  state.editingCategoryId = category.id;
  byId("category-form").reset();
  byId("category-form-title").textContent = `Edit ${category.name}`;
  byId("category-submit-button").innerHTML = 'Save category <span>→</span>';
  byId("category-cancel-edit").hidden = false;
  byId("category-form").elements.name.value = category.name;
  byId("category-form").elements.description.value = category.description || "";
  renderCategoryParentOptions();
  byId("category-parent").value = category.parent_id || "";
  byId("category-message").textContent = "";
  byId("category-create-panel").scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderDashboard() {
  const activeProducts = state.products.filter((product) => product.is_active);
  const lowProducts = activeProducts.filter((product) => product.stock_quantity <= product.reorder_level);
  byId("product-count").textContent = activeProducts.length;
  byId("units-in-stock").textContent = activeProducts.reduce((sum, product) => sum + product.stock_quantity, 0);
  byId("low-stock-count").textContent = lowProducts.length;
  byId("sales-total").textContent = currency.format(state.summary.sales_total || 0);
  byId("order-count").textContent = state.summary.order_count || 0;
  byId("order-label").textContent = state.summary.order_count === 1 ? "order" : "orders";
  byId("nav-product-count").textContent = activeProducts.length;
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
  const lowCount = state.products.filter((product) => product.is_active && product.stock_quantity <= product.reorder_level).length;
  const outCount = state.products.filter((product) => product.is_active && product.stock_quantity <= 0).length;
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
        <td>${escapeHTML(movement.reason)}</td><td>${escapeHTML(movement.actor_email || "System")}</td><td>${dateLabel(movement.created_at)}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="5">Stock changes will be recorded here.</td></tr>';
  byId("movement-results").textContent = `Showing ${state.movements.length} recent movements`;
}

function renderStockCounts() {
  const counts = state.stockCounts;
  byId("nav-counts-count").textContent = counts.length;
  byId("stock-counts-body").innerHTML = counts.length
    ? counts.map((count) => {
      const statusClass = count.status === "in_progress" ? "status-low" : "status-in";
      return `<tr>
        <td><strong>Count #${count.id}</strong></td>
        <td>${escapeHTML(count.warehouse_name)}</td>
        <td>${count.counted_item_count} / ${count.item_count}</td>
        <td>${count.discrepancy_count}</td>
        <td><span class="status-pill ${statusClass}">${escapeHTML(count.status.replace(/_/g, " "))}</span></td>
        <td>${dateTimeLabel(count.started_at)}</td>
        <td><button class="text-button" type="button" data-open-stock-count="${count.id}">Open <span>→</span></button></td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="7">No count sessions yet. Start one to compare a physical count with recorded stock.</td></tr>';
  byId("stock-counts-results").textContent = `Showing ${counts.length} count sessions`;

  const count = state.activeStockCount;
  const detail = byId("stock-count-detail");
  detail.hidden = !count;
  if (!count) return;

  byId("stock-count-title").textContent = `Count #${count.id} · ${count.warehouse_name}`;
  byId("stock-count-description").textContent =
    `${count.status.replace(/_/g, " ")} · Started ${dateTimeLabel(count.started_at)} · ${count.items.length} products in snapshot`;
  byId("submit-stock-count").hidden = count.status !== "in_progress";
  byId("stock-count-items-body").innerHTML = count.items.length
    ? count.items.map((item) => {
      const editable = count.status === "in_progress";
      const variance = item.variance_quantity;
      const varianceText = variance === null
        ? "—"
        : `${variance > 0 ? "+" : ""}${variance}`;
      const varianceClass = variance === null || variance === 0
        ? ""
        : variance > 0 ? "movement-positive" : "movement-negative";
      return `<tr data-stock-count-row="${item.id}">
        <td><strong>${escapeHTML(item.product_name)}</strong><small class="team-last-login">${escapeHTML(item.variant_name)}</small></td>
        <td>${escapeHTML(item.sku)}${item.barcode ? `<small class="team-last-login">${escapeHTML(item.barcode)}</small>` : ""}</td>
        <td>${item.expected_quantity}</td>
        <td><input class="count-quantity-input" type="number" min="0" step="0.0001" value="${item.counted_quantity === null ? "" : item.counted_quantity}" placeholder="Enter count" aria-label="Counted quantity for ${escapeHTML(item.product_name)}" data-stock-count-quantity="${item.id}" ${editable ? "" : "disabled"}></td>
        <td><strong class="${varianceClass}">${varianceText}</strong></td>
        <td><button class="text-button" type="button" data-save-stock-count-item="${item.id}" ${editable ? "" : "hidden"}>Save</button></td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="6">There are no active products in this warehouse to count.</td></tr>';
  byId("stock-count-message").textContent = "";
  byId("stock-count-message").classList.remove("error");
}

function stockCountSummary(count) {
  return {
    id: count.id,
    warehouse_id: count.warehouse_id,
    warehouse_name: count.warehouse_name,
    status: count.status,
    started_by: count.started_by,
    approved_by: count.approved_by,
    started_at: count.started_at,
    submitted_at: count.submitted_at,
    closed_at: count.closed_at,
    item_count: count.items.length,
    counted_item_count: count.items.filter(
      (item) => item.counted_quantity !== null,
    ).length,
    discrepancy_count: count.items.filter(
      (item) => item.variance_scaled !== null && item.variance_scaled !== 0,
    ).length,
  };
}

function updatePurchaseSubtotal() {
  const subtotal = state.purchaseItems.reduce(
    (total, item) => total + (Number(item.quantity) || 0) * (Number(item.unit_cost) || 0),
    0,
  );
  byId("purchase-subtotal").textContent = currency.format(subtotal);
}

function renderPurchaseLines() {
  const products = state.products.filter((product) => product.is_active);
  if (!state.purchaseItems.length) {
    state.purchaseItems = [{
      product_id: products[0]?.id || "",
      quantity: 1,
      unit_cost: products[0]?.unit_cost || 0,
    }];
  }
  state.purchaseItems = state.purchaseItems.map((item) => {
    if (products.some((product) => product.id === Number(item.product_id))) return item;
    return {
      ...item,
      product_id: products[0]?.id || "",
      unit_cost: products[0]?.unit_cost || 0,
    };
  });
  byId("purchase-item-lines").innerHTML = state.purchaseItems.map((item, index) => `
    <div class="purchase-item-row" data-purchase-item-index="${index}">
      <label>Product<select data-purchase-item-product required ${products.length ? "" : "disabled"}>
        ${products.length
          ? products.map((product) => `<option value="${product.id}" ${Number(item.product_id) === product.id ? "selected" : ""}>${escapeHTML(product.name)} · ${escapeHTML(product.sku)}</option>`).join("")
          : '<option value="">Add an active product first</option>'}
      </select></label>
      <label>Quantity<input data-purchase-item-quantity required type="number" min="1" step="1" value="${escapeHTML(item.quantity)}"></label>
      <label>Unit cost<input data-purchase-item-cost required type="number" min="0" step="0.01" value="${escapeHTML(item.unit_cost)}"></label>
      <button class="icon-button purchase-line-remove" data-remove-purchase-line="${index}" type="button" aria-label="Remove item ${index + 1}" title="Remove item" ${state.purchaseItems.length === 1 ? "disabled" : ""}>×</button>
    </div>`).join("");
  updatePurchaseSubtotal();
}

function renderPurchasingInputs() {
  const suppliers = state.suppliers.filter((supplier) => supplier.is_active);
  if (!suppliers.some((supplier) => supplier.id === Number(state.selectedPurchaseSupplierId))) {
    state.selectedPurchaseSupplierId = suppliers[0]?.id || null;
  }
  byId("purchase-supplier").value = state.selectedPurchaseSupplierId || "";
  byId("purchase-supplier-cards").innerHTML = suppliers.length
    ? suppliers.map((supplier) => {
      const selected = supplier.id === Number(state.selectedPurchaseSupplierId);
      const contact = [supplier.contact_name, supplier.email, supplier.phone].filter(Boolean).join(" · ");
      return `<button class="supplier-choice${selected ? " selected" : ""}" type="button" data-purchase-supplier="${supplier.id}" aria-pressed="${selected}">
        <span class="supplier-choice-top"><span class="supplier-choice-avatar">${productAvatar(supplier.name)}</span><span class="supplier-choice-name"><strong>${escapeHTML(supplier.name)}</strong><small>${escapeHTML(contact || "Supplier contact details not added")}</small></span><span class="supplier-choice-check" aria-hidden="true">✓</span></span>
        ${supplier.address ? `<span class="supplier-choice-address">${escapeHTML(supplier.address)}</span>` : ""}
      </button>`;
    }).join("")
    : '<div class="supplier-choice-empty"><strong>No active suppliers yet</strong><span>Add a supplier above to start a purchase order.</span></div>';
  renderPurchaseLines();
  const hasProducts = state.products.some((product) => product.is_active);
  byId("purchase-order-form").querySelector('button[type="submit"]').disabled = !suppliers.length || !hasProducts;
}

function renderPurchasing() {
  byId("nav-purchase-count").textContent = state.purchaseOrders.length;
  byId("purchasing-orders-count").textContent = state.purchaseOrders.length;
  byId("purchasing-suppliers-count").textContent = state.suppliers.filter(
    (supplier) => supplier.is_active,
  ).length;
  byId("purchase-orders-body").innerHTML = state.purchaseOrders.length
    ? state.purchaseOrders.map((order) => {
      const items = order.items.map((item) => (
        `${escapeHTML(item.product_name)} · ${item.quantity_received}/${item.quantity_ordered}`
      )).join("<br>");
      const receivable = order.items.some((item) => item.quantity_received < item.quantity_ordered);
      const canReceive = ["Owner", "Admin", "Manager"].includes(state.currentRole);
      const actions = [
        `<a class="text-button po-download-link" href="/api/purchase-orders/${order.id}/pdf" download="${escapeHTML(order.po_number)}.pdf">Download PDF ↓</a>`,
        ...(receivable && canReceive ? [`<button class="text-button" data-receive-order="${order.id}">Receive remaining →</button>`] : []),
      ].join("");
      return `<tr>
        <td><strong>${escapeHTML(order.po_number)}</strong></td>
        <td>${escapeHTML(order.supplier_name)}</td>
        <td>${items}</td>
        <td>${dateLabel(order.expected_at)}</td>
        <td><span class="status-pill ${order.status === "received" ? "status-in" : "status-low"}">${escapeHTML(order.status.replace(/_/g, " "))}</span></td>
        <td><div class="po-row-actions">${actions || "—"}</div></td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="6">No purchase orders yet. <button class="text-button" type="button" data-purchasing-page-link="create">Create your first purchase order</button></td></tr>';
  byId("purchase-results").textContent = `Showing ${state.purchaseOrders.length} purchase orders`;
  byId("nav-supplier-count").textContent = state.suppliers.filter((supplier) => supplier.is_active).length;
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

function renderTeam() {
  const canManageTeam = ["Owner", "Admin"].includes(state.currentRole);
  byId("team-invite-panel").hidden = !canManageTeam;
  byId("organization-create-panel").hidden = !canManageTeam;
  byId("team-members-body").innerHTML = state.teamMembers.length
    ? state.teamMembers.map((member) => {
      const owner = member.role === "Owner";
      const active = member.membership_status === "active" && member.user_status === "active";
      const roleControl = owner
        ? `<span class="status-pill status-in">Owner</span>`
        : `<select class="member-role-select" data-member-role="${member.id}" aria-label="Role for ${escapeHTML(member.name)}">
            ${["Staff", "Manager", "Admin"].map((role) => `<option${member.role === role ? " selected" : ""}>${role}</option>`).join("")}
          </select>`;
      const statusControl = owner
        ? "—"
        : `<button class="button button-secondary member-status-button" data-member-status="${member.id}" data-active="${active ? "true" : "false"}">${active ? "Deactivate" : "Reactivate"}</button>`;
      return `<tr>
        <td><div class="product-cell"><span class="product-thumb">${productAvatar(member.name)}</span><span class="product-copy"><strong>${escapeHTML(member.name)}</strong><small>Joined ${dateLabel(member.joined_at)}</small></span></div></td>
        <td>${escapeHTML(member.email)}</td>
        <td>${roleControl}</td>
        <td><span class="status-pill ${active ? "status-in" : "status-out"}">${active ? "Active" : "Inactive"}</span><small class="team-last-login">${member.last_login_at ? `Last login ${dateLabel(member.last_login_at)}` : "Never signed in"}</small></td>
        <td>${statusControl}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="5">Invite your first teammate to share this workspace.</td></tr>';
  byId("team-results").textContent = `${state.teamMembers.length} workspace members`;
  byId("team-invitations-body").innerHTML = state.teamInvitations.length
    ? state.teamInvitations.map((invitation) => `<tr>
      <td><strong>${escapeHTML(invitation.email)}</strong><small class="team-last-login">Invited by ${escapeHTML(invitation.created_by_name)} · ${dateLabel(invitation.created_at)}</small></td>
      <td>${escapeHTML(invitation.role)}</td>
      <td><span class="status-pill ${invitation.status === "pending" ? "status-in" : "status-out"}">${escapeHTML(invitation.status)}</span></td>
      <td>${dateTimeLabel(invitation.expires_at)}</td>
      <td><button class="button button-secondary member-status-button" data-revoke-invitation="${invitation.id}">Revoke</button></td>
    </tr>`).join("")
    : '<tr><td class="empty-cell" colspan="5">No open invitations.</td></tr>';
  byId("team-activity-body").innerHTML = state.teamActivity.length
    ? state.teamActivity.map((entry) => {
      let details = {};
      try {
        details = {
          ...JSON.parse(entry.before_json || "{}"),
          ...JSON.parse(entry.after_json || "{}"),
        };
      } catch {
        details = {};
      }
      const action = entry.action.replace(/[._]/g, " ");
      const entity = entry.entity_type.replace(/_/g, " ");
      const subject = details.email || details.role || (entry.entity_id ? `#${entry.entity_id}` : "");
      return `<tr>
        <td><strong>${escapeHTML(entry.actor_name)}</strong><small class="team-last-login">${escapeHTML(entry.actor_email || "System")}</small></td>
        <td>${escapeHTML(action)}</td>
        <td>${escapeHTML(entity)}${subject ? ` · ${escapeHTML(subject)}` : ""}</td>
        <td>${dateLabel(entry.created_at)}</td>
      </tr>`;
    }).join("")
    : '<tr><td class="empty-cell" colspan="4">No workspace activity recorded yet.</td></tr>';
}

async function refresh() {
  const [products, orders, summary, movements, suppliers, purchaseOrders, categories, units, stockCounts] = await Promise.all([
    request("/api/products"),
    request("/api/orders"),
    request("/api/summary"),
    request("/api/stock-movements"),
    request("/api/suppliers"),
    request("/api/purchase-orders"),
    request("/api/categories"),
    request("/api/units"),
    request("/api/stock-counts"),
  ]);
  state.products = products;
  state.orders = orders;
  state.summary = summary;
  state.movements = movements;
  state.suppliers = suppliers;
  state.purchaseOrders = purchaseOrders;
  state.categories = categories;
  state.units = units;
  state.stockCounts = stockCounts;
  renderDashboard();
  renderProducts();
  renderOrders();
  renderMovements();
  renderStockCounts();
  renderPurchasing();
  renderProductSelects();
  renderCatalogInputs();
  renderCategories();
}

function applyRoleVisibility() {
  const role = state.currentRole;
  const canManageCatalog = ["Owner", "Admin", "Manager"].includes(role);
  const canManagePurchasing = ["Owner", "Admin", "Manager"].includes(role);
  const canManageSales = ["Owner", "Admin", "Manager"].includes(role);
  const canManageTeam = ["Owner", "Admin"].includes(role);
  document.querySelectorAll("[data-open-product]").forEach((button) => {
    button.hidden = !canManageCatalog;
  });
  document.querySelectorAll("[data-open-adjust]").forEach((button) => {
    button.hidden = !["Owner", "Admin", "Manager", "Staff"].includes(role);
  });
  byId("order-form").closest(".panel").hidden = !canManageSales;
  byId("supplier-form").closest(".panel").hidden = !canManagePurchasing;
  byId("purchase-order-form").closest(".panel").hidden = !canManagePurchasing;
  byId("new-purchase-order-button").hidden = !canManagePurchasing;
  byId("category-create-panel").hidden = !canManageCatalog;
  byId("unit-create-panel").hidden = !canManageCatalog;
  byId("product-supplier-panel").hidden = !canManagePurchasing;
  byId("start-stock-count").hidden = !["Owner", "Admin", "Manager", "Staff"].includes(role);
  document.querySelector('[data-view="team"]').hidden = !canManageTeam;
  document.querySelector('[data-view="suppliers"]').hidden = !canManagePurchasing;
}

async function loadTeam() {
  const [members, invitations, activity] = await Promise.all([
    request("/api/team/members"),
    request("/api/team/invitations"),
    request("/api/team/activity"),
  ]);
  state.teamMembers = members;
  state.teamInvitations = invitations;
  state.teamActivity = activity;
  renderTeam();
}

async function loadOrganizations() {
  state.organizations = await request("/api/auth/organizations");
  const selector = byId("organization-switcher");
  const otherOrganizations = state.organizations
    .filter((organization) => organization.id !== state.currentOrganization.id);
  const options = otherOrganizations.map((organization) => (
    `<option value="${organization.id}">${escapeHTML(organization.name)}</option>`
  )).join("");
  selector.innerHTML = `<option value="">Switch workspace…</option>${options}`;
  selector.value = "";
  selector.parentElement.hidden = state.organizations.length < 2;
  byId("workspace-name").textContent = state.currentOrganization.name;
  byId("workspace-role").textContent = `${state.currentRole} access`;
}

function showAuthPanel(panelId, message = "") {
  byId("app-shell").hidden = true;
  byId("auth-screen").hidden = false;
  ["auth-login-panel", "auth-bootstrap-panel", "auth-invite-panel"].forEach((id) => {
    byId(id).hidden = id !== panelId;
  });
  byId("auth-status-message").textContent = message;
}

async function initializeApp() {
  try {
    const identity = await request("/api/auth/me");
    if (
      state.currentOrganization
      && state.currentOrganization.id !== identity.organization.id
    ) {
      state.activeStockCount = null;
    }
    state.currentUser = identity.user;
    state.currentOrganization = identity.organization;
    state.currentRole = identity.role;
    currency = new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: identity.organization.currency || "INR",
    });
    byId("profile-name").textContent = identity.user.name;
    byId("profile-role").textContent = identity.role;
    byId("profile-avatar").textContent = productAvatar(identity.user.name);
    byId("app-shell").hidden = false;
    byId("auth-screen").hidden = true;
    applyRoleVisibility();
    await loadOrganizations();
    await refresh();
    if (location.pathname === "/" && location.search) {
      history.replaceState(null, "", "/");
    }
  } catch (error) {
    if (error.status === 401) {
      try {
        const status = await request("/api/auth/bootstrap-status");
        const inviteToken = new URLSearchParams(location.search).get("invite");
        if (inviteToken) {
          showAuthPanel("auth-invite-panel");
          byId("invite-accept-form").elements.token.value = inviteToken;
        } else if (status.setup_required) {
          const message = status.setup_available
            ? ""
            : "Initial setup is disabled. Configure STOCKROOM_BOOTSTRAP_TOKEN on the server.";
          showAuthPanel("auth-bootstrap-panel", message);
          byId("bootstrap-form").querySelectorAll("input,button").forEach((control) => {
            control.disabled = !status.setup_available;
          });
        } else {
          showAuthPanel("auth-login-panel");
        }
      } catch (statusError) {
        showAuthPanel(
          "auth-login-panel",
          `Could not connect to Stockroom: ${statusError.message}`,
        );
      }
      return;
    }
    showAuthPanel("auth-login-panel", `Could not load your workspace: ${error.message}`);
  }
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
  form.elements.category_id.innerHTML = `<option value="">Uncategorized</option>${state.categories
    .filter((category) => category.is_active)
    .map((category) => `<option value="${category.id}">${escapeHTML(category.name)}</option>`)
    .join("")}`;
  form.elements.id.value = product ? product.id : "";
  byId("product-dialog-title").textContent = product ? "Edit product" : "Add product";
  byId("save-product").textContent = product ? "Save changes" : "Save product";
  byId("initial-stock-field").hidden = Boolean(product);
  form.elements.stock_quantity.disabled = Boolean(product);
  form.elements.stock_quantity.required = !product;
  byId("product-dialog-hint").hidden = Boolean(product);
  if (product) {
    form.elements.name.value = product.name;
    form.elements.sku.value = product.sku;
    form.elements.barcode.value = product.barcode || "";
    form.elements.brand.value = product.brand || "";
    const category = state.categories.find((item) => item.id === product.category_id);
    if (category && !category.is_active) {
      const option = document.createElement("option");
      option.value = String(category.id);
      option.textContent = `${category.name} (Inactive)`;
      form.elements.category_id.append(option);
    }
    form.elements.category_id.value = product.category_id || "";
    form.elements.base_unit_id.value = product.base_unit_id || "";
    form.elements.description.value = product.description || "";
    form.elements.unit_price.value = product.unit_price;
    form.elements.unit_cost.value = product.unit_cost || 0;
    form.elements.reorder_level.value = product.reorder_level;
  } else {
    form.elements.barcode.value = "";
    form.elements.brand.value = "";
    form.elements.category_id.value = "";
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
  const labels = { dashboard: "Overview", products: "Products", categories: "Categories", orders: "Orders", purchasing: "Purchasing", suppliers: "Suppliers", counts: "Stock counts", movements: "Stock history", team: "Team & access" };
  byId("current-section").textContent = labels[name] || "Overview";
  if (name === "purchasing") changePurchasingPage(state.purchasingPage, false);
  if (filter) {
    state.productFilter = filter;
    renderProducts();
  } else if (name === "products") {
    state.productFilter = "all";
    renderProducts();
  }
  if (name === "team") loadTeam().catch((error) => toast(`Could not load team members: ${error.message}`, true));
  setMobileNavigationOpen(false);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function setMobileNavigationOpen(isOpen) {
  byId("sidebar").classList.toggle("open", isOpen);
  byId("mobile-menu").setAttribute("aria-expanded", String(isOpen));
  byId("mobile-menu").setAttribute(
    "aria-label",
    isOpen ? "Close navigation" : "Open navigation",
  );
}

function changePurchasingPage(name, resetCreated = true) {
  const allowedPages = ["orders", "create"];
  if (!allowedPages.includes(name)) return;
  const previousPage = state.purchasingPage;
  state.purchasingPage = name;
  allowedPages.forEach((page) => {
    byId(`purchasing-page-${page}`).hidden = page !== name;
  });
  document.querySelectorAll(".purchasing-subnav [data-purchasing-page-link]").forEach((button) => {
    button.classList.toggle("active", button.dataset.purchasingPageLink === name);
  });
  const pageInfo = {
    orders: {
      title: "Purchase orders",
      description: "Plan replenishment, track supplier orders, and receive stock into inventory.",
    },
    create: {
      title: "New purchase order",
      description: "Choose a supplier, add the items you need, then download a PDF to send.",
    },
  }[name];
  byId("purchasing-page-title").textContent = pageInfo.title;
  byId("purchasing-page-description").textContent = pageInfo.description;
  if (name === "create" && resetCreated && previousPage !== "create") {
    byId("purchase-created-panel").hidden = true;
    byId("purchase-message").textContent = "";
    byId("purchase-message").classList.remove("error");
  }
}

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => changeView(button.dataset.view, button.dataset.filter || null));
});

byId("start-stock-count").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const count = await request("/api/stock-counts", { method: "POST" });
    state.activeStockCount = count;
    await refresh();
    changeView("counts");
    toast(`Stock count #${count.id} started.`);
  } catch (error) {
    toast(`Could not start stock count: ${error.message}`, true);
  } finally {
    button.disabled = false;
  }
});

byId("stock-counts-body").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-open-stock-count]");
  if (!button) return;
  button.disabled = true;
  try {
    state.activeStockCount = await request(
      `/api/stock-counts/${Number(button.dataset.openStockCount)}`,
    );
    renderStockCounts();
  } catch (error) {
    toast(`Could not load stock count: ${error.message}`, true);
  } finally {
    button.disabled = false;
  }
});

byId("stock-count-items-body").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-save-stock-count-item]");
  if (!button || !state.activeStockCount) return;
  const itemId = Number(button.dataset.saveStockCountItem);
  const input = byId("stock-count-items-body").querySelector(
    `[data-stock-count-quantity="${itemId}"]`,
  );
  const quantity = Number(input.value);
  if (!input.value.trim() || !Number.isFinite(quantity) || quantity < 0) {
    showFormError("stock-count-message", "Enter a valid non-negative quantity.");
    input.focus();
    return;
  }
  button.disabled = true;
  try {
    const count = await request(
      `/api/stock-counts/${state.activeStockCount.id}/items/${itemId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ counted_quantity: quantity }),
      },
    );
    state.activeStockCount = count;
    state.stockCounts = state.stockCounts.map(
      (item) => item.id === count.id ? stockCountSummary(count) : item,
    );
    renderStockCounts();
    const updatedItem = count.items.find((item) => item.id === itemId);
    byId("stock-count-message").textContent =
      `Saved. Variance: ${updatedItem.variance_quantity > 0 ? "+" : ""}${updatedItem.variance_quantity}.`;
  } catch (error) {
    showFormError("stock-count-message", `Could not save count: ${error.message}`);
    button.disabled = false;
  }
});

byId("stock-count-barcode").addEventListener("keydown", (event) => {
  if (event.key !== "Enter") return;
  event.preventDefault();
  const search = event.currentTarget.value.trim().toLowerCase();
  if (!search || !state.activeStockCount) return;
  const item = state.activeStockCount.items.find(
    (entry) => entry.barcode?.toLowerCase() === search || entry.sku.toLowerCase() === search,
  );
  if (!item) {
    showFormError("stock-count-message", `No item in this count matches "${search}".`);
    return;
  }
  const row = document.querySelector(`[data-stock-count-row="${item.id}"]`);
  const input = document.querySelector(`[data-stock-count-quantity="${item.id}"]`);
  row.scrollIntoView({ behavior: "smooth", block: "center" });
  row.classList.add("count-highlight");
  window.setTimeout(() => row.classList.remove("count-highlight"), 1600);
  input.focus();
  byId("stock-count-message").textContent = `Ready to count ${item.product_name} (${item.sku}).`;
  byId("stock-count-message").classList.remove("error");
  event.currentTarget.value = "";
});

byId("submit-stock-count").addEventListener("click", async (event) => {
  if (!state.activeStockCount) return;
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const count = await request(
      `/api/stock-counts/${state.activeStockCount.id}/submit`,
      { method: "POST" },
    );
    state.activeStockCount = count;
    state.stockCounts = state.stockCounts.map(
      (item) => item.id === count.id ? stockCountSummary(count) : item,
    );
    renderStockCounts();
    toast(`Stock count #${count.id} submitted for review.`);
  } catch (error) {
    showFormError("stock-count-message", `Could not submit count: ${error.message}`);
  } finally {
    button.disabled = false;
  }
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-purchasing-page-link]");
  if (!button) return;
  changeView("purchasing");
  changePurchasingPage(button.dataset.purchasingPageLink);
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

byId("mobile-menu").addEventListener("click", () => {
  const isOpen = !byId("sidebar").classList.contains("open");
  setMobileNavigationOpen(isOpen);
});
byId("sidebar-backdrop").addEventListener("click", () => {
  setMobileNavigationOpen(false);
});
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
byId("category-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.parent_id = data.parent_id ? Number(data.parent_id) : null;
  data.name = data.name.trim();
  data.description = data.description.trim() || null;
  const categoryId = state.editingCategoryId;
  button.disabled = true;
  byId("category-message").textContent = "";
  try {
    await request(
      categoryId ? `/api/categories/${categoryId}` : "/api/categories",
      {
        method: categoryId ? "PATCH" : "POST",
        body: JSON.stringify(data),
      },
    );
    resetCategoryEditor();
    toast(categoryId ? "Category updated." : "Category created.");
    try {
      await refresh();
    } catch (error) {
      toast(`Category saved, but the page could not refresh: ${error.message}`, true);
    }
  } catch (error) {
    showFormError("category-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("category-cancel-edit").addEventListener("click", resetCategoryEditor);

byId("categories-body").addEventListener("click", async (event) => {
  const editButton = event.target.closest("[data-edit-category]");
  if (editButton) {
    const category = state.categories.find(
      (item) => item.id === Number(editButton.dataset.editCategory),
    );
    if (category) openCategoryEditor(category);
    return;
  }
  const statusButton = event.target.closest("[data-category-status]");
  if (!statusButton) return;
  statusButton.disabled = true;
  const active = statusButton.dataset.active !== "true";
  try {
    await request(`/api/categories/${statusButton.dataset.categoryStatus}/status`, {
      method: "PATCH",
      body: JSON.stringify({ active }),
    });
    toast(active ? "Category reactivated." : "Category deactivated.");
    try {
      await refresh();
    } catch (error) {
      toast(`Category status saved, but the page could not refresh: ${error.message}`, true);
    }
  } catch (error) {
    toast(`Could not update category: ${error.message}`, true);
    statusButton.disabled = false;
  }
});

byId("unit-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  button.disabled = true;
  byId("unit-message").textContent = "";
  try {
    await request("/api/units", {
      method: "POST",
      body: JSON.stringify(data),
    });
    form.reset();
    await refresh();
    toast("Unit of measure created.");
  } catch (error) {
    showFormError("unit-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("product-supplier-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  const productId = Number(data.product_id);
  const supplierId = Number(data.supplier_id);
  data.unit_cost = Number(data.unit_cost);
  data.lead_time_days = Number(data.lead_time_days);
  data.is_preferred = form.elements.is_preferred.checked;
  delete data.product_id;
  delete data.supplier_id;
  button.disabled = true;
  byId("product-supplier-message").textContent = "";
  try {
    await request(`/api/products/${productId}/suppliers`, {
      method: "PUT",
      body: JSON.stringify({ ...data, supplier_id: supplierId }),
    });
    toast("Product sourcing details saved.");
  } catch (error) {
    showFormError("product-supplier-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("barcode-search").addEventListener("keydown", async (event) => {
  if (event.key !== "Enter") return;
  event.preventDefault();
  const input = event.currentTarget;
  const barcode = input.value.trim();
  if (!barcode) return;
  try {
    const product = await request(`/api/barcodes/${encodeURIComponent(barcode)}`);
    state.productSearch = barcode;
    byId("product-search").value = barcode;
    state.productFilter = "all";
    renderProducts();
    toast(`Found ${product.name} (${product.sku}).`);
  } catch (error) {
    toast(`Barcode lookup failed: ${error.message}`, true);
  } finally {
    input.value = "";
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
  data.brand = data.brand.trim() || null;
  data.category_id = data.category_id ? Number(data.category_id) : null;
  data.base_unit_id = Number(data.base_unit_id);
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
    try {
      await refresh();
    } catch (error) {
      toast(`Product saved, but the catalog could not refresh: ${error.message}`, true);
    }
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
  const idempotencyKey = form.dataset.idempotencyKey || crypto.randomUUID();
  form.dataset.idempotencyKey = idempotencyKey;
  button.disabled = true;
  try {
    await request(`/api/products/${productId}/adjust`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(data),
    });
    delete form.dataset.idempotencyKey;
    byId("adjust-dialog").close();
    toast("Stock adjustment saved to history.");
    await refresh();
  } catch (error) {
    showFormError("adjust-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("adjust-form").addEventListener("input", (event) => {
  delete event.currentTarget.dataset.idempotencyKey;
});
byId("adjust-form").addEventListener("change", (event) => {
  delete event.currentTarget.dataset.idempotencyKey;
});

byId("order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.items = [{ product_id: Number(data.product_id), quantity: Number(data.quantity) }];
  delete data.product_id;
  delete data.quantity;
  const idempotencyKey = form.dataset.idempotencyKey || crypto.randomUUID();
  form.dataset.idempotencyKey = idempotencyKey;
  button.disabled = true;
  byId("order-message").textContent = "";
  byId("order-message").classList.remove("error");
  try {
    const order = await request("/api/orders", {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
      body: JSON.stringify(data),
    });
    delete form.dataset.idempotencyKey;
    form.reset();
    toast(`Order #${order.id} placed successfully.`);
    await refresh();
  } catch (error) {
    showFormError("order-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("order-form").addEventListener("input", (event) => {
  delete event.currentTarget.dataset.idempotencyKey;
});
byId("order-form").addEventListener("change", (event) => {
  delete event.currentTarget.dataset.idempotencyKey;
});

byId("supplier-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.contact_name = data.contact_name.trim() || null;
  data.email = data.email.trim() || null;
  data.phone = data.phone.trim() || null;
  data.address = data.address.trim() || null;
  button.disabled = true;
  try {
    const supplier = await request("/api/suppliers", {
      method: "POST",
      body: JSON.stringify(data),
    });
    form.reset();
    state.selectedPurchaseSupplierId = supplier.id;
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
  const items = state.purchaseItems.map((item) => ({
    product_id: Number(item.product_id),
    quantity: Number(item.quantity),
    unit_cost: Number(item.unit_cost),
  }));
  if (!Number(data.supplier_id)) {
    showFormError("purchase-message", "Choose an active supplier before creating the order.");
    return;
  }
  if (!items.length || items.some((item) => !item.product_id || !item.quantity)) {
    showFormError("purchase-message", "Add at least one valid product line.");
    return;
  }
  const payload = {
    supplier_id: Number(data.supplier_id),
    expected_at: data.expected_at || null,
    items,
  };
  button.disabled = true;
  byId("purchase-message").textContent = "";
  byId("purchase-message").classList.remove("error");
  byId("purchase-created-panel").hidden = true;
  try {
    const order = await request("/api/purchase-orders", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    form.reset();
    state.purchaseItems = [];
    state.selectedPurchaseSupplierId = order.supplier_id;
    byId("purchase-created-number").textContent = `${order.po_number} is ready`;
    byId("purchase-created-download").href = `/api/purchase-orders/${order.id}/pdf`;
    byId("purchase-created-download").download = `${order.po_number}.pdf`;
    byId("purchase-created-panel").hidden = false;
    byId("purchase-message").textContent = `Purchase order ${order.po_number} created.`;
    toast(`Purchase order ${order.po_number} created. Download its PDF to share.`);
    try {
      await refresh();
    } catch (error) {
      toast(`Purchase order created, but the page could not refresh: ${error.message}`, true);
    }
  } catch (error) {
    showFormError("purchase-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("purchase-supplier-cards").addEventListener("click", (event) => {
  const button = event.target.closest("[data-purchase-supplier]");
  if (!button) return;
  state.selectedPurchaseSupplierId = Number(button.dataset.purchaseSupplier);
  byId("purchase-supplier").value = String(state.selectedPurchaseSupplierId);
  renderPurchasingInputs();
});

byId("add-purchase-line").addEventListener("click", () => {
  const product = state.products.find((item) => item.is_active);
  state.purchaseItems.push({
    product_id: product?.id || "",
    quantity: 1,
    unit_cost: product?.unit_cost || 0,
  });
  renderPurchaseLines();
});

byId("purchase-item-lines").addEventListener("change", (event) => {
  const row = event.target.closest("[data-purchase-item-index]");
  if (!row) return;
  const index = Number(row.dataset.purchaseItemIndex);
  const item = state.purchaseItems[index];
  if (!item) return;
  if (event.target.matches("[data-purchase-item-product]")) {
    const productId = Number(event.target.value);
    const product = state.products.find((candidate) => candidate.id === productId);
    item.product_id = productId || "";
    item.unit_cost = product?.unit_cost || 0;
    renderPurchaseLines();
  } else if (event.target.matches("[data-purchase-item-quantity]")) {
    item.quantity = Number(event.target.value);
    updatePurchaseSubtotal();
  }
});

byId("purchase-item-lines").addEventListener("input", (event) => {
  const row = event.target.closest("[data-purchase-item-index]");
  if (!row || !event.target.matches("[data-purchase-item-cost]")) return;
  const item = state.purchaseItems[Number(row.dataset.purchaseItemIndex)];
  if (!item) return;
  item.unit_cost = Number(event.target.value);
  updatePurchaseSubtotal();
});

byId("purchase-item-lines").addEventListener("click", (event) => {
  const button = event.target.closest("[data-remove-purchase-line]");
  if (!button || state.purchaseItems.length < 2) return;
  state.purchaseItems.splice(Number(button.dataset.removePurchaseLine), 1);
  renderPurchaseLines();
});

document.addEventListener("click", async (event) => {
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
  if (button.dataset.action === "toggle-status") {
    try {
      await request(`/api/products/${product.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ active: !product.is_active }),
      });
      await refresh();
      toast(product.is_active ? "Product deactivated." : "Product reactivated.");
    } catch (error) {
      toast(`Could not update product status: ${error.message}`, true);
    }
  }
});

byId("export-products").addEventListener("click", () => {
  const rows = [
    ["Name", "Brand", "Category", "SKU", "Barcode", "Unit", "Unit price", "On hand", "Reserved", "Available", "Reorder point", "Status"],
    ...visibleProducts().map((product) => [
      product.name,
      product.brand || "",
      product.category_name || "",
      product.sku,
      product.barcode || "",
      product.unit_abbreviation,
      product.unit_price,
      product.on_hand_quantity,
      product.reserved_quantity,
      product.available_quantity,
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
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
});

byId("today-label").textContent = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
}).format(new Date());

byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  button.disabled = true;
  byId("login-message").textContent = "";
  byId("auth-status-message").textContent = "";
  try {
    await request("/api/auth/login", { method: "POST", body: JSON.stringify(data) });
    form.reset();
    await initializeApp();
  } catch (error) {
    showFormError("login-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("bootstrap-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  button.disabled = true;
  byId("bootstrap-message").textContent = "";
  try {
    await request("/api/auth/bootstrap", { method: "POST", body: JSON.stringify(data) });
    form.reset();
    await initializeApp();
  } catch (error) {
    showFormError("bootstrap-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("invite-accept-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  button.disabled = true;
  byId("invite-accept-message").textContent = "";
  try {
    await request("/api/auth/accept-invitation", { method: "POST", body: JSON.stringify(data) });
    form.reset();
    await initializeApp();
  } catch (error) {
    showFormError("invite-accept-message", error.message);
  } finally {
    button.disabled = false;
  }
});

async function signOut() {
  try {
    await request("/api/auth/logout", { method: "POST", body: "{}" });
    state.currentUser = null;
    await initializeApp();
  } catch (error) {
    toast(`Could not sign out: ${error.message}`, true);
  }
}

byId("logout-button").addEventListener("click", signOut);

byId("organization-switcher").addEventListener("change", async (event) => {
  const selector = event.currentTarget;
  const organizationId = Number(selector.value);
  if (!organizationId || organizationId === state.currentOrganization.id) return;
  try {
    await request("/api/auth/switch-organization", {
      method: "POST",
      body: JSON.stringify({ organization_id: organizationId }),
    });
    await initializeApp();
  } catch (error) {
    toast(`Could not switch workspace: ${error.message}`, true);
    selector.value = "";
  }
});

byId("organization-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  button.disabled = true;
  byId("organization-message").textContent = "";
  try {
    await request("/api/organizations", { method: "POST", body: JSON.stringify(data) });
    form.reset();
    toast("Workspace created.");
    await initializeApp();
  } catch (error) {
    showFormError("organization-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("team-invite-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button[type="submit"]');
  const data = Object.fromEntries(new FormData(form));
  data.expires_in_days = Number(data.expires_in_days);
  button.disabled = true;
  byId("team-message").textContent = "";
  try {
    const invitation = await request("/api/team/invitations", {
      method: "POST",
      body: JSON.stringify(data),
    });
    byId("invitation-link").value = new URL(invitation.invitation_url, location.origin).href;
    byId("invitation-expiry-note").textContent = `Expires ${dateTimeLabel(invitation.expires_at)} (${invitation.expires_in_days} days from creation, local time).`;
    byId("invitation-result").hidden = false;
    form.reset();
    await loadTeam();
    toast(`Invitation link created for ${invitation.email}.`);
  } catch (error) {
    showFormError("team-message", error.message);
  } finally {
    button.disabled = false;
  }
});

byId("copy-invitation").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("invitation-link").value);
    toast("Invitation link copied.");
  } catch (error) {
    toast("Copy failed. Select and copy the invitation link manually.", true);
  }
});

byId("team-members-body").addEventListener("change", async (event) => {
  const select = event.target.closest("[data-member-role]");
  if (!select) return;
  const memberId = select.dataset.memberRole;
  const oldRole = state.teamMembers.find((member) => String(member.id) === memberId)?.role;
  select.disabled = true;
  try {
    await request(`/api/team/members/${memberId}`, {
      method: "PATCH",
      body: JSON.stringify({ role: select.value }),
    });
    await loadTeam();
    toast("Member role updated.");
  } catch (error) {
    if (oldRole) select.value = oldRole;
    toast(`Could not update member role: ${error.message}`, true);
  } finally {
    select.disabled = false;
  }
});

byId("team-members-body").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-member-status]");
  if (!button) return;
  const memberId = button.dataset.memberStatus;
  const active = button.dataset.active !== "true";
  button.disabled = true;
  try {
    await request(`/api/team/members/${memberId}`, {
      method: "PATCH",
      body: JSON.stringify({ active }),
    });
    await loadTeam();
    toast(active ? "Member access reactivated." : "Member access deactivated.");
  } catch (error) {
    toast(`Could not update member access: ${error.message}`, true);
    button.disabled = false;
  }
});

byId("team-invitations-body").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-revoke-invitation]");
  if (!button) return;
  button.disabled = true;
  try {
    await request(`/api/team/invitations/${button.dataset.revokeInvitation}`, {
      method: "DELETE",
    });
    await loadTeam();
    toast("Invitation revoked.");
  } catch (error) {
    toast(`Could not revoke invitation: ${error.message}`, true);
    button.disabled = false;
  }
});

initializeApp();
