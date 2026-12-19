document.addEventListener("DOMContentLoaded", async () => {
  const searchEl = document.getElementById("cat-search");
  const matEl = document.getElementById("cat-material");
  const catEl = document.getElementById("cat-category");
  const stockEl = document.getElementById("cat-stock");
  const sortEl = document.getElementById("cat-sort");
  const resetBtn = document.getElementById("cat-reset");
  const grid = document.getElementById("cat-grid");
  const countEl = document.getElementById("cat-count");

  let lastProducts = [];

  const fRes = await MW.api("/api/catalog/filters");
  if (fRes.ok) {
    (fRes.materials || []).forEach((m) => matEl.insertAdjacentHTML("beforeend", `<option value="${MW.esc(m)}">${MW.esc(m)}</option>`));
    (fRes.categories || []).forEach((c) => catEl.insertAdjacentHTML("beforeend", `<option value="${MW.esc(c)}">${MW.esc(c)}</option>`));
  }

  function renderGrid() {
    let items = [...lastProducts];
    const mode = sortEl ? sortEl.value : "default";
    if (mode === "price_asc") items.sort((a, b) => Number(a.base_price) - Number(b.base_price));
    else if (mode === "price_desc") items.sort((a, b) => Number(b.base_price) - Number(a.base_price));
    else if (mode === "name_asc") items.sort((a, b) => String(a.name).localeCompare(String(b.name)));

    countEl.textContent = `${items.length} metal product(s) matching filters`;
    if (!items.length) {
      grid.innerHTML = `<div class="card empty-state" style="grid-column:1/-1">No products matched your filter. Try asking our <a href="/assistant">AI Assistant</a> for custom sourcing!</div>`;
      return;
    }

    grid.innerHTML = items.map((p) => {
      const inv = p.inventory || {};
      const imgUrl = MW.productImage(p);
      const pct = Math.min(100, Math.round(((inv.net_available_qty || 0) / Math.max(1, (inv.reorder_level || 20) * 3)) * 100));
      const barColor = inv.stock_status === "in_stock" ? "var(--emerald-bright)" : inv.stock_status === "low_stock" ? "var(--amber)" : "var(--rose)";
      const statusText = inv.stock_status === "in_stock" ? "In Stock" : inv.stock_status === "low_stock" ? "Low Stock" : "Out of Stock";
      const statusClass = inv.stock_status === "in_stock" ? "text-emerald" : inv.stock_status === "low_stock" ? "text-amber" : "text-rose";
      const prompt = encodeURIComponent(`I want to order ${p.name} grade ${p.grade}`);
      return `
        <div class="card card-hover product-card">
          <div class="product-media">
            <span class="product-sku-chip">${MW.esc(p.sku)}</span>
            <img src="${imgUrl}" alt="${MW.esc(p.name)}" loading="lazy" />
          </div>
          <div class="product-body">
            <div>
              <div class="product-title">${MW.esc(p.name)}</div>
              <div class="product-badges">
                <span class="badge badge-cyan">${MW.esc(p.material_type)}</span>
                <span class="badge badge-slate">Grade ${MW.esc(p.grade)}</span>
              </div>
              <div class="product-specs-line">
                <div>Thickness: <span class="mono text-silver">${p.thickness_min_mm ?? "—"} – ${p.thickness_max_mm ?? "—"} mm</span></div>
                <div>Size: <span class="mono text-silver">${MW.esc(p.available_dimensions)}</span></div>
              </div>
              <div style="margin:10px 0 8px">
                <div class="product-stock-row" style="justify-content:space-between;margin-bottom:5px">
                  <span style="display:inline-flex;align-items:center;gap:6px" class="${statusClass}">
                    <span class="stock-dot ${MW.esc(inv.stock_status)}"></span>${statusText}
                  </span>
                  <span class="mono text-silver" style="font-weight:500">${inv.net_available_qty} ${MW.esc(inv.unit_of_measure)}</span>
                </div>
                <div class="stock-meter"><div class="stock-meter-fill" style="width:${pct}%;background:${barColor}"></div></div>
              </div>
            </div>
            <div class="product-footer">
              <div>
                <span class="mono" style="font-weight:700;font-size:1.12rem;color:#fff">${MW.fmtMoney(p.base_price)}</span>
                <span class="text-dim" style="font-size:0.76rem">/${MW.esc(p.unit_of_measure)}</span>
              </div>
              <div style="display:flex;gap:7px">
                <a class="btn btn-outline btn-sm" href="/catalog/${p.id}">Details</a>
                <a class="btn btn-primary btn-sm" href="/assistant?prompt=${prompt}">AI Order</a>
              </div>
            </div>
          </div>
        </div>
      `;
    }).join("");
  }

  async function loadProducts() {
    const params = new URLSearchParams();
    if (searchEl.value.trim()) params.set("q", searchEl.value.trim());
    if (matEl.value) params.set("material_type", matEl.value);
    if (catEl.value) params.set("category", catEl.value);
    if (stockEl.value) params.set("stock_status", stockEl.value);

    const res = await MW.api(`/api/catalog/products?${params.toString()}`);
    if (!res.ok) {
      grid.innerHTML = `<div class="card empty-state" style="grid-column:1/-1">${MW.esc(res.error || "Failed to load catalogue.")}</div>`;
      return;
    }
    lastProducts = res.products || [];
    renderGrid();
  }

  let debounce;
  searchEl.addEventListener("input", () => {
    clearTimeout(debounce);
    debounce = setTimeout(loadProducts, 220);
  });
  [matEl, catEl, stockEl].forEach((el) => el.addEventListener("change", loadProducts));
  if (sortEl) sortEl.addEventListener("change", renderGrid);
  resetBtn.addEventListener("click", () => {
    searchEl.value = ""; matEl.value = ""; catEl.value = ""; stockEl.value = "";
    if (sortEl) sortEl.value = "default";
    loadProducts();
  });

  loadProducts();
});
