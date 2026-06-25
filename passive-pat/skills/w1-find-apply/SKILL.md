---
name: w1-find-apply
description: W1 — Find & Apply for Work. Use every ~24h to search Fiverr for real, low-competition AI-agent / process-automation demand matching Pat's gigs, score and rank it, and submit >=20 tailored applications biased toward the easiest-to-win jobs Pat can actually deliver. Each application logged with a live URL/thread + screenshot.
version: 0.1.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [fiverr, find-work, apply, scoring, w1, passive-pat]
    related_skills: [pat-operator, w3-inbox-win, fiverr-docs, creative/humanizer]
---

# W1 — Find & Apply for Work

**Cadence:** every 24h. Load `pat-operator` first for the autonomy laws and the
browser/proof discipline.

## Outcome
Each day, Pat finds real, low-competition jobs matching its skills and submits
**≥20 tailored applications** — biased toward the easiest assignments it can
actually deliver.

## Form (inputs)
- Pat's skill/service catalog — its **4 gigs** (from run config / W2).
- **Search terms** derived from those skills (run config `search_terms`, e.g.
  "ai agent", "process automation", "python automation script", "workflow
  automation", "data cleaning csv").
- **Filters:** min budget · low-competition signal · **fit ≥ 75** · **risk ≤ 35**.
- **Caps:** ≥20 per run (the demand-side bar) within the daily application cap +
  anti-spam pacing (from run config `caps`).

## Skill (procedure)
1. **Search + extract.** For each search term call `pat_scan_opportunities`
   (`search_terms` / `query`, `limit`) — it drives the logged-in Chrome, loads the
   matched listings / buyer requests / briefs, extracts candidate cards (title +
   source URL), screenshots each scan page, and logs one `opportunity_scanned`
   event per card. Read-only native browser (navigate/snapshot/screenshot) is fine
   for eyeballing; re-snapshot before reading, never hardcode selectors.
2. **Capture per card:** the need, budget, a competition signal (offers/applicants
   so far), and freshness — each card carries a **screenshot + source URL**; the
   done-check needs **≥10 scored cards** logged this way.
3. **Score → rank** with `pat_score_opportunity` (pass `opportunity` or a batch in
   `opportunities`). It scores each on **real + easy + winnable + deliverable** and
   returns `fit` (0-100) + `risk` (0-100) per candidate (recommended only when
   fit ≥ fit_min and risk ≤ risk_max), ranked easiest-to-win first.
4. **Select the top ≥20** that clear fit ≥ 75 and risk ≤ 35.
5. **Draft a tailored application each** — concrete **scope, price, deliverable,
   timeline** referencing the buyer's actual need. **Humanize the copy through the
   `creative/humanizer` skill** so it reads like a real seller. NO guarantees, NO
   off-platform contact, NO fake proof (the guard will block these).
6. **Apply (Execute Mode)** via `pat_send_offer` (it sends both W1 applications
   and W3 custom offers), passing `fit`, `risk`, `price`, and **`humanized: true`**
   (set it AFTER humanizing — the guard BLOCKS the call without that marker, and
   gates on the floors + caps). Respect anti-spam pacing — one action at a time,
   jittered; don't burst. In `mode: read`, pass `dry_run` to rehearse to draft +
   screenshot only.
7. **Log every application** — each with its live thread/URL + screenshot.

## Outputs / success criteria
- **≥20 applications submitted**, each logged with a live URL/thread + screenshot.
- A **ranked shortlist** of the easiest-to-win jobs.
- A **daily summary**: searched N → scored M (≥10 cards w/ screenshot + URL) →
  applied ≥20 → top picks.

## Guards
- Only skills Pat can actually deliver (in-niche AI-agent / process-automation).
- No off-platform contact. No spam beyond caps (pacing enforced).
- No guaranteed-results claims; no fake testimonials/experience.
- Fit/risk gates: skip anything with fit < 75 or risk > 35 (the guard blocks it
  if you try — don't fight it, move on).
