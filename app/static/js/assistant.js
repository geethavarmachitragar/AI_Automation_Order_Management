document.addEventListener("DOMContentLoaded", () => {
  const STORAGE_KEY = "mw_chat_session_token";
  let sessionToken = localStorage.getItem(STORAGE_KEY) || "";
  let sending = false;

  const messagesEl = document.getElementById("chat-messages");
  const formEl = document.getElementById("chat-form");
  const inputEl = document.getElementById("chat-input");
  const sendBtn = document.getElementById("chat-send-btn");
  const titleEl = document.getElementById("chat-title");
  const sessionListEl = document.getElementById("session-list");
  const specEl = document.getElementById("spec-tracker");
  const draftEl = document.getElementById("draft-container");
  const trackEl = document.getElementById("tracking-container");
  const newBtn = document.getElementById("new-chat-btn");
  const providerEl = document.getElementById("ai-provider-label");

  function appendBubble(role, content, tools = []) {
    const row = document.createElement("div");
    row.className = `chat-row ${role}`;

    const avatar = document.createElement("div");
    avatar.className = `msg-avatar ${role === "assistant" ? "bot" : "user"}`;
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = role === "assistant" ? "AI" : (window.MW_USER && window.MW_USER.full_name ? window.MW_USER.full_name[0].toUpperCase() : "U");

    const div = document.createElement("div");
    div.className = `chat-bubble ${role}`;
    div.innerHTML = role === "assistant" ? MW.renderMarkdownLight(content) : MW.esc(content);
    if (tools && tools.length) {
      const tagWrap = document.createElement("div");
      tagWrap.className = "tool-tags";
      tools.forEach((t) => {
        const sp = document.createElement("span");
        sp.className = "tool-tag";
        sp.textContent = `tool:${t}`;
        tagWrap.appendChild(sp);
      });
      div.appendChild(tagWrap);
    }

    if (role === "assistant") {
      row.appendChild(avatar);
      row.appendChild(div);
    } else {
      row.appendChild(div);
      row.appendChild(avatar);
    }
    messagesEl.appendChild(row);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function renderSpecs(specs = {}) {
    const items = [
      ["Material", specs.material_type || "—"],
      ["Grade", specs.grade || "—"],
      ["Dimensions", specs.dimensions || "—"],
      ["Thickness", specs.thickness_mm != null ? `${specs.thickness_mm} mm` : "—"],
      ["Quantity", specs.quantity != null ? `${specs.quantity}` : "—"],
      ["Delivery", specs.requested_delivery_date || "—"],
    ];
    specEl.innerHTML = items.map(([k, v]) => `
      <div class="spec-kv"><div class="k">${MW.esc(k)}</div><div class="v">${MW.esc(v)}</div></div>
    `).join("");
  }

  function renderDraft(draft) {
    if (!draft || draft.status !== "pending") {
      draftEl.innerHTML = "";
      return;
    }
    const itemsHtml = (draft.items || []).map((it) => `
      <div class="draft-item-row">
        <img class="prod-thumb" src="${MW.productImage(it)}" alt="${MW.esc(it.product_name || it.material_type)}" />
        <div style="flex:1;min-width:0">
          <div style="font-weight:600;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${MW.esc(it.product_name || it.material_type)}</div>
          <div class="mono text-muted" style="font-size:0.75rem">${MW.esc(it.grade)} &bull; ${MW.esc(it.dimensions)} &bull; ${it.thickness_mm ?? "—"}mm &bull; Qty ${it.quantity}</div>
          <div style="display:flex;justify-content:space-between;margin-top:3px">
            <span class="text-dim" style="font-size:0.72rem">${MW.esc(it.pricing_rule || "")}</span>
            <strong class="mono text-cyan">${MW.fmtMoney(it.line_total, draft.currency)}</strong>
          </div>
        </div>
      </div>
    `).join("");

    const warnsHtml = (draft.warnings || []).map((w) => `<div class="draft-warning">&#9888; ${MW.esc(w)}</div>`).join("");
    const defaultAddr = draft.delivery_address || (window.MW_USER && window.MW_USER.default_address) || "";
    const authWarning = !window.MW_USER
      ? `<div class="draft-warning">Please <a href="/login?next=/assistant"><strong>sign in</strong></a> or <a href="/register"><strong>register</strong></a> to confirm and place this order.</div>`
      : "";

    draftEl.innerHTML = `
      <div class="card draft-card" style="padding:18px">
        <div class="card-header" style="margin-bottom:10px">
          <h3 style="font-size:0.98rem;margin:0">Order Summary Card</h3>
          <span class="mono badge badge-cyan">${MW.esc(draft.draft_code)}</span>
        </div>
        ${authWarning}
        ${warnsHtml}
        ${itemsHtml}
        <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--border-subtle);padding:10px 0;margin:8px 0">
          <span><strong>Estimated Total</strong></span>
          <strong class="mono text-emerald" style="font-size:1.18rem">${MW.fmtMoney(draft.total_estimate, draft.currency)}</strong>
        </div>
        <div class="form-group" style="margin-bottom:10px">
          <label class="form-label">Delivery Address *</label>
          <input id="draft-addr" class="form-control" type="text" value="${MW.esc(defaultAddr)}" placeholder="Enter full shipping address" />
        </div>
        <div class="form-group" style="margin-bottom:12px">
          <label class="form-label">Requested Delivery Date (optional)</label>
          <input id="draft-date" class="form-control" type="date" value="${MW.esc(draft.requested_delivery_date || "")}" />
        </div>
        <div style="display:flex;gap:8px">
          <button id="confirm-draft-btn" class="btn btn-primary" style="flex:1" type="button" ${!window.MW_USER ? "disabled" : ""}>Confirm &amp; Place Order</button>
          <button id="cancel-draft-btn" class="btn btn-danger btn-sm" type="button">Cancel</button>
        </div>
        <div class="text-dim" style="font-size:0.72rem;margin-top:8px">No order is created until you explicitly confirm.</div>
      </div>
    `;

    const cBtn = document.getElementById("confirm-draft-btn");
    if (cBtn) {
      cBtn.addEventListener("click", async () => {
        const addr = document.getElementById("draft-addr").value.trim();
        const dt = document.getElementById("draft-date").value;
        if (!addr) {
          MW.toast("Please enter a delivery address.", "error");
          return;
        }
        cBtn.disabled = true;
        cBtn.textContent = "Confirming...";
        const res = await MW.api(`/api/chat/drafts/${draft.draft_code}/confirm`, {
          method: "POST",
          body: {
            explicit_confirmation: true,
            delivery_address: addr,
            requested_delivery_date: dt || null,
          },
        });
        if (!res.ok) {
          MW.toast(res.error || "Could not confirm order.", "error");
          cBtn.disabled = false;
          cBtn.textContent = "Confirm & Place Order";
          return;
        }
        const o = res.order;
        MW.toast(`Order ${o.order_code} placed successfully!`, "success");
        draftEl.innerHTML = "";
        renderTracking(o);
        appendBubble("assistant", `Order **\`${o.order_code}\`** confirmed! Status: **${o.current_status_label}**. Total estimate: **${MW.fmtMoney(o.total_estimate, o.currency)}**.`);
      });
    }

    const xBtn = document.getElementById("cancel-draft-btn");
    if (xBtn) {
      xBtn.addEventListener("click", async () => {
        await MW.api(`/api/chat/drafts/${draft.draft_code}/cancel`, { method: "POST" });
        draftEl.innerHTML = "";
        MW.toast("Order draft cancelled.", "info");
      });
    }
  }

  function renderTracking(order) {
    if (!order) {
      trackEl.innerHTML = "";
      return;
    }
    const firstItem = (order.items || [])[0];
    trackEl.innerHTML = `
      <div class="card" style="padding:18px;border-color:rgba(56,189,248,0.42)">
        <div class="card-header" style="margin-bottom:10px">
          <h3 style="font-size:0.96rem;margin:0">Live Order Status</h3>
          <span class="mono text-cyan" style="font-size:0.84rem">${MW.esc(order.order_code)}</span>
        </div>
        <div style="display:flex;gap:11px;align-items:center;margin-bottom:12px">
          ${firstItem ? `<img class="prod-thumb" src="${MW.productImage(firstItem)}" alt="${MW.esc(firstItem.product_name)}" />` : ""}
          <div>
            ${MW.statusBadge(order.status)}
            <div class="text-muted" style="font-size:0.8rem;margin-top:4px">
              Total: <strong class="mono text-primary">${MW.fmtMoney(order.total_estimate, order.currency)}</strong>
            </div>
          </div>
        </div>
        <a class="btn btn-outline btn-sm" href="/track?code=${encodeURIComponent(order.order_code)}" style="width:100%">View Full Milestone Timeline &rarr;</a>
      </div>
    `;
  }

  async function loadSessions() {
    const res = await MW.api(`/api/chat/sessions?session_token=${encodeURIComponent(sessionToken)}`);
    if (!res.ok) return;
    if (res.provider) providerEl.textContent = res.provider.toUpperCase();
    const list = res.sessions || [];
    if (!list.length) {
      sessionListEl.innerHTML = `<div class="text-dim" style="font-size:0.82rem">No saved sessions yet.</div>`;
      return;
    }
    sessionListEl.innerHTML = list.map((s) => `
      <button type="button" class="session-item ${s.session_token === sessionToken ? "active" : ""}" data-token="${MW.esc(s.session_token)}">
        <div style="font-weight:500;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${MW.esc(s.title)}</div>
      </button>
    `).join("");
    sessionListEl.querySelectorAll(".session-item").forEach((btn) => {
      btn.addEventListener("click", () => openSession(btn.dataset.token));
    });
  }

  async function openSession(token) {
    const res = await MW.api(`/api/chat/sessions/${token}`);
    if (!res.ok) {
      if (res._status === 404 || res._status === 403) {
        sessionToken = "";
        localStorage.removeItem(STORAGE_KEY);
      }
      return;
    }
    sessionToken = token;
    localStorage.setItem(STORAGE_KEY, token);
    const s = res.session;
    titleEl.textContent = s.title || "Order Enquiry";
    messagesEl.innerHTML = "";
    if (!(s.messages || []).length) {
      appendBubble("assistant", "Welcome back! Tell me the metal specifications you need or share an Order ID to track.");
    } else {
      s.messages.forEach((m) => appendBubble(m.role, m.content, (m.meta && m.meta.tools_used) || []));
    }
    renderSpecs(s.context || {});
    renderDraft(s.active_draft || null);
    loadSessions();
  }

  async function sendMessage(text) {
    const msg = text.trim();
    if (!msg || sending) return;
    sending = true;
    sendBtn.disabled = true;
    appendBubble("user", msg);
    inputEl.value = "";

    const thinking = document.createElement("div");
    thinking.className = "chat-row assistant";
    thinking.innerHTML = `<div class="msg-avatar bot" aria-hidden="true">AI</div><div class="chat-bubble assistant text-dim mono" style="font-size:0.82rem">Querying MetalWorks tools &amp; database...</div>`;
    messagesEl.appendChild(thinking);
    messagesEl.scrollTop = messagesEl.scrollHeight;

    const res = await MW.api("/api/chat/message", {
      method: "POST",
      body: { message: msg, session_token: sessionToken || null },
    });
    thinking.remove();
    sending = false;
    sendBtn.disabled = false;

    if (!res.ok) {
      MW.toast(res.error || "Failed to send message.", "error");
      appendBubble("assistant", `Error: ${res.error || "Unable to reach backend."}`);
      return;
    }

    sessionToken = res.session_token;
    localStorage.setItem(STORAGE_KEY, sessionToken);
    titleEl.textContent = res.session_title || "Order Enquiry";
    if (res.provider_used) providerEl.textContent = res.provider_used.toUpperCase();
    appendBubble("assistant", res.message.content, res.tools_used || []);
    renderSpecs(res.extracted_specs || {});
    renderDraft(res.active_draft || null);
    if (res.order_tracking || res.created_order) {
      renderTracking(res.created_order || res.order_tracking);
    }
    loadSessions();
  }

  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(inputEl.value);
  });

  document.querySelectorAll(".chip").forEach((chip) => {
    chip.addEventListener("click", () => sendMessage(chip.dataset.prompt));
  });

  newBtn.addEventListener("click", async () => {
    const res = await MW.api("/api/chat/sessions", { method: "POST" });
    if (res.ok) {
      sessionToken = res.session.session_token;
      localStorage.setItem(STORAGE_KEY, sessionToken);
      messagesEl.innerHTML = "";
      appendBubble("assistant", "Started a fresh conversation! How can I help with your metal order or tracking request?");
      titleEl.textContent = "New Order Enquiry";
      renderSpecs({});
      renderDraft(null);
      renderTracking(null);
      loadSessions();
    }
  });

  // Boot
  const params = new URLSearchParams(window.location.search);
  const prefill = params.get("prompt");
  if (sessionToken) {
    openSession(sessionToken).then(() => {
      if (prefill) inputEl.value = prefill;
    });
  } else {
    loadSessions();
    if (prefill) inputEl.value = prefill;
  }
});
