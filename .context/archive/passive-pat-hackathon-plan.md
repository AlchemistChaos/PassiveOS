# Passive Pat — Hackathon Demo Plan (V0)

**Date:** 2026-06-25
**Posture:** Hackathon. Optimize for a **visually exciting, genuinely-real ~5-minute staged run**. It must actually work, but we deliberately trade production durability for demo punch. **ONE offer track.**
**Authoritative engineering reference (unchanged):** `passive-pat-v1-plan.md` (synthesis) + `architecture-hermes-modal-addendum.md`. This doc is the hackathon **scope cut** layered on top of them.

---

## ⚠ PIVOT: marketplace = FIVERR (not Upwork) — locked decisions
- **Marketplace: Fiverr.** Read every "Upwork" in this plan + the synthesis/addendum as its Fiverr equivalent. **Architecture is UNCHANGED** (Hermes plugin + Codex + Modal + local CDP Chrome).
- **Account:** the user's **primary Fiverr account** — ToS/ban risk explicitly accepted.
- **Real commit = BOTH:** (1) create/update a **Fiverr Gig** (seller listing, public URL, lower risk) **AND** (2) send **one custom offer** to a matched Brief / inbound buyer (gated, spam-guarded).
- **Scan/score:** Fiverr gig/category search + Briefs. Public market research is login-free → **Modal-eligible**; the authenticated seller dashboard + inbox stay **local**.
- **Chat round-trip:** Fiverr **inbox/messages** (download buyer file → Modal roast → upload deliverable). Self-thread backing **defaulted to a local Fiverr-inbox fixture** for the demo (swap to a real 2nd-account/Discord thread if wanted).
- **Modal fulfilment is UNAFFECTED** by the pivot — it crawls the *buyer's landing page*, not Fiverr.
- **Tool renames:** `pat_submit_listing → pat_create_gig`; `pat_submit_proposal → pat_send_custom_offer`; scan terms = Fiverr set (spec L1123–1141).
- **ToS:** Fiverr likewise prohibits automation; same ban-risk caveat + on-stage guards (no off-platform contact, no spam, caps, no guaranteed results).

---

## North Star — the demo arc
One click → **Pat** (Codex brain, inside Hermes) scans **real Fiverr** for landing-page-audit demand → scores it → **creates/updates a real Fiverr Gig** (public URL) and **sends one custom offer** to a matched brief/buyer → a buyer drops a file in the Fiverr inbox → Pat **downloads it** → a **Modal sandbox** spins up, crawls the buyer's landing page + parses the file → returns sanitized signals → Codex writes the **Landing Page Roast** → Pat **uploads it back** in-thread → board report.
**Human approved nothing mid-run.** A live feed shows Pat reasoning + acting the whole time.

The wow comes from three *real* things on screen: a **headed Chrome doing real Fiverr actions**, a **Modal sandbox spinning up to do the work**, and a **live activity feed** of Codex's decisions.

**What Pat actually sells (positioning):** *I design AI agent workflows that do real work end to end, not just chat. I build autonomous systems that scan opportunities, draft offers, and deliver finished output: landing page and CRO audits, app QA smoke tests, data cleanup, and SEO reports. You get screenshot-backed deliverables, clear scope, and fast turnaround, usually within 24 hours.* The hackathon proves **one** of these tracks (Landing Page Roast); the other three are the same loop with a different fulfilment step.

---

## Skills the `passive-pat` plugin utilises
The plugin is built on Hermes, so it should **lean on existing hermes-agent skills instead of re-implementing them**. Copy the ones we use into the plugin (don't edit them in Nous's repo). Mapping to the demo arc:

**On the critical path (hackathon)**
- **`fiverr-docs`** — ground truth for every Fiverr `pat_*` tool: Gig/package structure, Briefs, custom offers, inbox/orders, seller-level + account rules, and the AI-content / marketplace policies that the Risk Governor must respect. Drives `pat_create_gig` and `pat_send_custom_offer` correctness and keeps us inside ToS guards.
- **`modal-docs`** — patterns for the Modal fulfilment sandbox: serverless Playwright crawl, file parse, secrets, ephemeral sandboxes returning sanitized `roast_input.json`. Backs Phase 0.B + `pat_fulfil_in_modal`.
- **`productivity/ocr-and-documents`** — extract text from the buyer's uploaded file (PDF/scan) inside the Modal sandbox before Codex writes the roast. Part of the chat round-trip fulfilment.
- **`creative/humanizer`** — de-slop everything customer-facing: Gig copy, the custom offer, and the Landing Page Roast deliverable, so it reads like a real seller, not an AI. Lowers ToS/AI-content flag risk.
- **`productivity/nano-pdf`** — export the finished roast as a polished PDF deliverable to upload back in-thread.
- **`software-development/hermes-agent-skill-authoring`** — reference while authoring the `pat-operator` skill (frontmatter, validator, structure).

**Dev-support (building the plugin, not in the demo)**
- **`software-development/plan`**, **`systematic-debugging`**, **`test-driven-development`**, **`simplify-code`** — for the Phase 0 spikes and wiring.

**Optional / fallback**
- **`computer-use`** — last-resort background UI driving if a CDP selector breaks on a Fiverr action; not the primary path (local CDP Chrome is).

**Out of hackathon scope (post-MVP content loop)**
- **`social-media/xurl`**, **`media/youtube-content`** — only once the organic content loop is back in scope; cut for V0.

---

## Locked architecture (see addendum)
- **Hermes plugin** `passive-pat` — Hermes owns the agentic loop; Pat = `pat_*` tools + `pre_tool_call` law guard + a `pat-operator` skill. Reasoning loop can also use Hermes's native tools/skills.
- **Brain = Codex** via the `openai-codex` provider (OAuth). **⚠ must verify first — Phase 0.0.**
- **Modal sandbox** = untrusted public crawl + file parse ONLY (returns sanitized `roast_input.json` + screenshots). **Local real Chrome** (residential IP, CDP) = ALL authenticated Upwork (scan/submit/chat/files).
- Risk Governor = `pre_tool_call` veto. Event log = `post_tool_call` mirror → append-only JSONL. Idempotency lives inside each commit tool.

---

## Scope cut

### Build for real (the demo's credibility)
- ONE track: **Landing Page Roast.**
- Real Upwork **scan + score** (Read Mode) → ≥ ~10–12 scored opportunity cards w/ screenshots.
- ONE real external commit: **Project Catalog listing** (recommended; public URL to show). *(Job proposal optional/stretch — burns Connects, higher ban risk.)*
- Self-thread **chat round-trip**: download client file → **Modal** roast → upload deliverable.
- Codex visibly deciding; live activity feed.

### Defer / soften (production rigor a demo doesn't need)
- Hash-chained log → **plain append-only JSONL**.
- Full `pat resume`/reconcile suite → keep only a **cheap idempotency marker** (so a stage re-run doesn't double-post); skip full reconciliation.
- Separate `pat verify` anti-cheat pass → **skip** (the live run is the proof).
- 7-table SQLite + projections → **JSONL log + minimal state** (tiny SQLite or JSON).
- Tracks 2–4, digital products, content loop, mock connectors, full dashboard → **out**.
- Exhaustive law engine → keep ONLY the on-stage-disaster guards: **off-platform/contact-leak block, "guaranteed results" block, spend/Connects cap, forbidden-category block.**

---

## Phases

### Phase 0 — Retire the unknowns (before any wiring)
- **0.0 — Verify Codex-via-Hermes provider works.** `hermes auth` holds a Codex login; `openai-codex` provider does a `codex_responses` round-trip. **Gates the whole architecture.** *Fallback if broken:* Codex via `codex exec` (re-adds plumbing) OR brain = Claude via Hermes's existing Anthropic OAuth. Decide on the spot.
- **0.A — Spike A (plugin + guard + brain):** minimal `passive-pat` plugin — 1 tool (`pat_decide_demo`, verified `next_action` schema) + 1 `pre_tool_call` guard that vetoes a forbidden action. PASS = `hermes plugins list` shows it; Codex calls the tool with valid args; guard demonstrably blocks the forbidden variant; allowed variant logs an event.
- **0.B — Spike B (Modal boundary):** Modal sandbox crawls a public URL (headless Playwright) + parses a sample file → returns ≥1 non-empty screenshot + `roast_input.json` to local in <60s, sandbox terminated, provenance (sandbox id + sha256s) logged.
- **0.C — Self-thread fixture + CDP file round-trip:** local fixture page; read→reply→download→upload via CDP works end-to-end.

### Phase 1 — Wire the happy path (Landing Page Roast)
- Local Chrome login-once + CDP attach; `pat_scan_opportunities` + `pat_score_opportunities` (Read) → cards.
- `pat_submit_listing` (Execute) → one real Project Catalog listing (idempotency marker; before/after screenshots; capture public URL).
- Self-thread: `pat_poll_thread` → `pat_download_file` → `pat_fulfil_in_modal` → Codex roast → `pat_upload_deliverable`.
- Minimal event log + the 4 guard laws.
- **Check:** one armed `execute` run does scan→score→listing→chat round-trip end-to-end on real Upwork + real Modal, all events logged.

### Phase 2 — Demo polish (the "visually exciting" layer)
- Live activity feed (**decision:** thin TUI vs one-page web feed vs Hermes-native stream).
- Make headed Chrome + Modal spin-up legible on screen.
- Seeded fallbacks: pre-login Chrome; scan blocked/login wall → seeded job set + seeded client URL; Modal pre-warmed.
- Rehearse the 5-min arc; numbers reconcile from the log.

---

## Blocking decisions (need the human)
1. **Upwork account + ToS consent** — dedicated/burnable account (recommended) vs primary; explicit consent that browser automation violates Upwork ToS and risks a ban no mitigation fully removes.
2. **Real-commit type** — Project Catalog listing (recommended, lower risk, public URL) vs job proposal.
3. **Self-thread backing** — second Upwork account / real email-Discord endpoint / local fixture only.
4. **Modal account + cost ceiling** — which workspace; who owns the `passive-pat-fulfil` app.
5. **Visual layer** — thin TUI vs one-page web feed vs native Hermes output.

## #1 risk, retired first
The **Codex-via-Hermes provider** (Phase 0.0). Everything assumes it; verifying it is the first build action. (Checking now.)
