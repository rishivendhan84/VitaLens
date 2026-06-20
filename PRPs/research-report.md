# VitaLens — Research & Validation Report

> RESEARCH-AGENT review of the implemented backend (`backend/app/**`) and frontend
> (`frontend/src/**`) against `PRPs/vitalens-prp.md`, `project_brief.md`, and current
> best practices. Read-only; no code was modified.
>
> Validated against the four strategic bets: **coaching/data-moat wedge**,
> **hybrid vision→nutrition-DB accuracy**, **cheap-model economics**, and
> **health-data compliance**.

Priority legend: **[v1-blocker]** ships-breaking or compliance-critical · **[v1-nice]**
should land in MVP but not blocking · **[v2]** defer.

---

## TOP 5 (do these first)

1. **[v1-blocker] API base-URL mismatch breaks every non-scan call.** `frontend/src/services/api.ts`
   sets `BASE_URL = ${VITE_API_URL}/api/v1`, but the backend mounts routers at `/auth`,
   `/consent`, `/api/scans`, `/api/diary`, `/api/billing` — there is **no `/api/v1`**.
   `authService`, `diaryService`, `billingService`, `scanService` each silently work
   around this by building their own root-based axios client, but the shared `api.ts`
   client (and `oauth2_scheme tokenUrl="/api/v1/auth/login"` in `dependencies.py`) still
   point at the dead `/api/v1` prefix. Pick one convention (recommend adding a real
   `/api/v1` prefix on the backend routers) and delete the four duplicated axios clients.

2. **[v1-blocker] Sync SQLAlchemy `Session` used inside `async def` routes blocks the
   event loop.** Every router is `async def` but depends on a synchronous `Session`
   (`database.py` → `create_engine` + `sessionmaker`) and calls blocking `db.query(...)`
   directly. In `scan_service.create_scan` the sync session is held open across two
   `await`ed network calls (vision + USDA), so a slow scan ties up a DB connection and the
   handler runs blocking I/O on the event-loop thread. Either (a) make the DB-touching
   route bodies `def` (FastAPI auto-offloads sync endpoints to a threadpool) or
   (b) wrap blocking DB work in `run_in_threadpool` / `asyncio.to_thread`, or (c) move to
   `async` SQLAlchemy + asyncpg. For MVP, (a) is the cheapest correct fix.

3. **[v1-blocker] Object storage is stubbed — `image_url` is always null and
   `IMAGE_RETENTION_DAYS` is never enforced.** `boto3` is in `requirements.txt` but
   imported nowhere; `create_scan` reads image bytes into memory, runs the pipeline, and
   never persists the image. Consequences: (a) the moat/audit trail has no image to
   re-analyze; (b) the retention policy the privacy story depends on is vapor; (c) the
   frontend `Scan.image_url: string` type is wrong (backend returns `null`). Implement a
   `storage_service` (S3/MinIO put_object → store key, not a public URL) **or** explicitly
   descope images-at-rest for v1 and update the type to `string | null`. See §4/§5.

4. **[v1-blocker] No GDPR data-subject rights endpoints (export / erasure / consent
   revocation effects).** Consent capture exists (`consent_service`, register flow), but
   for sensitive health data GDPR also requires: right to erasure (delete account + all
   scans/images/logs), right to access/portability (export), and a defined effect when
   `model_training_opt_in` is revoked. None exist. `upsert_consent` flips `revoked_at` but
   nothing downstream reads consent before processing or training-data extraction. At
   minimum ship account-deletion + a consent gate the pipeline actually checks. See §4.

5. **[v1-blocker] Nutrition matching is `pageSize=1` "first hit" with no fuzzy/quality
   guardrails — the accuracy bet's weakest link.** `nutrition_service._search` asks USDA
   for exactly one result and trusts it. A miss returns `NutritionMacros.empty()` (all
   zeros) and the food is silently logged with 0 kcal — invisible to the user and
   corrupting daily totals and moat data. No branded/portion-size disambiguation, no
   "low-confidence" flag, no surfacing of "couldn't match." Fetch top-N, score by name
   similarity + dataType preference, and mark unmatched items so the UI can prompt. See §2.

---

## 1. FastAPI / backend best practices

- **[v1-blocker]** *Sync session in async routes* — see TOP-5 #2.
- **[v1-blocker]** *Duplicated `get_db`*: defined in both `database.py` and
  `dependencies.py`. Routers import from `dependencies`; the `database.py` copy is dead.
  Collapse to one to avoid two divergent session lifecycles.
- **[v1-nice]** *DB session spans external I/O in the scan pipeline.* Even after fixing
  threadpool offload, restructure `create_scan` so the vision + USDA calls happen
  **before** opening/holding the DB transaction, then persist quickly. This frees the
  connection pool during the slow (1–5 s) network legs and matters a lot at scale.
- **[v1-nice]** *Failed-scan rollback loses the audit trail.* On any pipeline exception,
  `create_scan` rolls back the original `Scan` (including `raw_llm_response`) and writes a
  bare `status=failed` row. The strategic bet wants every attempt as moat data — persist
  the partial `raw_llm_response` and the error reason on the failed row.
- **[v1-nice]** *Pydantic v2 usage is mostly correct* (`model_config`, `from_attributes`,
  `model_validate`). Good. Minor: `ConsentResponse` returned with `model_validate(consent)`
  relies on ORM attribute names matching — verify `granted_at`/`revoked_at` serialize as
  expected (they're `func.now()` server-side; ensure a `db.refresh` precedes serialization,
  which `upsert_consent` does).
- **[v1-nice]** *Quota race / not transactional.* `enforce_scan_cap` counts then the
  pipeline later inserts — two concurrent uploads can both pass a cap of 3 at count=2.
  Acceptable for a soft cap, but note it; a `SELECT ... FOR UPDATE` or unique
  per-day-counter closes it if abuse appears.
- **[v1-nice]** *`SECRET_KEY` defaults to `"change-me-in-production"`.* Add a startup
  assertion that rejects the default when `ENVIRONMENT != development`.
- **[v1-nice]** *CORS `allow_methods/headers=["*"]` with `allow_credentials=True`* is fine
  for dev; tighten to explicit methods/headers for prod.
- **[v2]** No rate limiting on `/auth/*` (brute-force) or `/api/billing/webhook`. Add
  slowapi or gateway-level limits.
- **[v2]** `/health` does not check DB connectivity; make it a real readiness probe.

## 2. Hybrid pipeline (vision strict-JSON → USDA mapping)

- **[v1-blocker]** *First-hit matching + silent zero-macro fallback* — see TOP-5 #5.
- **[v1-nice]** *Caching is per-`NutritionService`-instance only* (`self._cache`), and a
  new `NutritionService()` is constructed **per scan** in `create_scan`. So the cache only
  dedupes repeated foods *within one scan* and is thrown away after. Add a process-level
  or Redis cache keyed by normalized food name → `fdc_id`/macros to cut USDA calls and
  latency across users (the same 200 foods recur constantly). This also de-risks USDA rate
  limits (1,000 req/hr/key default).
- **[v1-nice]** *Portion semantics are ambiguous and double-counted risk.* USDA Foundation/
  SR macros are **per 100 g**, but the vision prompt asks for "number of standard
  servings." `effective = base(per 100g) × estimated_portion(servings) × multiplier`
  conflates 100 g with "a serving" — a 1.0 portion of rice ≠ 100 g. Either normalize USDA
  to a real serving size (`foodPortions`/`servingSize`) or make the prompt estimate grams
  and divide by 100. As written, calorie estimates are systematically off. **This is core
  to the accuracy bet — fix before launch.**
- **[v1-nice]** *No per-scan cost/latency telemetry.* The economics bet ($0.001–0.005/scan)
  is unverified at runtime. Log token usage / provider cost and pipeline latency per scan.
- **[v1-nice]** *No vision retry / repair loop on bad JSON.* `parse_response` raises and the
  whole scan fails. Cheap models occasionally emit malformed JSON; add one retry with a
  stricter "JSON only" reminder before failing.
- **[v1-nice]** *Anthropic call hard-codes `max_tokens=1024`* and none of the providers set
  `temperature=0` — lower temperature improves JSON determinism for recognition.
- **[v2]** *No image preprocessing* (downscale/recompress before base64). Large 10 MB
  uploads inflate vision token cost and latency; downscale to ~1024px server-side.
- **[v2]** *Ambiguous/compound foods* ("salad", "stir fry") map to one USDA row. Future:
  prompt the model to decompose into ingredients.

## 3. React / React Query / frontend

- **[v1-blocker]** *`ScanQuota` type mismatch.* Frontend `types/index.ts` declares
  `{ used, cap, remaining, tier }` and `ScanPage` renders `quota.cap` / `quota.remaining`,
  but the backend `QuotaResponse` returns `{ tier, used_today, daily_cap, remaining,
  unlimited }` where `remaining`/`daily_cap` are **nullable for paid users**. Result:
  `quota.cap` is `undefined` and `quota.remaining <= 0` is `null <= 0 === false` (or NaN
  display) for paid users. Align the type and handle the unlimited/null case.
- **[v1-blocker]** *`Scan.image_url: string` should be `string | null`* (backend returns
  null today). TS "no any" is honored but the type lies about runtime shape.
- **[v1-nice]** *Polling-while-processing is well done* (`useScan` `refetchInterval` returns
  2000 ms only while `status==='processing'`, else `false`). But the current
  `create_scan` endpoint is **synchronous end-to-end** — it returns a `complete` scan, so
  the `processing` poll path is effectively dead code. Either (a) make scanning async
  (return `202` + `processing`, run pipeline in background, let the poll resolve it — better
  UX and the right shape for the threadpool fix) or (b) drop the polling branch. (a) aligns
  with #2 and is recommended.
- **[v1-nice]** *Optimistic portion update is correct* (cancel → snapshot → patch → rollback
  on error → reconcile on settled). Good. One gap: `onSettled` invalidates the detail query
  but not `scanKeys.list()` / diary totals, so the dashboard/diary can show stale totals
  after a correction until refetch.
- **[v1-nice]** *Four near-identical axios clients* (api/auth/diary/scan) each re-implement
  the 401-refresh interceptor with a module-local `_retry`. Concurrent 401s trigger
  parallel refreshes (refresh stampede). Consolidate into one configured client with a
  shared single-flight refresh promise.
- **[v2]** *`localStorage` for JWTs* is XSS-exposed. Acceptable for MVP; note httpOnly
  refresh-cookie as the hardening path.

## 4. Privacy / GDPR (health data)

- **[v1-blocker]** *No erasure / export / consent-gating* — see TOP-5 #4.
- **[v1-blocker]** *Retention policy unenforced* — `IMAGE_RETENTION_DAYS=90` is config-only;
  no scheduled deletion exists (and no images are stored yet, see §5). Once images persist,
  ship a retention job (cron/worker) that deletes objects past the window.
- **[v1-nice]** *Consent is not checked before processing.* `model_training_opt_in` is
  captured but nothing reads it before persisting `raw_llm_response` (the "moat/training"
  data). For GDPR, training-data extraction must be gated on the opt-in; users who opt out
  should still get scans but their data must be excluded from any aggregation/benchmark
  pipeline. Add a consent check at the point training data is harvested.
- **[v1-nice]** *Anonymization for the moat is undesigned.* The brief mandates
  "anonymized/aggregated data only" for model/benchmark work. There is no anonymization
  layer, no separation of PII from scan vectors, no aggregation boundary. Even if v2,
  document the data model now so the moat is built privacy-by-design rather than retrofitted.
- **[v1-nice]** *`data_processing_opt_in` is required to register* (good), but revoking it
  later has no enforced effect (account should be suspended/deleted since processing is
  core). Define the revocation semantics.
- **[v2]** *Audit log of consent changes* — currently `upsert` overwrites `granted_at`/
  `revoked_at` in place, losing history. GDPR favors an append-only consent-event log.

## 5. Missing edge cases / MVP gaps vs PRP

- **[v1-blocker]** *Object storage stubbed* — see TOP-5 #3. PRP Phase-1 lists
  "object storage config" as DEVOPS-AGENT scope; it is unimplemented.
- **[v1-nice]** *Google OAuth* is in env/PRP/types (`oauth_provider`) but no OAuth routes
  exist. Either implement or explicitly mark "optional, deferred" (PRP says optional — fine,
  just close the loop on the unused `oauth_provider` field).
- **[v1-nice]** *No `Subscription` row created at registration.* `quota_service._is_paid`
  and `billing_service._get_or_create_subscription` tolerate absence, but `/auth/me` tier
  defaults to "free" via a null check — verify register creates the consent row (it does)
  and decide whether to also seed a free Subscription for consistency.
- **[v1-nice]** *Empty-foods scan* (model returns `{"foods": []}`) produces a `complete`
  scan with zero items and zero macros, counted against quota — arguably should warn
  "no food detected" and not consume a scan. Decide the product behavior.
- **[v1-nice]** *`PortionUpdateRequest` validates the multiplier via `Literal`, but
  `update_portion` does not re-check item ownership beyond scan ownership* (it does scope by
  scan → ok) — fine, just confirmed.
- **[v2]** *No pagination on diary range* / no cap on range width (`/api/diary/range` could
  be asked for years). Add a max-span guard.
- **[v2]** *Stripe webhook* handles checkout/updated/deleted but not `invoice.payment_failed`
  (dunning) — paid users with failed payments stay `paid`. Fine for MVP.

## 6. Dependency / security advisory sanity

- **[v1-nice]** *`python-jose[cryptography]`* is effectively unmaintained and has had CVEs
  (algorithm-confusion / DoS). For a health app, prefer **PyJWT** for new code. Low effort
  to swap; do it before launch.
- **[v1-nice]** *`passlib` 1.7.4 + bcrypt*: passlib is dormant and breaks against
  `bcrypt>=4.1` (the `__about__` issue). Pin `bcrypt<4.1` or migrate to calling `bcrypt`
  directly / `argon2-cffi`. This commonly fails silently at runtime — verify it works in the
  Docker image.
- **[v1-nice]** *`psycopg2-binary`* is discouraged for production (use `psycopg[binary]` v3
  or build `psycopg2` from source). Minor.
- **[v1-nice]** *Unpinned `>=` ranges everywhere.* For reproducible/secure builds, pin exact
  versions (or use a lockfile) so `docker build` can't silently pull a yanked/regressed
  release.
- **[v1-nice]** *`boto3` is a declared-but-unused dependency* — remove or implement (ties to
  #3).
- **[v2]** Add `pip-audit` / `npm audit` to the CI gate (Validation Gate 3) so advisories
  are caught continuously.

---

## Strategic-bet scorecard

| Bet | Status | Biggest gap |
|---|---|---|
| Coaching / data-moat | At risk | Failed scans discard `raw_llm_response`; no anonymization/aggregation layer; consent not gating training data |
| Hybrid accuracy | At risk | per-100 g vs "serving" portion conflation (§2); first-hit USDA match + silent zero fallback |
| Cheap-model economics | Unverified | No per-scan cost/latency telemetry; no cross-user nutrition cache; no image downscaling |
| Health-data compliance | Not met | No erasure/export, retention unenforced, consent not enforced downstream |

The hybrid architecture, strict-JSON contract, injectable services, optimistic
portion UX, and Stripe webhook signature verification are all implemented well and on-spec.
The blockers are integration seams (API prefix, sync-DB-in-async, storage) and the
compliance/accuracy depth the product's own strategy demands.
