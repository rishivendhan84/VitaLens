# VitaLens

> Snap a photo of your meal, get an instant macro & nutrient breakdown — and over time, coaching that learns your habits.

VitaLens is a web-first freemium SaaS. A user photographs their food, a fast vision LLM identifies the items and estimates portions, and each item is grounded against a real nutrition database (USDA FoodData Central) for accurate macros. Results render as an editable item list with a one-tap portion stepper, and every meal is logged to a daily diary that fuels longitudinal insight.

**The strategic bet:** competitors win on scan speed/accuracy; VitaLens wins on what happens *after* the scan — a compounding data flywheel that powers coaching rivals can't copy. See [project_brief.md](project_brief.md) for the full product thesis.

---

## Features (v1 / MVP)

- 📸 **Photo scan → structured breakdown** — vision LLM identifies foods and estimates portions, returned as strict JSON.
- 🥗 **Macro grounding** — each food is mapped to a nutrition DB for real numbers, then scaled by portion (the LLM never does the macro math).
- ✏️ **Editable item list** — one-tap portion stepper (½× · 1× · 1.5× · 2×); macros recalculate live.
- 📔 **Daily diary** — every scan logs to the day; single-day and date-range views with running macro totals.
- 🔐 **Auth** — email/password (JWT access + refresh) with Google OAuth support.
- 🚦 **Freemium quota** — soft daily scan cap on the free tier (default 3/day), unlimited on paid.
- 💳 **Billing** — Stripe checkout, customer portal, and webhook-driven subscription state.
- 🛡️ **Consent & privacy** — explicit health-data opt-in flow gating data use, by design from day 1.

---

## Tech Stack

| Layer | Choice |
|-------|--------|
| **Backend** | FastAPI · Python 3.11+ · SQLAlchemy 2.0 · Alembic |
| **Frontend** | React 18 · TypeScript · Vite · Tailwind CSS · Framer Motion · TanStack Query |
| **Database** | PostgreSQL 15 |
| **Auth** | JWT (python-jose) + bcrypt · Google OAuth |
| **Vision** | Pluggable vision LLM (Gemini / OpenAI / Anthropic) with structured JSON output; cheap model for free scans, optional premium model for paid scans |
| **Nutrition data** | Nutritionix (branded + restaurant foods) with automatic USDA FoodData Central fallback, or USDA-only |
| **Payments** | Stripe |
| **Storage** | S3-compatible object storage (boto3) for meal images, with retention policy |
| **Deploy** | Docker · docker-compose · GitHub Actions CI | vercel

---

## Project Structure

```
VitaLens/
├── backend/
│   ├── app/
│   │   ├── main.py, config.py, database.py, dependencies.py, exceptions.py
│   │   ├── models/      # user, scan, food_item, daily_log, subscription, consent
│   │   ├── schemas/     # Pydantic request/response contracts
│   │   ├── routers/     # auth, consent, scans, diary, billing
│   │   ├── services/    # vision, nutrition, macro, scan, diary, quota, billing, auth, consent
│   │   └── auth/        # JWT helpers
│   ├── alembic/         # migrations
│   └── tests/           # pytest suite
├── frontend/
│   └── src/
│       ├── components/  # auth, scan, diary, dashboard, billing, layout, ui
│       ├── pages/       # Login, Register, Consent, Dashboard, Diary, Scan, ScanResult, Pricing, Billing
│       ├── hooks/       # useAuth, useScans, useDiary, useBilling
│       ├── services/    # axios API clients
│       ├── context/     # AuthContext
│       └── types/
├── docker-compose.yml          # postgres + backend + frontend (nginx)
├── docker-compose.dev.yml
└── .github/workflows/ci.yml
```

---

## API Overview

All routers are mounted in [backend/app/main.py](backend/app/main.py). Interactive docs at `http://localhost:8000/docs`.

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/auth/register` | Create account |
| `POST` | `/auth/login` | Obtain access + refresh tokens |
| `POST` | `/auth/refresh` | Refresh access token |
| `GET`  | `/auth/me` | Current user |
| `GET` / `POST` | `/consent/` | Read / grant health-data consent |
| `POST` | `/api/scans` | Upload a photo → create a scan |
| `GET`  | `/api/scans` | List scans |
| `GET`  | `/api/scans/quota` | Remaining daily scan quota |
| `GET`  | `/api/scans/{id}` | Get a scan |
| `PATCH`| `/api/scans/{id}/items/{item_id}` | Adjust an item's portion (live macro recalc) |
| `DELETE`| `/api/scans/{id}` | Delete a scan (rolls back its diary contribution) |
| `GET`  | `/api/diary` | Today's diary day |
| `GET`  | `/api/diary/range` | Diary over a date range |
| `GET`  | `/api/diary/{log_date}` | A specific day |
| `POST` | `/api/billing/checkout` | Start Stripe checkout |
| `POST` | `/api/billing/portal` | Open Stripe customer portal |
| `POST` | `/api/billing/webhook` | Stripe webhook receiver |
| `GET`  | `/api/billing/subscription` | Current subscription status |
| `GET`  | `/health` | Liveness/readiness probe |

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- PostgreSQL 15 (or use Docker)

### 1. Environment

```bash
cp .env.example .env
# Fill in SECRET_KEY, VISION_API_KEY, USDA_FDC_API_KEY, Stripe keys, etc.
```

Key variables (see [.env.example](.env.example) for the full list): `DATABASE_URL`, `SECRET_KEY`, `VISION_PROVIDER` / `VISION_API_KEY` / `VISION_MODEL`, `USDA_FDC_API_KEY`, `STRIPE_SECRET_KEY`, `FREE_TIER_DAILY_SCAN_CAP`, `VITE_API_URL`.

#### External API keys (food analysis)

| Key | Required? | What it buys |
|-----|-----------|--------------|
| `VISION_API_KEY` | **Yes** | Food identification + portion estimation on every scan (default: Gemini Flash — cheap, fast). |
| `USDA_FDC_API_KEY` | **Yes** (free at [fdc.nal.usda.gov](https://fdc.nal.usda.gov/api-key-signup.html)) | Macro grounding for generic foods; also the fallback provider. |
| `NUTRITIONIX_APP_ID` / `NUTRITIONIX_API_KEY` | Recommended for production | Branded + restaurant food coverage and better name matching. Set `NUTRITION_PROVIDER=nutritionix`; USDA remains the automatic fallback on any error or miss. |
| `VISION_MODEL_PREMIUM` (+ optional `VISION_PROVIDER_PREMIUM` / `VISION_API_KEY_PREMIUM`) | Optional | A stronger vision model (e.g. `claude-sonnet-5` or `gpt-4o`) used **only for paid-tier scans**; free scans always stay on the cheap model. |

### 2. Run with Docker (recommended)

```bash
docker compose up -d --build
docker compose exec backend alembic upgrade head   # create the tables (first run)
# Frontend → http://localhost
# Backend  → http://localhost:8000  (docs at /docs)
```

### 3. Run locally

**Backend** — http://localhost:8000

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload
```

**Frontend** — http://localhost:5173

```bash
cd frontend
npm install
npm run dev
```

---

## Testing & Validation

```bash
# Backend
cd backend
ruff check .
pytest                 # add --cov=app for coverage

# Frontend
cd frontend
npm run lint
npm run type-check
npm run build
```

---

## How the Scan Pipeline Works

```
Photo
  → Image optimizer   downscale/re-encode (Pillow) → 5–20x smaller payload
  → Vision LLM        identify foods + estimate portions → strict JSON
                      (premium model for paid users when configured)
  → Nutrition DB      map each food to real macro values, all items in parallel
                      (Nutritionix → USDA fallback, shared TTL cache)
  → Macro service     multiply by estimated portion
  → Editable result   user adjusts portions; macros recalc live
  → Daily diary       logged; trends/coaching update in the background
```

Grounding macros in a database rather than trusting LLM arithmetic is more accurate, cheaper per scan (~$0.001–$0.005), and more defensible. Details in [project_brief.md](project_brief.md).

**Performance engineering** (scan latency is the product):

- **Image preprocessing** — uploads are downscaled to `VISION_MAX_IMAGE_DIM` and re-encoded as JPEG before the vision call, cutting upload + inference time and token cost with no recognition loss ([image_service.py](backend/app/services/image_service.py)).
- **Parallel nutrition lookups** — a multi-item meal resolves all unique foods concurrently, so latency is the slowest lookup, not the sum ([scan_service.py](backend/app/services/scan_service.py)).
- **Shared lookup cache** — food names repeat heavily across users; a process-wide TTL cache means "chicken breast" costs one upstream call per few hours ([nutrition_service.py](backend/app/services/nutrition_service.py)).
- **Pooled, retrying HTTP** — one keep-alive connection pool for all providers plus exponential-backoff retries on 429/5xx/transport errors ([http_utils.py](backend/app/services/http_utils.py)).
- **Graceful degradation** — Nutritionix outages fall back to USDA; undecodable images pass through unoptimized; a provider hiccup retries before failing the scan.

---

## Roadmap (deferred to v2+)

- Conversational AI coach, proactive nudges & meal-swap suggestions
- Weekly insight reports
- PWA / mobile apps
- Barcode scanning & restaurant menus
- Wearable / Apple Health integrations

---

## Development Notes

This repository was scaffolded with a context-engineering workflow — define the product in [INITIAL.md](INITIAL.md), generate a blueprint with `/generate-prp`, then build with `/execute-prp`. Project rules live in [CLAUDE.md](CLAUDE.md); per-domain patterns are in [skills/](skills/) and agent roles in [agents/](agents/).

Nutritionix for US nation's nutrition API 
