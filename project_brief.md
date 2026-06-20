# VitaLens — Project Build Brief

A web-first SaaS that turns a photo of a meal into a nutrient & macro breakdown, then layers coaching on top to build a defensible data moat.

---

## 1. The One-Liner

**VitaLens** lets health-conscious people photograph their food and instantly see macros and nutrients — and over time, it learns their habits to coach them, not just count for them.

---

## 2. Positioning

| Dimension | Decision |
|---|---|
| **Primary user** | General health-conscious / weight-loss audience |
| **First platform** | Web app |
| **Business model** | Freemium |
| **Recognition engine** | Existing vision LLM (no custom model in v1) |
| **Core wedge** | Coaching + insights as a compounding data flywheel — *not* raw accuracy |
| **Onboarding** | None. Users scan immediately; the product learns passively |

**The strategic bet:** competitors (MyFitnessPal, Cal AI) win on scanning speed/accuracy. You win on what happens *after* the scan — longitudinal understanding of the user. Every scan feeds a profile that makes coaching smarter and becomes the thing rivals can't copy.

**The honest tradeoff to design around:** coaching is weak on day 1 and compounds with use. So the *first-session* experience must make scanning itself feel fast and rewarding before coaching has any data to work with.

---

## 3. The Core Loop (UX)

1. User uploads / snaps a photo.
2. Vision LLM returns a **structured breakdown**: each food item + estimated portion + macros (as JSON).
3. App renders an **editable item list**.
4. User corrects with a one-tap **portion stepper** (½× · 1× · 1.5× · 2×); macros recalc live.
5. Result is logged to their day; trends and coaching update in the background.

> **Why this correction model:** portion misjudgment is the #1 vision-LLM failure mode. A portion stepper fixes ~80% of errors with one tap, and every correction is clean moat/training data. Skip manual macro-by-macro editing in v1 — it's power-user noise.

---

## 4. Recommended Architecture (important)

**Don't trust the LLM's macro math.** Vision LLMs are good at *identifying* food and *estimating* portions, but unreliable at producing exact macro numbers. Use a hybrid:

```
Photo
  → Vision LLM (identify foods + estimate portions, return JSON)
  → Map each food to a nutrition database for the REAL macro numbers
  → Multiply by estimated portion
  → Render editable result
```

- **Vision/identification:** a fast, cheap model (e.g. Gemini Flash, GPT-4o-mini, or Claude Haiku tier). The job is recognition, not heavy reasoning — so you don't need a flagship model per scan.
- **Macro grounding:** a real nutrition DB — **USDA FoodData Central** (free) to start, or Nutritionix / Edamam (paid, cleaner data, branded items).
- **Output contract:** force the LLM to return strict JSON so the UI can render and edit items reliably.

This is more accurate, **cheaper per scan**, and more defensible than trusting LLM macro guesses.

---

## 5. Recommendations on the 3 Open Decisions

**Scan economics →** Use the cheap vision model for *all* scans (free and paid) and ground macros in the DB. That drops per-scan cost to roughly **$0.001–$0.005**, which makes a generous free tier affordable *and* keeps the data flywheel spinning. Reserve a premium model only if accuracy testing demands it.

**Privacy & consent →** Treat this as **sensitive health data** from day 1. Explicit opt-in consent, clear language on how data improves the product, and use only **anonymized/aggregated** data for any model or benchmark work. Doing this properly is also a *trust* selling point for a health audience — and avoids a fatal legal problem later (GDPR / health-data rules).

**Paywall →** **Flip it to gate coaching, with a soft scan cap as backup.** Concretely:
- **Free:** ~3 scans/day (covers normal meals), basic per-meal results, limited history.
- **Paid:** unlimited scans, the full coaching layer (trends, AI coach, nudges, meal swaps), full history, export.

This aligns the paywall with your actual wedge (coaching), keeps scans generous enough to feed the moat, and still gives a second upgrade trigger for heavy scanners.

---

## 6. MVP Scope (build this first)

**In scope for v1:**
- Photo upload + scan → structured macro breakdown
- Editable item list with portion stepper
- Daily log / diary view
- Basic account + auth
- Free-tier scan cap + simple paid upgrade
- Consent flow + privacy basics

**Defer to v2+:**
- Conversational AI coach
- Proactive nudges & meal-swap suggestions
- Weekly insight reports
- Mobile apps (PWA can bridge the gap early)
- Barcode scanning / restaurant menus
- Wearable / Apple Health integrations

---

## 7. Suggested Tech Stack

| Layer | Suggestion |
|---|---|
| Frontend | Next.js / React (web-first, PWA-ready for mobile feel) |
| Backend | Node or Python API |
| Vision | Fast vision LLM with JSON/structured output |
| Nutrition data | USDA FoodData Central → upgrade to Nutritionix/Edamam |
| DB | Postgres (relational user/log data + JSONB for scan results) |
| Auth + payments | Off-the-shelf auth; Stripe for subscriptions |
| Storage | Object storage for images (with retention policy) |

---

## 8. Cost Model (rough, sanity-check)

- Per scan (cheap model + DB lookup): **~$0.001–$0.005**
- Free user at 3 scans/day: **~$0.30–$0.45/month** in AI cost
- A single paid subscriber at typical pricing covers many dozens of free users — economics work *if* free→paid conversion is healthy and you don't run a flagship model on free scans.

---

## 9. Key Risks to Watch

1. **Accuracy perception** — even with DB grounding, portion estimation is hard. Set expectations ("estimate") and make correction effortless.
2. **Cold-start coaching** — the moat is empty on day 1. Make scanning itself delightful first.
3. **Free-tier cost creep** — never point free scans at an expensive model.
4. **Health-data compliance** — get consent/privacy right *before* launch, not after.
5. **Differentiation drift** — if you start competing on scan speed/accuracy, you've abandoned your wedge. Stay focused on coaching.

---

## 10. Still Open (decide before/while building)

- Exact free-tier limit and paid price point
- Which nutrition DB to commit to long-term
- Whether v1 ships any lightweight insight (e.g. daily macro summary) to preview the coaching value
- Data retention policy for uploaded photos

---

