# AgriConnect AI — From Farm to Market, Smarter and Faster

**Hackathon Problem Statement:** *"An Intelligent Farmer-to-Market Direct Trading and Bidding Platform"* (JNNCE, Shivamogga)

AgriConnect AI is a full-stack, multilingual agri-commerce, real-time auction, cold-chain logistics, and AI market-intelligence platform built with **React + TypeScript + Vite + Tailwind CSS** on the frontend and **Python FastAPI + SQLAlchemy + WebSockets + LangGraph + scikit-learn** on the backend.

---

## Project Objectives

- **Direct Farmer-to-Market Trading (Zero Farmer Fees):** Eliminate middlemen commissions—farmer registration and marketplace trading always carry `platform_fee = 0`.
- **Real-Time Competitive Price Discovery:** Live WebSocket crop auctions with instant outbid notifications and automatic transaction & shipment creation on bid acceptance.
- **Perishable Loss Reduction via Early Orders:** Allow buyers to pre-book upcoming perishable harvests with a 20% wallet advance hold, `+30` loyalty points on farmer confirmation, aggregated cold-storage planning for APMC Trading Centres, and automated refunds on rejection or harvest failure.
- **Multilingual & Voice-First Accessibility:** Full English (`en`), Kannada (`kn`), and Hindi (`hi`) UI and AI advisor with Web Speech API STT/TTS, voice navigation hints, and a 22-scheduled-language registry.
- **Smart Logistics & Market Intelligence:** Capacity- and refrigeration-aware dispatch, Leaflet route maps, role-specific Freight Intelligence, and `scikit-learn` 4-week price & freight load forecasting.
- **Automated Invoices & Transaction Reports:** Event-driven, idempotent generation of sequential PDF/JSON documents (`AGC/{TYPE}/{FY}/{SEQ}`), SHA-256 & QR verification (`/verify/{number}`), Kannada/Hindi/English/bilingual PDF rendering, role-scoped `PDF`/`CSV`/`XLSX` reports, Admin tax configuration & reconciliation, and APScheduler automated statements.

---

## Key Features by Role

1. **Farmer (`always free`)**: 7-metric dashboard, crop listing with image upload/URL & perishable flag, real-time bid comparison, accept/reject bids, early-order confirmation (`+30 pts`), payment wallet & receipts, Equipment Store & non-cash loyalty rewards.
2. **Buyer**: Live marketplace with search & filters (location, max price, min quantity, quality grade, perishable), live bidding, perishable early-order pre-booking, prepaid sandbox wallet with receipts & low-balance alerts, transport booking, Equipment Store compare/checkout.
3. **Logistics Partner**: Incoming delivery request queue (accept/reject), 7-stage status pipeline (`searching` → `delivered`), device/simulated GPS sharing, earnings & fleet info, availability toggle, and **Freight Intelligence** (corridor demand, rate cards, cold-chain early-order loads, 4-week load forecast).
4. **Trading Centre (APMC)**: Dedicated **APMC Trading Hub** for bulk lots & bulk bids, aggregated perishable early-order cold-storage demand, regional mandi price board, and centre-scoped verified reviews.
5. **Admin**: Platform analytics, user/buyer KYC verification, listing removal, bids/transactions/wallet/shipment monitoring, dispute logging & resolution, fraud indicators, review moderation, and prototype drone fleet monitor.

---

## Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, `react-router-dom`, `react-i18next`, Recharts, Leaflet (OpenStreetMap), Web Speech API.
- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, JWT (`python-jose`), HMAC-SHA256 hashing, sliding-window rate limiter, native FastAPI WebSockets.
- **Database:** PostgreSQL (via `DATABASE_URL` / `docker-compose.yml`) or SQLite for local development (26 normalized tables).
- **AI & ML:** LangGraph 7-tool advisor (`get_active_bids`, `get_market_prices`, `forecast_price`, `estimate_transport_cost`, `get_rewards`, `track_shipment`, `recommend_buyers`), optional Gemini/Anthropic LLM keys in `.env` (server-side only) with deterministic DB-grounded fallback, `scikit-learn` Ridge Regression 4-week forecasting, pluggable Whisper/Bhashini speech hooks.

---

## Architecture & Folder Structure

```text
agriconnect-ai/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── README.md
├── backend/
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/        # Initial Alembic schema migration
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py          # FastAPI entrypoint, CORS, lifespan seeding, router mounts
│   │   ├── core/            # Settings, JWT/HMAC security, RBAC deps, rate limiter
│   │   ├── db/              # DeclarativeBase, session lifecycle, idempotent demo seed
│   │   ├── models/          # 26 SQLAlchemy ORM tables
│   │   ├── routers/         # 16 REST & WebSocket routers
│   │   └── services/        # LangGraph AI, Ridge ML, dispatch, wallet, rewards, drone sim
│   └── tests/               # Isolated pytest suite (conftest.py, RBAC, 12-step E2E flow)
└── frontend/
    ├── index.html
    ├── package.json
    ├── tailwind.config.ts
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── i18n/            # English, Kannada, Hindi + 22 scheduled Indian languages
        ├── context/         # Auth, Light/Dark Theme, WebSocket Notifications
        ├── components/      # AppShell, RoleBanner, StatCard, SimulationBadge, LiveRouteMap
        └── pages/           # Login, RolePortal, AddCrop, Marketplace, EarlyOrders, Wallet,
                             # Logistics, FreightIntel, TradingCentre, MarketIntel, AI/Voice,
                             # Store/Rewards, Reviews, Admin
```

---

## Demo Credentials (Simulated Demo OTP: `123456`)

| Role | Mobile | Name | Language | Notes |
|---|---|---|---|---|
| **Farmer** | `9845000001` | Ramesh Gowda | Kannada (`kn`) | Free tier, initial loyalty points |
| **Buyer 1** | `9845000002` | Priya FreshMart Traders | English (`en`) | ₹25,000 sandbox wallet |
| **Buyer 2** | `9845000012` | Nandi Agro Procurement | English (`en`) | ₹25,000 sandbox wallet |
| **Buyer 3** | `9845000022` | Malnad Basket Co. | Kannada (`kn`) | Pending KYC (for Admin verify demo) |
| **Logistics Partner** | `9845000003` | Malnad Cold-Chain Logistics | Kannada (`kn`) | Refrigerated, Mini & Heavy trucks |
| **Trading Centre** | `9845000004` | Shivamogga APMC Hub | Kannada (`kn`) | Bulk lots & cold-storage demand |
| **Admin** | `9845000005` | JNNCE Platform Admin | English (`en`) | Verification, moderation, drones |

---

## Setup & Execution Instructions

### 1. Environment Configuration
```bash
cp .env.example .env
# Optional: set GEMINI_API_KEY or ANTHROPIC_API_KEY in .env (kept strictly server-side).
```

### 2. Backend (FastAPI)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows (or: source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
alembic upgrade head            # Optional; FastAPI lifespan also creates & seeds tables
python -m uvicorn app.main:app --reload --port 8000
```
- Interactive Swagger / OpenAPI docs: `http://localhost:8000/docs`
- Run isolated tests: `pytest -v`

### 3. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
- App URL: `http://localhost:5173`

---

## Implemented vs Simulated Features

| Feature | Status | Notes |
|---|---|---|
| Role-based JWT Auth & RBAC | **Implemented** | Enforced on every FastAPI route |
| Mobile OTP Verification | **Simulated** | Accepts demo OTP `123456` (`is_simulated: true`) |
| Crop Listings & Real-Time WebSocket Bidding | **Implemented** | Live `/ws/listings/{id}` + outbid alerts + auto-close |
| Perishable Early Orders & 20% Escrow | **Implemented** | Wallet hold, farmer confirm (`+30 pts`), rejection/harvest-fail refunds |
| Prepaid Wallet & Gateway Top-Up | **Simulated Gateway** | Atomic DB ledger + simulated top-up gateway & receipts |
| Logistics Dispatch & Freight Intelligence | **Implemented** | Capacity/refrigeration matching + 4-week load forecast |
| Vehicle GPS Tracking | **Simulated GPS** | Leaflet map with `Simulated GPS` tags (supports device GPS push) |
| Market Intelligence & 4-Wk ML Forecast | **Seeded + Live ML** | Agmarknet-style benchmark seed data + Ridge Regression |
| LangGraph AI & Multilingual Voice | **Implemented** | 7 live-DB tools; Web Speech STT/TTS + text fallback |
| Equipment Store, Rewards & Verified Reviews | **Implemented** | Non-cash loyalty points; completed-trade/shipment review enforcement |
| Automated Invoices, Receipts & Credit Notes | **Implemented** | Event-driven, idempotent sequential numbering, SHA-256 + QR verify, Noto Kannada/Hindi/English ReportLab PDFs (`SANDBOX / DEMO` stamp when simulated) |
| Transaction Reports, Reconciliation & Scheduler | **Implemented** | Role-scoped filtered `PDF`/`CSV`/`XLSX` exports, Admin wallet-vs-trade-vs-invoice reconciliation, APScheduler monthly/weekly/daily jobs (optional SMTP hook) |
| Drone Delivery & Fleet Module | **Prototype Simulation** | Weather, battery, geofence & flight step simulation only |

---

## Dataset Attribution & Security Notice

- Mandi benchmark prices (e.g., Shivamogga ₹18/kg, Davanagere ₹21/kg, Bengaluru ₹24/kg for tomatoes) represent **simulated Agmarknet / eNAM-style demo data** seeded for local reproducibility and are explicitly labelled `Simulated` in API payloads and UI badges.
- No API keys, database files, or private credentials are committed; `.env` and `*.db` are excluded via `.gitignore`.


---

## Dataset Import, Model Retraining & Test Lab (Admin `/app/admin/datasets-testlab`)

- **Sources:** Manual file upload (`CSV`, `XLSX`, `JSON`, `ZIP`), Kaggle dataset slug (`KAGGLE_USERNAME` & `KAGGLE_KEY` in `.env`), domain-allowlisted public CSV URLs (`DATASET_URL_ALLOWLIST`), `data.gov.in` resource API (`DATA_GOV_IN_API_KEY`), and Agmarknet sample fixtures. See [DATASET_SOURCES.md](DATASET_SOURCES.md) for provenance & licence rules.
- **Pipeline:** Staging → Column Profiling → Editable Column Mapping (+ saved templates) → Normalization (dates, crop aliases, `quintal`/`ton` → `kg`) → Validation (`price > 0`, `min <= modal <= max`, no future dates, outliers, duplicates) → Quarantine CSV export → Admin Approve (upserts `market_prices` with `Source: <name> (<licence>)`) → Per-dataset Rollback.
- **Model Retraining:** Time-based 80/20 split evaluating persistence baseline vs Ridge Regression (`MAE`, `RMSE`, `MAPE`), promoting to `model_registry` only when better, or reporting `"Not enough data for a reliable forecast"` when rows are insufficient.
- **YAML Test Lab:** `backend/tests/cases/*.yaml` executed via UI or `POST /api/v1/testlab/run`, with run history and CSV export.

---

## 22-Language Audio-First Voice Assistant & Language Matrix

- **Voice UI (`/app/ai-voice`):** Auto-play answers, Play / Replay / Slow (`0.75x`) controls, tap-to-talk mic with waveform, on-screen captions, spoken errors, native-script tiles for all **22 scheduled Indian languages + English** with `"Hear sample"`, localized quick chips, `"Read Dashboard Cards Aloud"` / `"Read Prices Aloud"` buttons, editable multilingual voice-navigation intent table, spoken/tapped confirmation for money actions, and opt-in recording privacy (`save_recording=false` by default).
- **Provider Auto-Fallback (`.env` only):**
  - STT: `Bhashini` (`BHASHINI_API_KEY`, `BHASHINI_USER_ID`) → `Whisper / AI4Bharat` (`WHISPER_API_KEY`, `AI4BHARAT_API_KEY`) → `Demo voice` / browser Web Speech API.
  - TTS: `Bhashini` → `Indic-TTS` (`INDIC_TTS_API_KEY`) → `Demo voice` cached WAV (`VOICE_ENABLE_DEMO_MOCK=true`) / browser speech.
- **Language Support Matrix (`/app/admin/language-matrix`):** Runs 5 golden queries per language across all 23 languages + 5 negative tests (silence, unsupported language, provider timeout, missing data, prompt injection). Any failing language is automatically marked `text_only`.

### Known Limitations
- Without live Bhashini / AI4Bharat / Whisper / Indic-TTS API keys in `.env`, server-side audio uses the offline **Demo voice** WAV synthesizer and browser Web Speech API; languages marked `text_only` display a localized notice and fall back to text.
- Wallet top-ups, OTP (`123456`), GPS simulation, and drone telemetry are sandboxed/simulated for demo safety (`farmer` wallet top-up is strictly blocked with HTTP `403`; Farmers use read-only `/app/earnings`).

### Windows Run Commands
```powershell
# Backend (from backend/)
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.db.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Backend Tests (from backend/)
.\.venv\Scripts\python.exe -m pytest -v

# Frontend (from frontend/)
npm run dev
npm run build
```
