/* Shared API helper, toast notifications, product visuals, and formatting utilities */
window.MW = {
  async api(url, options = {}) {
    const opts = {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      credentials: "same-origin",
      ...options,
    };
    if (opts.body && typeof opts.body !== "string") {
      opts.body = JSON.stringify(opts.body);
    }
    const resp = await fetch(url, opts);
    let data = {};
    try {
      data = await resp.json();
    } catch (_) {
      data = { ok: false, error: `HTTP ${resp.status}` };
    }
    if (!resp.ok && data.ok !== false) {
      data.ok = false;
    }
    data._status = resp.status;
    return data;
  },

  /* Frontend-only mapping from SKU / product attributes to realistic studio metal photography */
  productImage(item) {
    const skuMap = {
      "MW-SS304-SHT": "/static/images/prod-ss304-sheet.jpg",
      "MW-SS316L-PLT": "/static/images/prod-ss316l-plate.jpg",
      "MW-CS-A36-PLT": "/static/images/prod-cs-a36-plate.jpg",
      "MW-CS-CR-SHT": "/static/images/prod-cs-cr-sheet.jpg",
      "MW-AL6061-PLT": "/static/images/prod-al6061-plate.jpg",
      "MW-AL5052-SHT": "/static/images/prod-al5052-sheet.jpg",
      "MW-SS304-PIP": "/static/images/prod-ss304-pipe.jpg",
      "MW-BR-C360-ROD": "/static/images/prod-brass-rod.jpg",
      "MW-CU-C110-BUS": "/static/images/prod-copper-coil.jpg",
      "MW-CS-A992-BM": "/static/images/prod-steel-beam.jpg",
    };
    if (typeof item === "string" && skuMap[item.toUpperCase()]) {
      return skuMap[item.toUpperCase()];
    }
    if (item && item.sku && skuMap[String(item.sku).toUpperCase()]) {
      return skuMap[String(item.sku).toUpperCase()];
    }
    const text = (
      typeof item === "string"
        ? item
        : `${item?.product_name || ""} ${item?.name || ""} ${item?.material_type || ""} ${item?.grade || ""} ${item?.category || ""}`
    ).toLowerCase();

    if (text.includes("copper") || text.includes("c110") || text.includes("busbar")) return skuMap["MW-CU-C110-BUS"];
    if (text.includes("brass") || text.includes("c360") || text.includes("rod")) return skuMap["MW-BR-C360-ROD"];
    if (text.includes("pipe") || text.includes("tube")) return skuMap["MW-SS304-PIP"];
    if (text.includes("beam") || text.includes("a992")) return skuMap["MW-CS-A992-BM"];
    if (text.includes("5052")) return skuMap["MW-AL5052-SHT"];
    if (text.includes("6061") || text.includes("aluminum") || text.includes("aluminium")) return skuMap["MW-AL6061-PLT"];
    if (text.includes("316")) return skuMap["MW-SS316L-PLT"];
    if (text.includes("cold rolled") || text.includes("1018")) return skuMap["MW-CS-CR-SHT"];
    if (text.includes("a36") || text.includes("carbon steel")) return skuMap["MW-CS-A36-PLT"];
    return skuMap["MW-SS304-SHT"];
  },

  toast(message, type = "info") {
    let wrap = document.getElementById("mw-toasts");
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "mw-toasts";
      wrap.className = "toast-container";
      document.body.appendChild(wrap);
    }
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = message;
    wrap.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, 3600);
  },

  fmtMoney(val, currency = "USD") {
    const num = Number(val || 0);
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currency || "USD",
      maximumFractionDigits: 2,
    }).format(num);
  },

  fmtDate(iso) {
    if (!iso) return "—";
    try {
      return new Date(iso).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch (_) {
      return iso;
    }
  },

  esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  },

  stockBadge(status) {
    if (status === "in_stock") return '<span class="badge badge-emerald"><span class="stock-dot in_stock"></span>In Stock</span>';
    if (status === "low_stock") return '<span class="badge badge-amber"><span class="stock-dot low_stock"></span>Low Stock</span>';
    if (status === "out_of_stock") return '<span class="badge badge-rose"><span class="stock-dot out_of_stock"></span>Out of Stock</span>';
    return '<span class="badge badge-violet">Custom</span>';
  },

  statusBadge(statusObj) {
    if (!statusObj) return '<span class="badge badge-slate">Unknown</span>';
    const color = statusObj.color_hex || "#38bdf8";
    return `<span class="badge" style="color:${color};border-color:${color}66;background:${color}1f">${this.esc(statusObj.label)}</span>`;
  },

  renderMarkdownLight(text) {
    let html = this.esc(text || "");
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    const lines = html.split("\n");
    let out = [];
    let inList = false;
    for (const line of lines) {
      if (/^\s*[-*]\s+/.test(line)) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${line.replace(/^\s*[-*]\s+/, "")}</li>`);
      } else {
        if (inList) { out.push("</ul>"); inList = false; }
        if (line.trim() === "") out.push("<div style='height:6px'></div>");
        else out.push(`<div>${line}</div>`);
      }
    }
    if (inList) out.push("</ul>");
    return out.join("");
  },
};
