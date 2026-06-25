---
name: w2-maintain-gigs
description: W2 — Set Up & Maintain Service Gigs. Use once (and periodically) to publish and keep current Pat's 4 automation Gigs (its public storefront) selling AI-agent / process-automation work, priced and scoped for self-serve ordering and deliverability. Idempotent upserts; each Gig captured with a public URL + screenshot.
version: 0.1.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [fiverr, gigs, storefront, idempotent-upsert, w2, passive-pat]
    related_skills: [pat-operator, w1-find-apply, fiverr-docs, creative/humanizer]
---

# W2 — Set Up & Maintain Service Gigs

**Cadence:** once + periodic. Load `pat-operator` first for the autonomy laws and
the browser/proof discipline.

## Outcome
Pat publishes and keeps current **4 automation Gigs** (its public storefront)
that clearly sell AI-agent / process-automation work, priced and scoped so buyers
can **self-serve order** and Pat can **actually deliver**.

## Form (inputs)
- Pat's service catalog — the **4 gigs** (run config `gigs`; provisional set:
  **custom AI agent build · end-to-end workflow automation · manual-process →
  runnable-automation · monitoring/alerting agent** — confirm before publishing).
- A per-gig **package ladder** (price floor, delivery days, scope) — Basic /
  Standard / Premium per gig.
- **Buyer-requirement questions** that let Pat fulfil without a human: process
  description, inputs, sample files, success criteria.
- Gallery assets · niche search tags · **guard-linted copy**.

## Skill (procedure)
1. **Read the existing Gigs first** to decide **create-vs-update** — this is
   **idempotent**; never duplicate a Gig. Match by slug/title.
2. **Generate guard-linted copy** per gig: title (Fiverr wants the "I will …"
   form — note it auto-corrects validation errors), scoped packages, description,
   FAQ, requirements. **Humanize the copy through the `creative/humanizer` skill.**
   NO guarantees, NO fake testimonials (brand-new account), NO off-platform
   contact in copy.
3. **Publish/update each Gig (Execute Mode)** on the logged-in account via
   `pat_create_gig` (pass `update: true` / `mode: "update"` for an existing gig
   so the guard treats it as an upsert, not a new gig against the cap, and
   **`humanized: true`** — the guard BLOCKS the gig copy without that marker).
   Drive the create/edit wizard step by step — **re-snapshot before each field**,
   prefer stable text/role over numeric refs (a stale ref once mis-selected a
   subcategory). Set ≤5 search tags.
4. **Capture the public Gig URL + screenshot** per gig.
5. **Periodically refresh** price/scope/tags from demand signals (W1 findings).
6. **Log every create/update** with the gig URL + screenshot.

## Outputs / success criteria
- **4 live, public Gig URLs** (re-openable), each with a screenshot.
- **Self-serve requirement questions** that let Pat fulfil without a human.
- A record of which gigs exist and their state (from `events.jsonl`).

## Guards
- Only services Pat can actually deliver.
- Prices **≥ floor** (the guard blocks below-floor package/offer prices).
- No guaranteed-results claims. No testimonials it doesn't have (brand-new
  account). No off-platform contact in copy.
- **Idempotent gig upserts** — read first, update existing, never double-create
  (the gig cap is a backstop; respect it).
