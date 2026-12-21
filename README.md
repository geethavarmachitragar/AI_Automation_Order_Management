# MetalWorks — Conversational AI Order Management System

An independent, full-stack **Conversational AI Order Management System** for metal manufacturing with DB-grounded LLM tool calling, live inventory lookup, approved pricing rules, customer-confirmed order creation, chat-based order tracking, configurable admin workflows, and automated notifications.

> **Complete Isolation:** MetalWorks uses its own dedicated `venv/`, its own `requirements.txt`, its own MySQL database (`metalworks_db`), its own `.env`, and its own Git repository inside `d:\AI_Automation_MetalWorks`. No other projects, global Python environments, or databases are touched.

---

## Tech Stack

- **Backend:** Python, Flask, Flask-SQLAlchemy, PyMySQL, cryptography, python-dotenv, Werkzeug
- **AI Agent:** Provider-agnostic tool-calling orchestrator supporting **Gemini API** (`google-genai`), **OpenAI API** (`openai`), and a grounded **demo fallback** (`LLM_PROVIDER=demo`)
- **Database:** Dedicated **MySQL 8** database (`metalworks_db`)
- **Frontend:** Custom futuristic dark-themed HTML5, CSS3, and Vanilla JavaScript (no external framework bloat)
- **Notifications / Automation:** In-app DB log + optional **SMTP email** + optional **n8n webhook**
- **Testing:** `pytest` (isolated in-memory test database)

---

## 1. Activate the Isolated Virtual Environment

```powershell
cd d:\AI_Automation_MetalWorks
.\venv\Scripts\Activate.ps1
```

*(If PowerShell execution policy restricts activation, you can run commands directly using `.\venv\Scripts\python.exe`.)*

---

## 2. Install Project Dependencies (Inside `venv` Only)

Dependencies are already installed in `venv`. To reinstall or reproduce on another machine:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

---

## 3. Configure the Dedicated MySQL Database (`metalworks_db`)

1. Open `database/init_db.sql` and replace `CHANGE_ME_METALWORKS_DB_PASS` with a strong password.
2. Run the bootstrap script with your MySQL root account (this **only** creates `metalworks_db` and `metalworks_user` — no existing databases are modified):

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p < database/init_db.sql
```

3. Update `.env` (copied from `.env.example`) with the matching `DB_PASSWORD`:

```env
DB_HOST=127.0.0.1
DB_PORT=3306
DB_NAME=metalworks_db
DB_USER=metalworks_user
DB_PASSWORD=your-exact-password-here
```

4. Create tables and seed sample metal products, pricing rules, configurable statuses, sample orders, and demo users:

```powershell
.\venv\Scripts\python.exe database/seed_data.py
```

### Default Seeded Demo Accounts (configurable in `.env`)
- **Customer:** `alex.mercer@apexfab.local` / `ChangeMe@User123`
- **Admin:** `admin@metalworks.local` / `ChangeMe@Admin123`

---

## 4. Configure AI Agent & Optional Automation (`.env`)

- **Gemini API:** set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=...`
- **OpenAI API:** set `LLM_PROVIDER=openai` and `OPENAI_API_KEY=...`
- **Offline / Demo Mode (default):** `LLM_PROVIDER=demo` runs a grounded rule-based tool caller directly against `metalworks_db` without needing external API keys.
- **Email Notifications (optional):** set `ENABLE_EMAIL_NOTIFICATIONS=true` and SMTP variables.
- **n8n Webhook (optional):** set `ENABLE_N8N_WEBHOOK=true` and `N8N_WEBHOOK_URL=...`.

---

## 5. Run the Application

```powershell
.\venv\Scripts\python.exe run.py
```

Open **`http://127.0.0.1:5001`** in your browser.

---

## 6. Run the Automated Test Suite

Tests cover conversation follow-ups, spec validation, DB grounding, auth & ownership checks, explicit order confirmation, configurable status transitions, notifications, and human-support escalations:

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

---

## 7. Prepare for Your Separate GitHub Repository

A fresh Git repository is initialized in `d:\AI_Automation_MetalWorks` with `.gitignore` excluding `venv/` and `.env`:

```powershell
git status
git add .
git commit -m "Initial MetalWorks Conversational AI Order Management System"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```

---

## Website Pages

- **Customer / Public:** `/`, `/catalog`, `/catalog/<id>`, `/assistant`, `/track`, `/orders`, `/orders/<order_code>`, `/profile`, `/login`, `/register`
- **Admin (Role-Protected):** `/admin`, `/admin/orders`, `/admin/inventory`, `/admin/statuses`, `/admin/support`, `/admin/notifications`

## Controlled AI Agent Tools

1. `search_products` — Catalogue lookup from MySQL
2. `check_inventory` — Live available/reserved stock & warehouse location
3. `get_price_estimate` — Approved pricing-rule calculation from MySQL
4. `prepare_order_summary` — Validates specs & saves a server-side draft awaiting confirmation
5. `create_order` — Transactional write **only after** authentication, validation & explicit confirmation
6. `get_order_status` — Ownership-verified latest recorded status & audit trail
7. `request_human_support` — Escalates custom/unusual/unresolved enquiries to Admin Support inbox

---

## Live Deployment (Free — Render)

This repository includes `render.yaml`, `Procfile`, and `.python-version` so it can be deployed with zero code changes:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/geethavarmachitragar/AI_Automation_Order_Management)

1. Push the latest changes to GitHub (`git add . && git commit -m "Add Render deployment config" && git push`).
2. Click **Deploy to Render** above (or go to [render.com](https://render.com) → **New → Blueprint** and select `AI_Automation_Order_Management`).
3. Wait for the build and health check (`/api/health`) to turn green.
4. Copy the generated `https://...onrender.com` URL and paste it into your GitHub repository's **About → Website** field.

> **Notes:**
> - Default cloud demo mode uses `LLM_PROVIDER=demo` and an auto-seeded SQLite database (`/tmp/metalworks.db`) so anyone can test all features immediately. Data resets on free-tier restarts/redeploys.
> - For permanent cloud MySQL (e.g., Aiven or TiDB), replace `DATABASE_URL` in Render's **Environment** tab.
> - For live Gemini AI instead of demo mode, set `LLM_PROVIDER=gemini` and add `GEMINI_API_KEY` in Render's **Environment** tab.
> - Remember to change default seeded demo passwords via `DEFAULT_ADMIN_PASSWORD` / `DEFAULT_CUSTOMER_PASSWORD` if needed.
