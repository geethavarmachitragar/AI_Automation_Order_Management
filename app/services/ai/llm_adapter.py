import json
import re
from datetime import date, timedelta
from flask import current_app
from app.services.ai.prompts import SYSTEM_PROMPT
from app.services.ai.tools import TOOL_DECLARATIONS, execute_tool


def _normalize_grade(text: str) -> str | None:
    patterns = [
        r"\b(6061-?t6)\b",
        r"\b(5052-?h32)\b",
        r"\b(316l)\b",
        r"\b(304)\b",
        r"\b(a36)\b",
        r"\b(a992)\b",
        r"\b(1018)\b",
        r"\b(c360)\b",
        r"\b(c110)\b",
    ]
    low = text.lower()
    for pat in patterns:
        m = re.search(pat, low)
        if m:
            raw = m.group(1).upper()
            if raw in ("6061T6", "6061-T6"):
                return "6061-T6"
            if raw in ("5052H32", "5052-H32"):
                return "5052-H32"
            return raw
    return None


def _extract_specs_from_text(text: str, existing: dict) -> dict:
    specs = dict(existing or {})
    low = text.lower()

    # Material detection
    material_map = [
        ("stainless steel", "Stainless Steel"),
        ("stainless", "Stainless Steel"),
        ("carbon steel", "Carbon Steel"),
        ("mild steel", "Carbon Steel"),
        ("cold rolled", "Carbon Steel"),
        ("structural steel", "Carbon Steel"),
        ("aluminum", "Aluminum"),
        ("aluminium", "Aluminum"),
        ("brass", "Brass"),
        ("copper", "Copper"),
    ]
    for key, val in material_map:
        if key in low:
            specs["material_type"] = val
            break

    grade = _normalize_grade(text)
    if grade:
        specs["grade"] = grade

    # Category detection
    for cat in ("sheet", "plate", "pipe", "rod", "bar", "coil", "strip", "beam"):
        if re.search(rf"\b{cat}s?\b", low):
            if cat == "bar":
                specs["category"] = "Rod" if specs.get("material_type") == "Brass" else "Coil"
            elif cat == "strip":
                specs["category"] = "Coil"
            else:
                specs["category"] = cat.capitalize()
            break

    # Thickness detection (e.g., 2mm, 2.5 mm, 6mm thick)
    t_match = re.search(r"(\d+(?:\.\d+)?)\s*mm\b(?:\s*thick(?:ness)?)?", low)
    if t_match:
        specs["thickness_mm"] = float(t_match.group(1))

    # Dimensions detection (e.g., 4x8 ft, 5x10 ft, 100x2000 mm, 2 in x 20 ft, W8x31)
    dim_patterns = [
        r"\b(w\d+\s*x\s*\d+(?:\s*\(\d+\s*ft\))?)\b",
        r"\b(\d+(?:\.\d+)?\s*(?:in|mm|ft)?\s*x\s*\d+(?:\.\d+)?\s*(?:ft|mm|m|in))\b",
        r"\b(\d+\s*x\s*\d+)\b",
    ]
    for pat in dim_patterns:
        dm = re.search(pat, low, flags=re.IGNORECASE)
        if dm:
            val = dm.group(1).strip()
            if re.fullmatch(r"\d+\s*x\s*\d+", val):
                val = f"{val.replace(' ', '')} ft"
            specs["dimensions"] = val
            break

    # Quantity detection (strip known grade token first so e.g. "304 sheets" isn't parsed as qty=304)
    qty_text = low
    if grade:
        qty_text = re.sub(rf"\b{re.escape(grade.lower())}\b", " ", qty_text)
    qty_text = re.sub(r"\b\d+(?:\.\d+)?\s*mm\b", " ", qty_text)
    qty_text = re.sub(r"\b\d+(?:\.\d+)?\s*x\s*\d+(?:\.\d+)?\s*(?:ft|mm|m|in)?\b", " ", qty_text)

    qty_patterns = [
        r"\b(?:need|want|order|buy|quote|estimate|qty|quantity|of)\s*(\d+(?:\.\d+)?)\b",
        r"\b(\d+(?:\.\d+)?)\s*(?:sheets?|plates?|lengths?|bars?|beams?|units?|pcs|pieces?)\b",
    ]
    for pat in qty_patterns:
        qm = re.search(pat, qty_text)
        if qm:
            qty_val = float(qm.group(1))
            if qty_val > 0:
                specs["quantity"] = qty_val
                break

    # Delivery date detection
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    if date_match:
        specs["requested_delivery_date"] = date_match.group(1)
    elif "next week" in low:
        specs["requested_delivery_date"] = (date.today() + timedelta(days=7)).isoformat()
    elif "tomorrow" in low:
        specs["requested_delivery_date"] = (date.today() + timedelta(days=1)).isoformat()

    # Address detection
    addr_match = re.search(r"(?:deliver(?:y)?\s*(?:to|address[:\s]*)|ship\s*to)\s*([^.;\n]+)", text, flags=re.IGNORECASE)
    if addr_match:
        candidate = addr_match.group(1).strip()
        if candidate and candidate.lower() not in ("next week", "tomorrow"):
            specs["delivery_address"] = candidate

    return specs


def _run_demo_agent(user_message: str, history: list[dict], ctx: dict, tool_log: list[dict]) -> str:
    """Grounded rule-based AI fallback that uses the exact same DB tools when no LLM key is set."""
    text = user_message.strip()
    low = text.lower()
    specs = ctx.get("extracted_specs") or {}

    # 1. Explicit text confirmation check ONLY when a pending draft exists
    active_draft = ctx.get("active_draft")
    confirm_phrases = ("confirm order", "yes confirm", "place the order", "confirm and place", "confirm my order", "yes, confirm")
    if active_draft and active_draft.get("status") == "pending" and any(p in low for p in confirm_phrases):
        res = execute_tool(
            "create_order",
            {"draft_code": active_draft["draft_code"], "explicit_confirmation": True},
            ctx,
        )
        tool_log.append({"tool": "create_order", "result": res})
        if res.get("requires_auth"):
            return "To place your confirmed order securely, please **sign in or register** first, then click **Confirm & Place Order** on the summary card."
        if res.get("ok"):
            o = res["order"]
            return (
                f"Your order **`{o['order_code']}`** has been confirmed and recorded in our system!\n\n"
                f"- **Current Status:** {o['current_status_label']}\n"
                f"- **Estimated Total:** {o['currency']} {o['total_estimate']:,.2f}\n\n"
                f"A confirmation notification has been logged. You can track it anytime in chat or on the **Track Order** page."
            )
        return f"I couldn't finalize the order yet: {res.get('error', 'Please review the order summary card.')}"

    # 2. Reset/new enquiry
    if low in ("reset", "start over", "new order", "clear specs"):
        ctx["extracted_specs"] = {}
        return "Sure! I've cleared the previous specifications. Tell me which metal product, grade, dimensions, thickness, and quantity you'd like to enquire about — or share an Order ID to track."

    # 3. Order tracking intent
    order_id_match = re.search(r"\b(MW-\d{4}-\d{4})\b", text, flags=re.IGNORECASE)
    tracking_intent = bool(order_id_match) or any(w in low for w in ("track", "status of", "where is my order", "my orders", "order update", "order progress"))
    if tracking_intent:
        code = order_id_match.group(1).upper() if order_id_match else ""
        res = execute_tool("get_order_status", {"order_code": code}, ctx)
        tool_log.append({"tool": "get_order_status", "args": {"order_code": code}, "result": res})
        if res.get("requires_auth"):
            return "For customer privacy and ownership verification, please **sign in** to check your order status. Once signed in, ask me about your Order ID (for example: `Track MW-2026-0001`)."
        if not res.get("ok"):
            return f"{res.get('error', 'Could not locate that order.')}\n\nPlease double-check the Order ID format (e.g., `MW-2026-0001`) or ask to see your recent orders."
        if code:
            o = res["order"]
            latest_note = o["status_history"][-1]["comment"] if o.get("status_history") else ""
            return (
                f"Here is the latest database status for **`{o['order_code']}`**:\n\n"
                f"- **Current Status:** **{o['current_status_label']}**\n"
                f"- **Estimated Total:** {o['currency']} {o['total_estimate']:,.2f}\n"
                f"- **Requested Delivery:** {o.get('requested_delivery_date') or 'Not specified'}\n"
                + (f"- **Latest Note:** {latest_note}\n" if latest_note else "")
                + "\nCheck the live progress card on the right for the complete milestone history."
            )
        orders = res.get("orders") or []
        if not orders:
            return "You don't have any recorded orders yet. Tell me what metal product you need and I'll help you build an order summary!"
        lines = [f"- **`{o['order_code']}`** — **{o['current_status_label']}** ({o['currency']} {o['total_estimate']:,.2f})" for o in orders]
        return "Here are your recent orders from the database:\n\n" + "\n".join(lines) + "\n\nAsk about any Order ID for full details and timeline."

    # 4. Specialty / custom / human support escalation intent
    unsupported_alloys = ("titanium", "inconel", "tungsten", "hastelloy", "perforated", "custom cnc", "human", "support", "agent", "speak to staff", "escalate")
    if any(k in low for k in unsupported_alloys):
        extracted = _extract_specs_from_text(text, specs)
        ctx["extracted_specs"] = extracted
        res = execute_tool(
            "request_human_support",
            {
                "topic": "Custom / Specialist Metal Enquiry",
                "details": text,
                "extracted_specs": extracted,
                "priority": "high" if any(x in low for x in ("urgent", "titanium", "inconel")) else "normal",
            },
            ctx,
        )
        tool_log.append({"tool": "request_human_support", "result": res})
        if res.get("ok"):
            t = res["ticket"]
            return (
                f"This looks like a **custom or specialist requirement** outside our automated catalogue pricing. "
                f"I've escalated it to our engineering & sales team:\n\n"
                f"- **Ticket ID:** `{t['ticket_code']}`\n"
                f"- **Priority:** {t['priority'].upper()}\n"
                f"- **Status:** {t['status'].upper()}\n\n"
                f"An authorized staff member will review your specifications in the Admin Support inbox."
            )

    # 5. Catalogue browse / general greeting (use word boundaries so e.g. "thick" never matches "hi")
    if (re.search(r"\b(hello|hi|hey|help)\b", low) or "what can you do" in low) and len(low.split()) <= 6:
        return (
            "Welcome to **MetalWorks AI**! I'm connected live to our MySQL product catalogue, inventory, approved pricing rules, and order tracking system.\n\n"
            "You can ask me things like:\n"
            "- *\"Show available stainless steel sheets\"*\n"
            "- *\"I need 30 Stainless Steel 304 sheets, 2mm thick, 4x8 ft\"*\n"
            "- *\"Check stock for Aluminum 6061-T6 plate\"*\n"
            "- *\"Track MW-2026-0001\"*\n"
            "- *\"I need custom perforated Grade 5 Titanium sheets\"*"
        )

    # 6. Extract specifications & search products from DB
    specs = _extract_specs_from_text(text, specs)
    ctx["extracted_specs"] = specs

    search_args = {}
    if specs.get("material_type"):
        search_args["material_type"] = specs["material_type"]
    if specs.get("grade"):
        search_args["grade"] = specs["grade"]
    if specs.get("category"):
        search_args["category"] = specs["category"]
    if not search_args:
        search_args["query"] = text

    s_res = execute_tool("search_products", search_args, ctx)
    tool_log.append({"tool": "search_products", "args": search_args, "result": s_res})
    products = s_res.get("products") or []

    # Fallback broader search if strict combination returned 0
    if not products and len(search_args) > 1:
        broad = {k: v for k, v in search_args.items() if k in ("material_type", "grade")}
        if broad:
            s_res = execute_tool("search_products", broad, ctx)
            tool_log.append({"tool": "search_products", "args": broad, "result": s_res})
            products = s_res.get("products") or []

    # If user just asked to list products / catalogue
    if any(w in low for w in ("show", "list", "catalogue", "catalog", "available", "browse", "what products")) and not specs.get("quantity"):
        if not products:
            s_res = execute_tool("search_products", {}, ctx)
            products = s_res.get("products") or []
        lines = [
            f"- **{p['name']}** (`{p['sku']}`) — Grade `{p['grade']}` • {p['net_available_qty']:g} {p['unit_of_measure']} available • from ${p['base_price']:,.2f}/{p['unit_of_measure']}"
            for p in products[:6]
        ]
        return "Here are matching items from our live inventory:\n\n" + "\n".join(lines) + "\n\nTell me the grade, dimensions, thickness, and quantity to prepare an order summary."

    if not products:
        return (
            "I couldn't find an exact match in our standard catalogue for that request. "
            "Could you specify the **material type** (Stainless Steel, Carbon Steel, Aluminum, Brass, or Copper) and **grade**? "
            "If you need a custom alloy, just ask and I'll escalate it to our engineering team."
        )

    matched = products[0]
    specs["product_id"] = matched["id"]
    specs["product_name"] = matched["name"]
    specs.setdefault("material_type", matched["material_type"])
    specs.setdefault("grade", matched["grade"])
    specs.setdefault("category", matched["category"])
    ctx["extracted_specs"] = specs

    # Check live inventory
    inv_res = execute_tool(
        "check_inventory",
        {"product_id": matched["id"], "requested_qty": specs.get("quantity")},
        ctx,
    )
    tool_log.append({"tool": "check_inventory", "result": inv_res})

    # Determine missing required specs
    missing = []
    if not specs.get("dimensions"):
        missing.append(f"**dimensions** (standard options: `{matched['available_dimensions']}`)")
    if matched["category"] in ("Sheet", "Plate") and specs.get("thickness_mm") is None:
        missing.append(f"**thickness in mm** (range: `{matched['thickness_range_mm']}`)")
    if not specs.get("quantity"):
        missing.append(f"**quantity** ({matched['unit_of_measure']}s)")

    if missing:
        stock_line = (
            f"Live stock for **{matched['name']}** (`{matched['sku']}`): "
            f"**{inv_res['net_available_qty']:g} {inv_res['unit_of_measure']}** available "
            f"(Location: {inv_res['warehouse_location']}, base price **${matched['base_price']:,.2f}**/{matched['unit_of_measure']})."
        )
        return (
            f"{stock_line}\n\n"
            f"To prepare your validated order summary and approved price estimate, please share:\n"
            + "\n".join(f"- {m}" for m in missing)
            + "\n\nYou can also include your preferred **delivery address** and **target date**."
        )

    # All required specs gathered -> calculate estimate & build server-side draft
    est_res = execute_tool(
        "get_price_estimate",
        {
            "product_id": matched["id"],
            "quantity": specs["quantity"],
            "thickness_mm": specs.get("thickness_mm"),
            "dimensions": specs["dimensions"],
        },
        ctx,
    )
    tool_log.append({"tool": "get_price_estimate", "result": est_res})

    draft_res = execute_tool(
        "prepare_order_summary",
        {
            "items": [
                {
                    "product_id": matched["id"],
                    "material_type": matched["material_type"],
                    "grade": matched["grade"],
                    "category": matched["category"],
                    "dimensions": specs["dimensions"],
                    "thickness_mm": specs.get("thickness_mm"),
                    "quantity": specs["quantity"],
                }
            ],
            "delivery_address": specs.get("delivery_address") or "",
            "requested_delivery_date": specs.get("requested_delivery_date") or "",
        },
        ctx,
    )
    tool_log.append({"tool": "prepare_order_summary", "result": draft_res})

    if not draft_res.get("ok"):
        errs = "\n".join(f"- {e}" for e in draft_res.get("errors", []))
        return f"I validated your specifications against our rules and found a few issues:\n\n{errs}\n\nPlease update those details so I can build your summary."

    d = draft_res["draft"]
    warns = draft_res.get("warnings") or []
    warn_text = ("\n\n**Notes / Flags:**\n" + "\n".join(f"- {w}" for w in warns)) if warns else ""
    return (
        f"I've validated your specifications and prepared **Order Summary `{d['draft_code']}`** using live database stock and approved pricing rules:\n\n"
        f"- **Product:** {matched['name']} ({matched['grade']})\n"
        f"- **Dimensions / Thickness:** {specs['dimensions']} • {specs.get('thickness_mm') or matched['standard_thickness_mm']} mm\n"
        f"- **Quantity:** {specs['quantity']:g} {matched['unit_of_measure']} (In stock: {inv_res['net_available_qty']:g})\n"
        f"- **Rule Applied:** {est_res.get('rule_applied')}\n"
        f"- **Estimated Total:** **{d['currency']} {d['total_estimate']:,.2f}**"
        f"{warn_text}\n\n"
        f"No order has been placed yet. Review the **Order Confirmation Card** on the right, enter your delivery address if needed, and click **Confirm & Place Order**."
    )


def _run_openai_agent(user_message: str, history: list[dict], ctx: dict, tool_log: list[dict]) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=current_app.config["OPENAI_API_KEY"])
    model = current_app.config.get("OPENAI_MODEL", "gpt-4o-mini")
    tools = [{"type": "function", "function": t} for t in TOOL_DECLARATIONS]

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if ctx.get("user"):
        u = ctx["user"]
        messages.append({"role": "system", "content": f"Authenticated user: {u.full_name} (role={u.role}, email={u.email})."})
    else:
        messages.append({"role": "system", "content": "User is currently a GUEST (not signed in). Require sign-in before creating orders or exposing private order statuses."})
    if ctx.get("active_draft"):
        messages.append({"role": "system", "content": f"Active pending draft in session: {json.dumps(ctx['active_draft'])}"})

    for m in history[-10:]:
        if m["role"] in ("user", "assistant"):
            messages.append({"role": m["role"], "content": m["content"]})
    messages.append({"role": "user", "content": user_message})

    for _ in range(5):
        resp = client.chat.completions.create(model=model, messages=messages, tools=tools, tool_choice="auto")
        msg = resp.choices[0].message
        if not msg.tool_calls:
            return msg.content or "I'm ready to help with your MetalWorks order or tracking request."

        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ],
        })
        for tc in msg.tool_calls:
            try:
                parsed_args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                parsed_args = {}
            result = execute_tool(tc.function.name, parsed_args, ctx)
            tool_log.append({"tool": tc.function.name, "args": parsed_args, "result": result})
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })

    return "I completed the lookups. Please review the details shown on the right or let me know if you'd like to refine anything."


def _run_gemini_agent(user_message: str, history: list[dict], ctx: dict, tool_log: list[dict]) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=current_app.config["GEMINI_API_KEY"])
    model = current_app.config.get("GEMINI_MODEL", "gemini-2.5-flash")

    fn_decls = [
        types.FunctionDeclaration(
            name=t["name"],
            description=t["description"],
            parameters_json_schema=t["parameters"],
        )
        for t in TOOL_DECLARATIONS
    ]
    gemini_tools = [types.Tool(function_declarations=fn_decls)]

    user_info = (
        f"Authenticated user: {ctx['user'].full_name} (role={ctx['user'].role}, email={ctx['user'].email})."
        if ctx.get("user")
        else "User is currently a GUEST (not signed in). Require sign-in before creating orders or exposing private order statuses."
    )
    draft_info = f"\nActive pending draft: {json.dumps(ctx['active_draft'])}" if ctx.get("active_draft") else ""
    sys_instruction = f"{SYSTEM_PROMPT}\n\nSESSION CONTEXT:\n{user_info}{draft_info}"

    contents = []
    for m in history[-10:]:
        role = "user" if m["role"] == "user" else "model"
        contents.append(types.Content(role=role, parts=[types.Part.from_text(text=m["content"])]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=user_message)]))

    for _ in range(5):
        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruction,
                tools=gemini_tools,
                temperature=0.2,
            ),
        )
        calls = getattr(resp, "function_calls", None) or []
        if not calls:
            return resp.text or "I'm ready to help with your MetalWorks order or tracking request."

        contents.append(resp.candidates[0].content)
        fn_parts = []
        for fc in calls:
            args = dict(fc.args) if fc.args else {}
            result = execute_tool(fc.name, args, ctx)
            tool_log.append({"tool": fc.name, "args": args, "result": result})
            fn_parts.append(
                types.Part.from_function_response(name=fc.name, response={"result": result})
            )
        contents.append(types.Content(role="user", parts=fn_parts))

    return "I completed the lookups. Please review the details shown on the right or let me know how you'd like to proceed."


def run_llm_turn(user_message: str, history: list[dict], ctx: dict) -> tuple[str, list[dict], str]:
    """Routes turn to configured LLM provider (gemini | openai | demo) with safe fallback."""
    provider = current_app.config.get("LLM_PROVIDER", "demo")
    tool_log: list[dict] = []

    if provider == "gemini" and current_app.config.get("GEMINI_API_KEY"):
        try:
            reply = _run_gemini_agent(user_message, history, ctx, tool_log)
            return reply, tool_log, "gemini"
        except Exception as exc:
            reply = _run_demo_agent(user_message, history, ctx, tool_log)
            tool_log.append({"tool": "_provider_fallback", "error": str(exc)})
            return reply, tool_log, "demo-fallback"

    if provider == "openai" and current_app.config.get("OPENAI_API_KEY"):
        try:
            reply = _run_openai_agent(user_message, history, ctx, tool_log)
            return reply, tool_log, "openai"
        except Exception as exc:
            reply = _run_demo_agent(user_message, history, ctx, tool_log)
            tool_log.append({"tool": "_provider_fallback", "error": str(exc)})
            return reply, tool_log, "demo-fallback"

    reply = _run_demo_agent(user_message, history, ctx, tool_log)
    return reply, tool_log, "demo"
