# VitaLens Code Review Report

**Reviewer:** REVIEW-AGENT (read-only)
**Date:** 2026-06-02
**Scope:** `backend/app/**`, `frontend/src/**`, Dockerfiles, `docker-compose*.yml`, `.github/workflows/ci.yml`, `.env.example`
**Context:** App handles SENSITIVE HEALTH DATA (meal photos, dietary logs). Reviewed against OWASP, the PRP privacy stance, performance, and code quality.

---

## Severity Summary

| Severity | Count |
|----------|-------|
| CRITICAL | 3 |
| HIGH     | 6 |
| MEDIUM   | 7 |
| LOW      | 5 |

---

## CRITICAL

### C1. Consent is recorded but NEVER enforced — sensitive health data processed without opt-in
> **Fixed:** Scans need data-processing consent, and raw model output is stored only with training consent. Raw output saved before this fix is not cleaned up, and the retention job is still open.

**Files:** `backend/app/routers/scans.py:33-59`, `backend/app/services/scan_service.py:37-118`, `backend/app/services/consent_service.py` (whole)
The PRP privacy stance (`PRPs/vitalens-prp.md:28`) states: *"Health data is sensitive — explicit opt-in consent from day 1; anonymized/aggregated data only for any model/benchmark work."* The `Consent` model and `/consent` endpoints exist, but **no code path ever reads `data_processing_opt_in` or `model_training_opt_in` before processing data.**

- `create_scan` runs the full vision→nutrition→macro pipeline (uploading the user's meal photo to a third-party LLM provider) with **zero consent check**. A user who registers with `data_processing_opt_in=False` (the default — see `schemas/auth.py:19`) can still scan, sending sensitive imagery off-platform without consent.
- `raw_llm_response` (the full LLM output describing the user's meal) is persisted on every scan (`scan_service.py:68-72`) regardless of `model_training_opt_in`. This is the exact "moat/training data" the PRP says must be gated on opt-in and anonymized. It is stored raw, tied to `user_id`, never anonymized.

**Fix:**
1. In `create_scan` router, before the pipeline: `if not consent_service.get_consent(db, current_user.id) or not consent.data_processing_opt_in: raise ForbiddenError("Data-processing consent required")`.
2. Only store `raw_llm_response` when `model_training_opt_in` is true, OR store it in an anonymized form (strip `user_id` linkage; store under a pseudonymous key). Add a documented retention/anonymization job (the `IMAGE_RETENTION_DAYS=90` setting is defined but never used anywhere).

### C2. Production routing is broken — `VITE_API_URL=/api` default produces double-prefix / mis-proxied requests
> **Fixed:** The Docker build calls its own origin, nginx serves the consent page and API separately and accepts 10 MB photos, and CI tests the running stack.

**Files:** `frontend/Dockerfile:15`, `docker-compose.yml:50`, `frontend/nginx.conf:19-36`, `frontend/src/services/authService.ts:17`, `scanService.ts:17`, `diaryService.ts:17`, `billingService.ts:17`
In Docker, `VITE_API_URL` defaults to `/api`. The service clients then build URLs that do not line up with the nginx proxy rules:
- `authService` `ROOT_URL = "/api"` → request `/auth/register` → `/api/auth/register`. nginx `location /api/` proxies to `backend:8000/api/auth/register`, but `/auth/*` lives at the backend **root** → **404**.
- `scanService` `ROOT_URL = "/api"` → `scanApi.post('/api/scans')` → `/api/api/scans` → proxied to `backend:8000/api/api/scans` → **404**.
- Same double-prefix affects diary. `billingService` uses `${VITE_API_URL}/api` = `/api/api` → `/api/api/billing/...` → 404.

The whole app is non-functional under the shipped Docker default. Locally it happens to work only because `.env.example` sets `VITE_API_URL=http://localhost:8000` (absolute root).

**Fix:** Standardize on an absolute backend root for `VITE_API_URL` (no `/api` suffix), and fix `billingService.ts` to not append `/api` itself (it should mirror the others and call `/api/billing/...` against the root). Align nginx so `/api/` and `/auth|/consent` both proxy correctly to the same paths the client requests. Add an integration smoke test that hits `/auth/me` and `/api/scans/quota` through nginx in CI.

### C3. Stripe checkout grants paid tier with no payment verification on `checkout.session.completed`
> **Fixed:** Checkout upgrades only on a settled payment, delayed payments upgrade when they clear, and webhooks are refused if the secret is missing.

**File:** `backend/app/services/billing_service.py:207-223`
`_handle_checkout_completed` unconditionally sets `tier = paid` / `status = "active"` for any `checkout.session.completed` event without checking `payment_status` (`"paid"`) or `mode`. Stripe emits `checkout.session.completed` for sessions that are not yet paid (e.g. async payment methods, `payment_status="unpaid"`). Combined with the fact that **the webhook secret defaults to an empty string** (`config.py:57`) — if `STRIPE_WEBHOOK_SECRET` is unset, signature verification behavior depends on the SDK and an empty secret is a misconfiguration that silently disables the protection — this is a billing-bypass / privilege-escalation risk.

**Fix:** In `_handle_checkout_completed`, require `data_object.get("payment_status") == "paid"` before upgrading. Fail startup (or refuse to process webhooks) if `STRIPE_WEBHOOK_SECRET` is empty rather than attempting verification with a blank secret.

---

## HIGH

### H1. No rate limiting anywhere — login brute-force, scan-cap abuse, webhook flooding
> **Fixed:** Login, sign-up and token refresh are limited per IP, and scans per user. The Stripe webhook is not limited: it checks a signature first, and a refused event could delay an upgrade.

**Files:** `backend/app/main.py` (no middleware), `routers/auth.py:61` (`/login`), `routers/scans.py:33`
There is no `slowapi`/Limiter or any throttling. `/auth/login` accepts unlimited password attempts (credential stuffing on health accounts). `/api/scans` and `/api/billing/webhook` are unthrottled. For a health-data app this is an OWASP A07 (auth failures) gap.
**Fix:** Add `slowapi` with per-IP limits on `/auth/login`, `/auth/register`, `/auth/refresh`, and a per-user limit on `/api/scans`.

### H2. Scan-cap bypass via race condition (TOCTOU)
> **Fixed:** A scan is saved as in progress, under a per-user lock, before the vision call. A PostgreSQL test runs parallel requests.

**Files:** `backend/app/routers/scans.py:41`, `backend/app/services/quota_service.py:53-64,93-111`
`enforce_scan_cap` does a `COUNT` then the pipeline inserts later, with no lock or unique constraint. Concurrent requests all read `used=2` (cap 3), all pass, and all insert — a free user can exceed the daily cap by firing parallel uploads. Each bypass is a real paid-LLM cost.
**Fix:** Enforce atomically: insert the scan row first inside a transaction and re-check the count with `SELECT ... FOR UPDATE` on a per-user/day quota row, or add a counter row with a DB-level check. At minimum, count within the same transaction that inserts the scan.

### H3. Failed scans are counted against the daily cap, enabling self-inflicted lockout and cost leakage
> **Fixed:** Only finished and in-progress scans count. An interrupted scan stops counting after 10 minutes.

**File:** `backend/app/services/scan_service.py:106-118`, `quota_service.py:53-64`
On pipeline failure, a `Scan(status=failed)` row is committed (`scan_service.py:108-116`). `count_scans_today` counts **all** scans regardless of status (no `status` filter), so failed scans consume quota. A user whose vision provider errors 3x is locked out for the day despite no successful scan. Also note the quota count ignores `status`, while DailyLog only counts `complete` — inconsistent accounting.
**Fix:** Filter `count_scans_today` to `status == complete` (and/or `processing`), excluding `failed`.

### H4. `/auth/me` lazy-loads subscription + consent (N+1) on every authenticated page load
> **Fixed:** The user, subscription and consent load in one query.

**Files:** `backend/app/routers/auth.py:32-44`, `dependencies.py:61`, `models/user.py:32-43`
`get_current_user` loads the `User` only; `_to_user_response` then touches `user.subscription` (lazy) and `user.consent` (lazy), firing 2 extra queries per `/auth/me` call. `/auth/me` is hit on every app load and after every token refresh. Quota checks separately re-query `Subscription` (`quota_service.py:45-50`).
**Fix:** Eager-load in `get_current_user` with `joinedload(User.subscription)` and `joinedload(User.consent)` (or `selectinload`) for the `/me` path, or add a dedicated query that joins all three.

### H5. Diary `get_day` / `get_range` casts `created_at` to Date — non-sargable, ignores the index
> **Fixed:** The diary uses UTC time bounds, with an index on user and creation time (run `alembic upgrade head`).

**File:** `backend/app/services/diary_service.py:39-47,139-148`
`cast(Scan.created_at, Date) == day` and `>= start` prevent use of the `ix_scans_user_id` + timestamp index for the range; Postgres cannot use a plain b-tree index on `created_at` when wrapped in `cast(...)`. As scan volume grows this becomes a full scan per diary view. The quota service already uses range bounds (`>= start, <= end`) correctly — diary should too.
**Fix:** Use half-open datetime bounds (`Scan.created_at >= day_start AND < next_day_start`) like `quota_service._utc_day_bounds`, OR add a functional index `CREATE INDEX ON scans ((created_at::date), user_id)`. Also add a composite index `(user_id, created_at)`.

### H6. Frontend/back-end response-shape mismatches — list & range views will break at runtime
> **Fixed:** The scan list, diary range and scan quota types match the API, with tests. The quota mismatch also blocked paid users from scanning.

**Files:** `frontend/src/services/scanService.ts:85-88`, `diaryService.ts:89-94` vs `backend/app/routers/scans.py:62-76`, `diary.py:37-45`
- `listScans` types the response as `Scan[]` and returns `data` directly, but the backend returns `ScanListResponse` = `{items, total, skip, limit}`. `data.map(...)` downstream will fail / render nothing.
- `getRange` expects `DiaryDaySummary[]` but the backend returns `DiaryRangeResponse` = `{start, end, days}`.
**Fix:** Return `data.items` / `data.days` (or change response models). Add typed contract tests.

---

## MEDIUM

### M1. CORS `allow_credentials=True` with wildcard methods/headers; tokens are in localStorage anyway
**File:** `backend/app/main.py:45-51`
`allow_credentials=True` combined with `allow_methods=["*"]`/`allow_headers=["*"]` is permissive. Origins are restricted (good), but the app uses `Authorization: Bearer` from localStorage, not cookies, so `allow_credentials` is unnecessary and broadens exposure.
**Fix:** Set `allow_credentials=False` (Bearer tokens don't need it) and enumerate the methods/headers actually used.

### M2. JWT access tokens cannot be revoked; logout is client-side only
**Files:** `backend/app/auth/jwt.py:43-49`, `frontend/src/context/AuthContext.tsx:75-78`
Logout just clears localStorage; a stolen access token remains valid until expiry (30 min). No `jti`/denylist, no token-version on the user. For health data, consider shorter access TTL + a revocation list, or at least a `token_version` column bumped on logout-all/password-change.

### M3. Tokens in `localStorage` are XSS-exfiltratable
**Files:** `frontend/src/services/api.ts:21-26`, `context/AuthContext.tsx:12-15`
Access + refresh tokens in `localStorage` are readable by any injected script. Refresh tokens (7-day) in localStorage are especially sensitive. Prefer httpOnly cookies for the refresh token, or accept the risk explicitly with a strict CSP. No CSP headers are set anywhere (nginx.conf has none).
**Fix:** Add a strict `Content-Security-Policy` in `nginx.conf`; consider httpOnly cookie for refresh.

### M4. Unauthenticated `/health` exposes service name; no security headers
**Files:** `backend/app/main.py:67-70`, `frontend/nginx.conf`
nginx sets no `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Strict-Transport-Security`, or CSP.
**Fix:** Add standard security headers in `nginx.conf`.

### M5. `update_portion` recomputes from `scan.food_items` after mutating one item, but DailyLog delta logic can drift
**File:** `backend/app/services/scan_service.py:154-188`
`old_totals` is computed from `scan.food_items` *after* the object is loaded but the delta approach (`_apply_daily_log_delta`) accumulates floating-point error over many corrections and can silently diverge from the true sum. Deletes/updates use `max(..., 0.0)` clamps that hide drift.
**Fix:** Recompute the DailyLog for the affected day from scratch (sum of that day's complete scans) instead of incremental deltas; it's a single bounded query.

### M6. Webhook handler returns 200 + raises `ValidationError` (422) inconsistently; Stripe retries on non-2xx
**File:** `backend/app/services/billing_service.py:226-250`, `routers/billing.py:44-57`
Missing/invalid signature raises `ValidationError` → 422. Stripe treats non-2xx as failure and retries; a permanently bad signature will retry indefinitely. Acceptable for forged requests, but unknown-customer events are logged and ignored with 200 (good). Ensure genuinely unprocessable-but-authentic events return 200.
**Fix:** Keep 4xx only for signature failures; return 200 for authentic events you choose to ignore (already done for unknown types).

### M7. `api.ts` shared client is dead/misconfigured code (`/api/v1`) — maintenance trap
**File:** `frontend/src/services/api.ts:8`
The shared `api` instance targets `/api/v1`, which no backend route uses. Every real service deliberately re-implements interceptors to avoid it (see the duplicated NOTE comments in `authService`/`scanService`/`diaryService`/`billingService`). This is ~60 lines of interceptor logic copy-pasted 4x.
**Fix:** Delete `api.ts` or fix its base URL, then have all services share one configured instance. Removes duplication and the `/api/v1` landmine.

---

## LOW

### L1. `SECRET_KEY` / DB creds default to insecure placeholders
**Files:** `backend/app/config.py:29-30`, `.env.example:8`
`SECRET_KEY="change-me-in-production"` and `DATABASE_URL` default to a known value. If env is misconfigured the app boots with a guessable JWT signing key (full auth bypass). No startup guard rejects defaults in `ENVIRONMENT=production`.
**Fix:** Validate in `Settings` that `SECRET_KEY != "change-me-in-production"` when `ENVIRONMENT == "production"`; fail fast.

### L2. No frontend code-splitting; all pages eagerly imported
**File:** `frontend/src/App.tsx:5-14`
Every page is a static import into one bundle. Use `React.lazy` + `Suspense` per route to cut initial JS.

### L3. Refresh-token endpoint reissues a refresh token but does not rotate/invalidate the old one
**File:** `backend/app/routers/auth.py:71-97`
A new refresh token is issued, but the presented one stays valid until expiry (no rotation/reuse detection). Stolen refresh tokens have a 7-day window.
**Fix:** Implement rotating refresh tokens with reuse detection (store last-issued jti per user).

### L4. `model_training_opt_in` opt-out only sets `revoked_at`; no purge of already-collected `raw_llm_response`
**File:** `backend/app/services/consent_service.py:36-41`
Revoking consent does not delete or anonymize previously stored `raw_llm_response`. GDPR right-to-erasure expectation unmet.
**Fix:** On revoke, enqueue anonymization/deletion of that user's stored raw LLM payloads.

### L5. `docker-compose.yml` exposes Postgres-derived creds via `env_file: .env` to all services and binds backend `:8000` publicly
**File:** `docker-compose.yml:27-35`
Backend port `8000` is published to the host even though nginx fronts it; in production only `80/443` should be exposed. `.env` (with all secrets) is passed wholesale to the backend container (acceptable) but also note the frontend build bakes `VITE_API_URL` — ensure no secret env leaks into the client bundle.
**Fix:** Drop the backend `ports:` mapping in the production compose; expose only the frontend.

---

## Positive Findings
- Stripe webhook signature **is** verified before trusting payload (`billing_service.py:69-85,226-236`) — good (the gap is the empty-secret default + payment_status, see C3).
- Per-user ownership checks are correct: `get_scan` filters `Scan.user_id == user_id` (`scan_service.py:124-133`); diary/quota/billing all scope by `current_user.id`. **No IDOR found** on scans/diary/billing.
- SQLAlchemy ORM used throughout with bound parameters — **no SQL injection** surface found.
- Pydantic validation on all inputs; `PortionMultiplier` is a `Literal` allow-list; password `min_length=8`; image type/size validated (`scans.py:43-51`).
- Passwords hashed with bcrypt via passlib (`auth/jwt.py:19,25-32`). No plaintext.
- No `any` types in the TypeScript (verified via grep). No `print()` in Python; `logging` used consistently.
- JWT type-claim discrimination (`access` vs `refresh`) prevents refresh tokens being used as access tokens (`auth/jwt.py:75-81`).
- Good index coverage on FK columns (`user_id`, `scan_id`, `fdc_id`, `stripe_*`) and the `(user_id, log_date)` unique constraint.

---

## Prioritized Top-5 Fixes
1. **C1 — Enforce consent before processing/storing health data.** Gate `create_scan` on `data_processing_opt_in`; gate/anonymize `raw_llm_response` on `model_training_opt_in`. This is the core privacy promise of the product and is currently unimplemented.
2. **C3 — Harden Stripe upgrade path.** Require `payment_status == "paid"` on checkout completion and fail fast if `STRIPE_WEBHOOK_SECRET` is empty. Prevents free upgrade to paid.
3. **C2 — Fix production API routing.** Standardize `VITE_API_URL` + nginx proxy + `billingService` base so the Dockerized app actually reaches the backend; add a CI smoke test through nginx.
4. **H1 + H2 — Add rate limiting and make the scan-cap atomic.** Throttle `/auth/login` (brute force) and close the TOCTOU scan-cap race (cost + abuse).
5. **H4 + H5 — Performance.** Eager-load subscription/consent in `get_current_user` (kills the `/auth/me` N+1), and replace `cast(created_at, Date)` diary filters with indexable datetime ranges (+ composite `(user_id, created_at)` index).
