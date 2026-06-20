# PRP: VitaLens

> Implementation blueprint for parallel agent execution

---

## METADATA

| Field | Value |
|-------|-------|
| **Product** | VitaLens |
| **Type** | SaaS (Freemium, B2C health/nutrition) |
| **Version** | 1.0 |
| **Created** | 2026-06-02 |
| **Complexity** | High |

---

## PRODUCT OVERVIEW

**Description:** A web-first SaaS that turns a photo of a meal into a nutrient & macro breakdown. A vision LLM identifies foods and estimates portions; macros are grounded against a real nutrition database (USDA FoodData Central). Over time, longitudinal scan data feeds a coaching layer that becomes the defensible moat.

**Value Proposition:** Competitors win on scan speed/accuracy. VitaLens wins on what happens *after* the scan — every scan and every portion correction feeds a profile that makes coaching smarter and rivals can't copy. Users pay for the coaching layer and unlimited scans.

**Strategic constraints carried into the build:**
- **Hybrid accuracy model** — never trust the LLM's macro math. LLM identifies foods + estimates portions → map to nutrition DB for real macros → multiply by portion.
- **Cheap vision model for all scans** (free + paid) to keep per-scan cost at ~$0.001–$0.005.
- **Health data is sensitive** — explicit opt-in consent from day 1; anonymized/aggregated data only for any model/benchmark work (GDPR-aware).
- **Paywall gates coaching**, with a soft free scan cap (~3/day) as a backup upgrade trigger.

**MVP Scope (v1):**
- [ ] Photo upload + scan → structured macro breakdown (hybrid LLM + nutrition DB)
- [ ] Editable item list with one-tap portion stepper (½× · 1× · 1.5× · 2×), live macro recalc
- [ ] Daily log / diary view with running macro totals
- [ ] Basic account + JWT auth
- [ ] Free-tier scan cap + simple paid upgrade (Stripe)
- [ ] Consent flow + privacy basics

**Deferred to v2+:** Conversational AI coach, proactive nudges & meal-swaps, weekly insight reports, native mobile apps (PWA bridges early), barcode/restaurant menus, wearable/Apple Health integrations.

---

## TECH STACK

| Layer | Technology | Skill Reference |
|-------|------------|-----------------|
| Backend | FastAPI + Python 3.11+ | skills/BACKEND.md |
| Frontend | React + TypeScript + Vite (PWA-ready) | skills/FRONTEND.md |
| Database | PostgreSQL + SQLAlchemy (JSONB for raw scan results) | skills/DATABASE.md |
| Auth | JWT + bcrypt (Google OAuth optional) | skills/BACKEND.md |
| UI | Chakra UI / Tailwind + Framer Motion | skills/FRONTEND.md |
| Vision | Fast vision LLM w/ strict JSON output (Gemini Flash / GPT-4o-mini / Claude Haiku tier) | skills/BACKEND.md |
| Nutrition data | USDA FoodData Central (free) → upgrade path to Nutritionix/Edamam | skills/BACKEND.md |
| Storage | Object storage for meal images + retention policy | skills/DEPLOYMENT.md |
| Payments | Stripe subscriptions | skills/BACKEND.md |
| Testing | pytest + React Testing Library | skills/TESTING.md |
| Deployment | Docker + GitHub Actions | skills/DEPLOYMENT.md |

---

## DATABASE MODELS

### User
- `id`, `email`, `hashed_password`, `full_name`, `is_active`, `is_verified`, `oauth_provider`, `created_at`
- Relationships: → Subscription (1:1), → Consent (1:1), → Scan (1:N), → DailyLog (1:N)

### Consent
- `id`, `user_id` (FK), `data_processing_opt_in` (bool), `model_training_opt_in` (bool), `consent_version`, `granted_at`, `revoked_at`
- One row per user; tracks explicit opt-in for sensitive health-data processing and anonymized model use.

### Subscription
- `id`, `user_id` (FK), `tier` (enum: `free` | `paid`), `stripe_customer_id`, `stripe_subscription_id`, `status`, `current_period_end`, `created_at`
- Drives scan-cap enforcement and coaching-layer gating.

### Scan
- `id`, `user_id` (FK), `image_url`, `vision_model`, `raw_llm_response` (JSONB), `status` (enum: `processing` | `complete` | `failed`), `total_calories`, `total_protein`, `total_carbs`, `total_fat`, `created_at`
- Relationships: → FoodItem (1:N). `raw_llm_response` preserves the original LLM JSON for moat/audit; computed totals are DB-grounded.

### FoodItem
- `id`, `scan_id` (FK), `name`, `fdc_id` (USDA FoodData Central ID), `base_calories`, `base_protein`, `base_carbs`, `base_fat` (per base serving from nutrition DB), `estimated_portion` (LLM estimate), `portion_multiplier` (user correction: 0.5 / 1 / 1.5 / 2), `was_corrected` (bool)
- Effective macros = base macros × estimated_portion × portion_multiplier. Every correction (`was_corrected`) is clean training/moat data.

### DailyLog
- `id`, `user_id` (FK), `log_date` (date), `total_calories`, `total_protein`, `total_carbs`, `total_fat`, `scan_count`
- Aggregates scans per day; powers the diary view and (future) coaching trends. Unique on (`user_id`, `log_date`).

### ScanQuota (or derived)
- Tracked via daily scan count vs. tier cap (free ≈ 3/day). May be computed from `Scan.created_at` per UTC day rather than a stored table.

---

## MODULES

### Module 1: Authentication & Consent
**Agents:** DATABASE-AGENT + BACKEND-AGENT + FRONTEND-AGENT

**Backend Endpoints:**
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /auth/register | Create account |
| POST | /auth/login | Get access + refresh tokens |
| POST | /auth/refresh | Refresh access token |
| GET | /auth/me | Current user + tier + consent status |
| POST | /consent | Record/update opt-in consent |
| GET | /consent | Get current consent state |

**Frontend Pages:**
| Route | Page | Components |
|-------|------|------------|
| /login | LoginPage | LoginForm, GradientButton |
| /register | RegisterPage | RegisterForm, ConsentCheckboxes |
| /consent | ConsentPage | ConsentFlow, PrivacyExplainer |

---

### Module 2: Scan & Macro Breakdown (Core Wedge)
**Agents:** BACKEND-AGENT + FRONTEND-AGENT

**Backend Endpoints:**
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/scans | Upload image → run hybrid pipeline (vision LLM → nutrition DB) → return structured scan |
| GET | /api/scans/{id} | Get a scan with food items |
| GET | /api/scans | List user's scans (paginated) |
| PATCH | /api/scans/{id}/items/{item_id} | Update `portion_multiplier`; recompute & persist macros |
| DELETE | /api/scans/{id} | Delete a scan |
| GET | /api/scans/quota | Remaining scans today vs. tier cap |

**Pipeline service (BACKEND-AGENT):** `vision_service` (image → strict-JSON food list + portion estimates) → `nutrition_service` (map each food to USDA `fdc_id`, fetch base macros) → `macro_service` (base × portion × multiplier) → persist Scan + FoodItems. Enforce scan-cap middleware before invoking the (paid) vision call.

**Frontend Pages:**
| Route | Page | Components |
|-------|------|------------|
| /scan | ScanPage | ImageUploader, ScanProgress |
| /scan/:id | ScanResultPage | EditableItemList, FoodItemRow, PortionStepper, LiveMacroSummary |

---

### Module 3: Daily Diary
**Agents:** BACKEND-AGENT + FRONTEND-AGENT

**Backend Endpoints:**
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | /api/diary | Today's log (totals + scans) |
| GET | /api/diary/{date} | Log for a specific date |
| GET | /api/diary/range | Logs across a date range (trend preview) |

**Frontend Pages:**
| Route | Page | Components |
|-------|------|------------|
| /diary | DiaryPage | DayHeader, MacroTotals, MealCardList |
| / | DashboardPage | TodaySummary, ScanCta, RecentScans |

---

### Module 4: Subscription & Paywall
**Agents:** BACKEND-AGENT + FRONTEND-AGENT

**Backend Endpoints:**
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /api/billing/checkout | Create Stripe checkout session (upgrade to paid) |
| POST | /api/billing/portal | Stripe customer portal session |
| POST | /api/billing/webhook | Stripe webhook → sync subscription status |
| GET | /api/billing/subscription | Current tier + status |

**Gating rules:** free tier = ~3 scans/day + basic per-meal results + limited history. Paid = unlimited scans + coaching layer (deferred) + full history + export. Enforce via scan-cap middleware (Module 2) and tier checks.

**Frontend Pages:**
| Route | Page | Components |
|-------|------|------------|
| /pricing | PricingPage | PlanCard, UpgradeButton |
| /settings/billing | BillingPage | SubscriptionStatus, ManageBillingButton |

---

## PHASE EXECUTION PLAN

**Phase 1: Foundation (4 agents in parallel)**
- DATABASE-AGENT: User, Consent, Subscription, Scan, FoodItem, DailyLog models + migrations + database.py
- BACKEND-AGENT: main.py, config.py, project structure, settings, logging, external-service clients (vision LLM, USDA, Stripe) scaffolding
- FRONTEND-AGENT: Vite + TS setup, folder structure, base components, routing, auth context, API service layer
- DEVOPS-AGENT: Dockerfiles, docker-compose, env files, object storage config, GitHub Actions CI

**Validation Gate 1:** `pip install`, `alembic upgrade head`, `npm install`, `docker-compose config`

**Phase 2: Modules (backend + frontend parallel per module)**
- Auth & Consent Module: JWT + consent endpoints + Login/Register/Consent pages
- Scan Module: hybrid pipeline endpoints + ScanPage/ScanResultPage (PortionStepper, live recalc)
- Diary Module: diary endpoints + DiaryPage/Dashboard
- Subscription Module: Stripe endpoints + scan-cap middleware + Pricing/Billing pages

**Validation Gate 2:** `ruff check backend/`, `mypy`, `npm run lint`, `npm run type-check`

**Phase 3: Quality (3 agents in parallel)**
- TEST-AGENT: pytest (pipeline mocking for vision LLM + USDA) + RTL tests, 80%+ coverage
- REVIEW-AGENT: Security audit (health-data handling, consent enforcement, Stripe webhook signature verification, JWT), performance review (scan pipeline cost/latency)
- RESEARCH-AGENT: Validate USDA FoodData Central mapping approach + vision JSON contract best practices

**Final Validation:** Full test suite, docker build, health checks, end-to-end scan pipeline smoke test (mocked external calls)

---

## VALIDATION GATES

| Gate | Commands |
|------|----------|
| 1 | `alembic upgrade head`, `npm install`, `docker-compose config` |
| 2 | `ruff check backend/`, `npm run type-check` |
| 3 | `pytest --cov --cov-fail-under=80`, `npm test` |
| Final | `docker-compose up -d`, `curl localhost:8000/health` |

---

## ENVIRONMENT VARIABLES

```env
# Core
DATABASE_URL=postgresql://user:password@localhost:5432/vitalens
SECRET_KEY=your-secret-key
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
VITE_API_URL=http://localhost:8000

# Auth (optional OAuth)
GOOGLE_CLIENT_ID=your-client-id
GOOGLE_CLIENT_SECRET=your-secret

# Vision LLM (cheap model for all scans)
VISION_PROVIDER=gemini|openai|anthropic
VISION_API_KEY=your-vision-key
VISION_MODEL=gemini-1.5-flash

# Nutrition database
USDA_FDC_API_KEY=your-usda-key
# NUTRITIONIX_APP_ID= / NUTRITIONIX_API_KEY=  (future upgrade)

# Object storage (meal images + retention)
STORAGE_BUCKET=vitalens-meals
STORAGE_ACCESS_KEY=xxx
STORAGE_SECRET_KEY=xxx
IMAGE_RETENTION_DAYS=90

# Payments
STRIPE_SECRET_KEY=sk_xxx
STRIPE_WEBHOOK_SECRET=whsec_xxx
STRIPE_PRICE_ID_PAID=price_xxx

# Tier limits
FREE_TIER_DAILY_SCAN_CAP=3
```

---

## NEXT STEP

Execute with parallel agents:
/execute-prp PRPs/vitalens-prp.md
