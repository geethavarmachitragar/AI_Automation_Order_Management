document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("track-form");
  const input = document.getElementById("track-code");
  const out = document.getElementById("track-result");

  async function lookup(code) {
    const clean = code.trim().toUpperCase();
    if (!clean) return;
    out.innerHTML = `<div class="card text-muted">Fetching latest status from metalworks_db...</div>`;
    const res = await MW.api(`/api/orders/${encodeURIComponent(clean)}`);
    if (!res.ok) {
      out.innerHTML = `<div class="card" style="border-color:rgba(251,113,133,0.4)"><span class="text-rose">${MW.esc(res.error || "Order not found.")}</span></div>`;
      return;
    }
    const o = res.order;
    const pipeline = o.pipeline || [];
    const currentOrder = o.status ? o.status.sort_order : 0;
    const isSide = o.status && o.status.is_side_state;
    const primaryItem = (o.items || [])[0];

    const stepperHtml = pipeline.map((st, idx) => {
      let cls = "";
      if (!isSide) {
        if (st.sort_order < currentOrder) cls = "done";
        else if (st.sort_order === currentOrder) cls = "current";
      }
      return `
        <div class="step-item ${cls}">
          <div class="step-circle">${cls === "done" ? "&#10003;" : idx + 1}</div>
          <div class="step-label">${MW.esc(st.label)}</div>
        </div>
      `;
    }).join("");

    const histHtml = (o.status_history || []).slice().reverse().map((h) => `
      <div class="timeline-item">
        <div style="display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap">
          <strong>${MW.esc(h.new_status)}</strong>
          <span class="mono text-dim" style="font-size:0.78rem">${MW.fmtDate(h.created_at)}</span>
        </div>
        <div class="text-muted" style="font-size:0.86rem">${MW.esc(h.comment || "")}</div>
        <div class="text-dim" style="font-size:0.74rem">Actor: ${MW.esc(h.actor_name)} (${MW.esc(h.actor_role)})</div>
      </div>
    `).join("");

    out.innerHTML = `
      <div class="card" style="margin-bottom:22px">
        <div class="stepper">${stepperHtml}</div>
        ${isSide ? `<div class="draft-warning" style="margin-top:14px">Note: This order is currently in <strong>${MW.esc(o.status.label)}</strong> state.</div>` : ""}
      </div>

      <div class="track-overview-grid">
        <div class="card" style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">
          ${primaryItem ? `<img class="prod-thumb-lg" src="${MW.productImage(primaryItem)}" alt="${MW.esc(primaryItem.product_name)}" />` : ""}
          <div style="flex:1;min-width:200px">
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px">
              <span class="mono text-cyan" style="font-size:1.25rem;font-weight:700">Order #${MW.esc(o.order_code)}</span>
              ${MW.statusBadge(o.status)}
            </div>
            ${primaryItem ? `<div class="text-silver" style="font-size:0.9rem;margin-bottom:6px">${MW.esc(primaryItem.product_name)} &mdash; ${primaryItem.thickness_mm ?? "—"} mm &times; ${primaryItem.quantity} ${MW.esc(primaryItem.unit_of_measure)}</div>` : ""}
            <div style="font-size:0.92rem;margin-bottom:6px">Total Amount: <strong class="mono text-emerald">${MW.fmtMoney(o.total_estimate, o.currency)}</strong></div>
            <div class="text-muted" style="font-size:0.82rem">Placed ${MW.fmtDate(o.created_at)} &bull; Target Delivery: <strong class="text-silver">${MW.esc(o.requested_delivery_date || "TBD")}</strong></div>
          </div>
        </div>
        <div class="track-map-panel">
          <div class="track-map-pill">
            <span class="stock-dot in_stock"></span>
            ${MW.esc(o.current_status_label || "Live Status")}
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <h3 style="margin-bottom:14px">Status History Audit Trail</h3>
          <div class="timeline">${histHtml || "<div class='text-dim'>No updates recorded yet.</div>"}</div>
        </div>
        <div class="card">
          <h3 style="margin-bottom:14px">Order Specifications</h3>
          ${(o.items || []).map((i) => `
            <div class="draft-item-row">
              <img class="prod-thumb" src="${MW.productImage(i)}" alt="${MW.esc(i.product_name)}" />
              <div style="flex:1;min-width:0">
                <div style="font-weight:600;color:#fff">${MW.esc(i.product_name)}</div>
                <div class="mono text-muted" style="font-size:0.78rem">${MW.esc(i.material_type)} &bull; Grade ${MW.esc(i.grade)} &bull; ${MW.esc(i.dimensions)} &bull; ${i.thickness_mm ?? "—"} mm</div>
                <div style="display:flex;justify-content:space-between;margin-top:4px;font-size:0.84rem">
                  <span>Qty: <strong>${i.quantity} ${MW.esc(i.unit_of_measure)}</strong></span>
                  <span class="mono text-cyan">${MW.fmtMoney(i.line_total, o.currency)}</span>
                </div>
              </div>
            </div>
          `).join("")}
          <div class="text-muted" style="font-size:0.84rem;margin-top:12px"><strong>Delivery Address:</strong><br/>${MW.esc(o.delivery_address)}</div>
        </div>
      </div>
    `;
  }

  form.addEventListener("submit", (e) => {
    e.preventDefault();
    lookup(input.value);
  });

  const codeParam = new URLSearchParams(window.location.search).get("code");
  if (codeParam) {
    input.value = codeParam;
    if (window.MW_USER) lookup(codeParam);
  }
});
