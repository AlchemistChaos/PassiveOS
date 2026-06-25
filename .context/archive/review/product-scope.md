# Passive Pat — PRODUCT & SCOPE Review (RE-SCOPED build)

**Lane:** Product & Scope
**Reviewer stance:** adversarial, grounded in files, line-cited.
**Date:** 2026-06-25
**Source spec:** `/Users/chaosalchemist/Github/PassiveOS/passive_pat_autonomous_gig_goblin.md` (1532 lines)

---

## Headline verdict

Roughly **two-thirds of the spec is now dead weight**: the entire Next.js cockpit, the four mock connectors, the deterministic metrics simulator, the digital-products line, the organic-content loop, the 4-track offer catalog, and the 4-mode persona taxonomy all exist to dress up a *local business simulator* — and the re-scope kills the simulator. The leanest V1 is a **single CLI orchestrator loop that uses Codex as its brain and a persistent headed Playwright profile as its hands**, doing exactly three real things on a real Upwork account: scan+score, submit one real proposal/listing, and run one chat round-trip with a real file download + deliverable upload. Ironically, the one capability the done-check leans on hardest — the **chat round-trip with file transfer — is almost entirely absent from the 1532-line spec.** The spec over-invests in theatre and under-invests in the part that proves the thesis.

---

## Grounding facts (verified this session)

1. **Greenfield.** `/Users/chaosalchemist/Github/PassiveOS` contains only the spec, `.context/`, and `.claude/settings.local.json`. **No code exists.** Every cut below is a decision *not to build*, not a teardown — cheap to act on, and there is zero sunk cost defending the dashboard.
2. **Codex CLI is real and fit-for-purpose as the brain.** `codex-cli 0.142.2` at `/opt/homebrew/bin/codex`. `codex exec` supports `--output-schema <FILE>` (JSON-Schema-constrained final answer), `--json` (JSONL event stream to parse/log), `-o <FILE>` (last message), and `-s read-only|workspace-write|danger-full-access`. So "Codex = programmatic tool-calling reasoning engine" is feasible *today*, and Read/Execute mode maps onto codex's sandbox flag as a secondary belt-and-suspenders.
3. **The prior research is on record against the new primary wedge.** `marketplaces.md` finding #1: "Do not make 'autonomous agent applies to Upwork/Fiverr jobs' the primary wedge … Upwork explicitly blocks bots and browser automation … can trigger restrictions or suspensions." `risks-positioning.md` finding #1-2 and #10: "the biggest platform risk … is inauthentic account operation," recommend "no autonomous job application submission." The LOCKED GOAL overrides the spec and these recommendations — but that override is the single largest risk in the build and is treated as CRITICAL below.

---

## The core reframe (what the re-scope actually changes)

The spec's stated MVP Principle (lines 619-634) is: *"Build a local-first autonomous business **simulator** with real fulfilment artifacts. Do not make the MVP depend on live … Upwork."* It then says *"Pat records a **simulated** paid order"* (630) and devotes the Backend/Connectors/Screens sections to mock commerce, mock channels, a storefront, and a metrics simulator.

The re-scope **inverts this**: real actions on a real Upwork account come **first**; there is no website to build, no simulated order, no mock connector. Two architectural pillars survive and become central — the **persistent headed Playwright profile** (868-886) and **Execute/Read Mode** (887-918). Everything built to make a *fake* business *look* alive in a *browser dashboard* is now scaffolding for a product we are not shipping.

---

## KEEP (reusable as-is)

These spec elements survive the re-scope with little or no change:

- **Autonomy thesis / "Pat is the operator, not an assistant"** (lines 9-13, 31-32, 88-94). This *is* the done-check (full auto, no per-action approval). Keep as positioning.
- **Autonomy Laws — the "Pat May Not" list** (116-127) and the Execute-Mode hard laws (909-918): no fake identity/testimonials/guaranteed results, no regulated advice, no overspend, no ToS violation. These become the **run-config constitution + law engine** verbatim.
- **Read Mode / Execute Mode split** (887-918). The exact boundary the locked goal wants: Read = scan/draft/screenshot/zero commit; Execute = real submit. Keep; map Read→`-s read-only`, Execute→`workspace-write`.
- **Upwork Job Proposal Flow** 10 steps + proposal-package fields + default rules (927-961): `max proposals/run 5`, connects budget, `min $15`, `fit ≥ 75`, `risk ≤ 35`. These *are* the run-config bounds the locked goal references. Keep.
- **Upwork Project Catalog Flow** (1042-1056) — satisfies the "create/update service listings" half of the done-check, and is a lower-ToS-risk surface than job proposals.
- **Persistent headed Playwright profile, login-once, reuse session** (868-874). The single most important surviving technical primitive.
- **Opportunity extraction fields + scoring weights** (1162-1202). Directly become Codex's output schema and satisfy ">= N scored opportunities."
- **Append-only event log + the application event vocabulary** (1106-1118: `opened_job`, `classified_job`, `drafted_proposal`, `submitted_proposal`, `created_project_catalog_draft`, `blocked_external_action`, …). The done-check requires an append-only event log; this is its schema.
- **Landing Page Roast deliverable definition** (186-198 / 1206-1222) — the one fulfilment track for V1.
- **Browser failure/pause states** (1420): `needs login`, `captcha`, `selector failed`, `platform blocked action`, `budget blocked`. Keep as first-class logged states.

---

## CUT (dead weight under the re-scope)

Listed largest-first. Each is scaffolding for the simulator/web product the re-scope abandons.

1. **The entire Next.js frontend / operating cockpit** (Frontend 635-643; MVP Screens 743-802; Dashboard 423-498; Application Queue UI 1092-1104). "Runs in a CLI session" deletes all of it. The *concepts* (live feed, decision audit trail, board report) survive as log/TUI output and a generated markdown file — but **zero web screens**. This is the biggest single cut.
2. **The four mock connectors** (706-741, minus Fulfilment): Commerce Connector, Channel Connector (`mock_x/linkedin/reddit/fiverr/upwork`), Storefront Connector, Metrics Connector. All exist to fake a business. Real Upwork replaces them; the only survivor is the **Fulfilment Connector** (real Playwright).
3. **The deterministic metrics simulator** (738-741; 664-676; 1408-1413). No simulated views/clicks/orders. Real proof is screenshots + external URLs + event log.
4. **Mock commerce / simulated paid order / local ledger / checkout** (586-594, 630, 709-714, 1363-1384, 1471 "mock checkout"). The done-check has **no order/payment** — it has a real proposal and a real chat round-trip. `pat_ledger`, "record simulated order," local checkout pages are all dead weight.
5. **Digital Products line** (144-153 Loop 2; 237-258; 1228 `$9 scorecard`; 1394 Gumroad/Whop mocks). `digital-products-content.md` already concluded products are a *second stage*, never the wedge. Under an Upwork-first re-scope they are pure dead weight.
6. **Organic Content Loop** (155-162 Loop 3; Content Agent 334-344; 1388-1397: 5 X posts / 2 LinkedIn / Reddit / 3 video scripts; broad content generation). Zero done-check relevance.
7. **The 4-track offer catalog beyond Track 1** (205-235; 852-866; 1229-1296): App QA Smoke Test, Data Cleanup/CSV, SEO Audit. Each is a *separate* Playwright/fulfilment pipeline; building all four 4× the surface for no extra proof. **One track (Landing Page Roast)** clears the done-check.
8. **Gumroad / Whop / Fiverr surfaces** (270-277; 1058-1090 Fiverr gig + brief/custom-offer flows; Fiverr search terms 1123-1141). Locked goal: "Fiverr is a later add." Gumroad/Whop never re-enter V1.
9. **The 4-mode persona taxonomy** (402-421): Sandbox / Starter / Degen / Board Pat. Collapses to exactly **two** modes already specced elsewhere: Read and Execute (887-918). Dead weight.
10. **Owned storefront / offer pages / delivery pages** (261-268; 725-730; 1381-1387). No website is being built.
11. **The 3-Hour Hackathon "Definition of done"** (1302-1318) — it bakes in "simulated paid order," "digital product mock," "8 content posts," "Gumroad/Whop/Fiverr/Upwork assets." This is the *wrong* done-check for the re-scope and must be replaced.
12. **The spec's own MVP Cut List is partially inverted** (1423-1461). It cuts "full production-grade Upwork integration" (now **required**) and protects "mock checkout / local storefront / generated content assets" (now **cut**). Do not follow it as written.

---

## CHANGE (with why)

| # | What | Change to | Why |
|---|------|-----------|-----|
| 1 | MVP Principle "local-first **simulator** … do not depend on live Upwork" (619-634) | "Real-first CLI operator: real Upwork actions are the product; the only thing 'local' is state, logs, and artifacts." | The simulator framing is the root of all the dead weight. It directly contradicts the locked goal. |
| 2 | 9-agent team as named roles/services (290-401) | Codex-prompted **roles** (system prompt + `--output-schema` per call) invoked by one orchestrator loop; **not** 9 daemons or an agent framework. Risk Governor = code, not an agent. | The brain is Codex CLI. The 9-agent fiction adds orchestration cost with no done-check value; architecture lane already said laws should be code (cto-architecture 132-138). |
| 3 | LLM Layer: "tool-calling agents, Zod schemas, Ollama path, optional paid key" (678-686) | LLM layer **is** `codex exec --output-schema <schema> --json`; keep schema validation (Zod or the schema file); **drop the Ollama path** — Codex is the brain. | Re-scope names Codex as the engine; a local-model fallback is now scope creep. |
| 4 | Worker loop / finite action enum (1329-1333) | Keep the loop; **swap the action set** to: `launch_browser → scan_upwork → extract_opportunities → score → choose → draft_proposal/listing → (Execute) submit → read_thread → draft_reply → post_reply → download_file → fulfil_roast → upload_deliverable → write_report`. Drop `create_checkout/create_product/publish_content/record_order`. | The action set must match the real done-check, not the simulator loop. |
| 5 | Agent Loop Pseudocode (804-842) | Keep observe→decide→law-check→act→measure→report shape; replace `launch_offer/create_product/optimize` branches with the real-action set in #4. | Shape is good; branches are simulator branches. |
| 6 | Database: 10 tables (500-616) | Keep `opportunities`, `risk_events`, `board_reports`, an `events` (append-only) table, and a `proposals` table; **cut** `products`, `content_posts`, `commerce_events`; **re-purpose** `orders` → Upwork proposal/contract state, `deliverables` → roast artifact metadata. JSONL append-log can stand in for SQLite in V1. | Trim to what the real loop persists; the event log is the spine. |
| 7 | Marketplace search targets (1120-1161) | Keep **Upwork** terms only, trimmed to the Landing-Page-Audit cluster (1143-1149); defer the rest. | One track in V1; Fiverr deferred. |
| 8 | Demo Script / Best Demo Moment (1474-1502) | Rebuild around the live real-Upwork submission + real chat round-trip (see below), not "Start Company → simulated loop." | The simulator demo undersells; the real-submission moment is the actual wow. |
| 9 | **The chat round-trip + file transfer** (only trace in spec: 99-114 "respond to customers," 904-906 "send first replies") | **Promote to a first-class V1 capability with a self-thread harness**: read messages, Codex-draft reply, Playwright post, **download client file**, fulfil, **upload deliverable**. Spec it properly — it is ~30% of the done-check and ~0.3% of the spec. | This is the largest *gap*, not just a change. Build it first; it is the riskiest unknown. |

---

## The leanest possible V1 (what actually proves the done-check)

> **Done-check (locked):** one end-to-end run → with logged proof (screenshots + external URLs + append-only event log) → (a) ≥ N scored opportunities, (b) ≥ 1 REAL proposal/listing submitted on Upwork, (c) one full chat round-trip incl. a REAL file download + REAL deliverable upload.

Eleven components, nothing more:

1. **Orchestrator loop** — one CLI process (Node/TS or Python). Owns run state, the append-only JSONL event log, the run config (constitution + caps), and the Read/Execute flag. Replaces the Next.js worker + 9-agent fiction.
2. **Codex brain adapter** — shells out to `codex exec --output-schema <schema.json> --json -o <last.json>`; one call per decision (score, classify, draft proposal, draft reply, generate roast). Validate every result against the schema; retry-once-then-template fallback so the loop never stalls.
3. **Persistent headed Playwright profile** — `./data/browser-profile`, login once to real Upwork, reuse. Emits `needs_login`/`captcha` pause states.
4. **Upwork scanner** — search the Landing-Page-Audit terms, extract ≥ N opportunity cards (title, desc, budget, connects, client signals, source URL), screenshot each. → satisfies proof artifacts.
5. **Scorer (Codex)** — fit/risk per spec weights (1194-1202); filter `fit ≥ 75`, `risk ≤ 35`. → satisfies **(a) ≥ N scored opportunities**.
6. **Proposal/listing submitter** — Codex drafts the proposal package (942-952); Playwright fills the form; **Execute Mode submits**; capture before/after screenshots + the resulting **proposal URL**. (Project Catalog listing is the lower-risk alternative path.) → satisfies **(b)**.
7. **Self-thread chat harness** — against a thread the user controls: read messages, Codex-draft reply, Playwright post, **download the attached file**, run fulfilment, **upload the deliverable** in-thread. → satisfies **(c)**.
8. **Fulfilment — Landing Page Roast only** — real Playwright desktop+mobile capture of the target URL, Codex generates the structured roast (markdown/HTML) saved as the artifact that gets uploaded.
9. **Risk law engine (code)** — forbidden categories, no fake identity/testimonials/guarantees, connects/$ + fit/risk caps; block + log before any external send.
10. **Append-only event log (JSONL) + minimal TUI/log stream** — every action timestamped with role, action, result, artifact path, external URL. This is the entire UI.
11. **Board report** — run-end markdown reconciling the events (scanned/scored counts, proposal URL, files moved, what was blocked).

Everything in the 1532-line spec not on this list is dead weight or v2.

---

## Single most impressive demo moment + minimal legibility surface

**The moment:** with **zero human clicks**, Pat scans *live* Upwork, scores real jobs on screen, drafts a proposal, and **submits it** — then the operator opens upwork.com in their own browser and sees that machine-written proposal sitting in their Proposals list at a real external URL. "A program just applied for real work on a real marketplace, and here is the live receipt." That external-URL proof is the hardest-to-fake, most visceral evidence that this is autonomy, not a sim. (Strongest *capability* proof is the full chat round-trip — download a real client file, produce a deliverable, upload it back — but it runs against a self-thread, so it lands as the **closer**, not the opener.)

**Minimal surface to make autonomy legible:** a **streaming TUI / log feed** — no web app. Render the append-only event log live, with: current phase, the action just completed, the Codex decision + one-line rationale, the law-check result, artifact paths, external URLs, and running counters (scanned / scored / proposals sent / files moved / connects spent). Two rules make it sell the thesis: every line reads as a **completed** action (cto-ui-product.md 47-54: "Pat created…", never "Should I…?"), and there is **never an approval prompt** — a prompt would break the whole "no per-action approval" claim. An `ink`/`blessed` 3-pane TUI (status / live feed / current artifact) is a nice-to-have, but raw structured stdout already clears the bar.

---

## Ruthless v2+ backlog (explicitly out of V1)

- Tracks 2-4: App QA Smoke Test, Data Cleanup/CSV, SEO Audit (each = a new fulfilment pipeline).
- Fiverr: gigs, briefs, custom offers ("later add").
- Digital products (Gumroad/Whop scorecards, swipe files) — service-derived, second stage only.
- Organic content loop (X/LinkedIn/Reddit/video) + content-driven distribution.
- Owned storefront + real checkout + commerce (Stripe/PayPal).
- Real metrics/analytics + pivot-on-real-data (vs. V1's "report what happened").
- The full 9-agent decomposition / any agent framework (LangGraph/CrewAI).
- Any web dashboard (only if a non-CLI product is ever desired).
- Multi-account, multiple concurrent runs, scheduling, reinvestment/budget-allocation autonomy.

---

## Risks

| Severity | Risk | Mitigation |
|---|---|---|
| **CRITICAL** | **Upwork ToS / bot ban.** Upwork explicitly prohibits bots, browser automation, scraping, macros/RPA (marketplaces.md #1; risks-positioning.md #1-2). A real Playwright-driven proposal risks **suspension of that account + loss of Connects ($) + reputational damage**. The locked goal overrides the spec's safe simulator, so this risk cannot be designed away — only contained. | Use a **dedicated/secondary verified** Upwork account the user is *willing to lose*, never their primary. Default **Read Mode**; Execute behind an explicit flag. **One** proposal in V1, not 5. Headed real browser + human-like pacing. Allow one human eyeball before the *first* real submit. Treat a flag/ban as an expected outcome of the experiment, not a bug. The done-check needs only ONE real action → keep blast radius minimal. |
| **HIGH** | **The chat round-trip is ~0.3% of the spec but ~30% of the done-check.** File download + fulfilment + upload in-thread is the least-specced, most novel requirement. | Front-load the **self-thread harness** as the first thing built and prototyped; treat it as the riskiest unknown, not a finishing touch. |
| **HIGH** | **Playwright vs. Upwork's auth-walled, anti-bot, A/B-tested DOM** — selector breakage, captcha, 2FA, rate limits. | Persistent headed profile (login once), text-first resilient selectors, first-class logged pause states (`needs_login`/`captcha`/`selector_failed`, spec 1420), seeded fallback URL for fulfilment when scan is blocked. |
| **MED** | **Codex-as-brain reliability/latency/cost/nondeterminism** — per-decision `codex exec` calls may return schema-violating or surprising output. | Validate every output against `--output-schema` + Zod; retry-once-then-deterministic-template (cto-architecture 123); keep decisions small/typed; persist raw JSONL for audit; confirm `codex login` + quota up front. |
| **MED** | **"Full auto + real external commitments = irreversible."** A bad autonomous proposal/reply can't be unsent; Connects are spent. | Hard run-config caps (max 1 proposal V1, connects/$ budget, fit/risk gates); law engine blocks forbidden output *before* send; log the exact outbound payload immediately before each external action even in Execute Mode. |
| **MED** | **Scope re-creep toward the dashboard/simulator.** The spec's 3-hour plan, demo script, and cut list all pull a literal builder back into the Next.js cockpit + simulated orders. | This report + a rewritten done-check; delete/quarantine the simulator sections (Frontend, Mock Connectors, MVP Screens, Hackathon DoD) from the working spec so they cannot be followed by accident. |
| **LOW-MED** | **"≥ N scored opportunities" — N is undefined** (hackathon plan says 40 at line 1307). 40 is theatre. | Set N modestly (10-20) for V1; large counts add scan/ban exposure with no extra proof. |

---

## Open questions (human-only)

1. **Which Upwork account** takes the real submission, and does the user *fully accept* suspension + Connects-loss risk on it? (Primary vs. dedicated/secondary.) This is the one decision the prior safety research says not to make lightly — only the human can authorize it.
2. Is that account **identity-verified and funded with Connects**? Job proposals cost Connects; no Connects → no real proposal is possible.
3. For the **self-thread harness**: two real Upwork accounts (buyer + seller) the user controls, or a non-Upwork fixture? (Upwork's non-circumvention + one-account-per-person rules may complicate a genuine self-thread.)
4. Does **"REAL proposal/listing"** accept a **Project Catalog listing** (lower ToS risk, owned surface) as satisfying the done-check, or must it be a job proposal specifically?
5. What value of **N** (scored opportunities) counts as passing?
6. Is **even one human glance** allowed before the first real submit, or is "no per-action approval" absolute from run #1? (Directly sets how dangerous the first live test is.)
7. **Codex auth/billing:** is `codex` logged in with quota for many `exec` calls per run?
8. **Which roast target URL** is fulfilled — one pulled from the scanned/won job, or a seeded fallback?

> *Note on Hermes:* the scanner/orchestrator overlaps heavily with hermes-agent's scraping/crawling competency. Per instructions, the plugin-vs-standalone question is owned by a separate agent and is deferred to synthesis; this lane assumes its finding arrives there.
