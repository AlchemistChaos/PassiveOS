# Architecture & Agent Loop — Adversarial Review (RE-SCOPED)

Lane: ARCHITECTURE & AGENT LOOP
Source spec: `/Users/chaosalchemist/Github/PassiveOS/passive_pat_autonomous_gig_goblin.md`
Reviewer stance: adversarial, grounded in the spec + prior research + the actual `codex` binary.

## Verdict

The spec describes the **wrong program**. It is a two-headed document: a "local-first autonomous business *simulator*" with fully mocked connectors and a Next.js cockpit (lines 619-741, 1320-1346), grafted onto a later "browser automation against real Fiverr/Upwork" plan (lines 844-1421). The LOCKED GOAL collapses this to one thing: **a CLI program whose brain is Codex CLI, that takes REAL actions on a REAL Upwork account and proves one end-to-end run with logged evidence.** Under that lens, roughly half the spec (the Next.js UI, the mock-connector layer, the commerce ledger, content/products, the 9-agent team, Fiverr) is now dead weight. The durable *core* the spec gestures at — append-only event log, finite action machine, persistent browser profile, Read/Execute modes, screenshot-backed fulfilment — is correct and must survive. The spec's fatal architectural omissions are **idempotency/crash-reconciliation for irreversible external actions** and **the chat round-trip with real file I/O** (the latter has zero schema/table support anywhere in the doc).

The good news from inspecting the binary: `codex exec` already has exactly the primitives this needs — `--output-schema <FILE>` (JSON-Schema-constrained final message), `--json` (JSONL event stream for cost/session capture), `-o/--output-last-message <FILE>`, `--ephemeral`, `--sandbox read-only`, `--skip-git-repo-check`, and `codex exec resume <SESSION_ID>`. The "structured tool-calling agents / JSON state transitions / Zod schemas for every output" the spec asks for (lines 679-684) is directly buildable on top of these flags.

---

## 1. Scope reconciliation — what the locked goal inverts

| Spec says | Locked goal says | Action |
|---|---|---|
| "Do not make the MVP depend on live ... Fiverr, Upwork" (lines 621-622); mock connectors `mock_upwork`/`mock_fiverr` (lines 716-724) | REAL actions on a REAL Upwork account FIRST | **INVERT.** Delete the mock marketplace layer. Real Playwright-driven Upwork is the product, not a "later phase." |
| Next.js dashboard + storefront + SSE + Recharts (lines 635-704, 743-802, 1320-1346) | Runs in a CLI session; drop dashboard/product polish | **CUT.** No web app. A CLI + structured stdout/log files + an artifacts dir. |
| LLM layer = `generateObject` wrapper, Ollama default, paid key "optional quality boost" (lines 678-687, brief `cto-architecture` L117-123) | BRAIN = Codex CLI driven programmatically | **CHANGE.** The brain is `codex exec`, not a swappable Ollama wrapper. Paid model spend is now a hard dependency, not optional. |
| Commerce: mock checkout, simulated paid orders, `pat_ledger` (lines 709-714, 1363, 1384) | Fulfilment via "imagine we won this job" path; done-check is a real proposal + real chat round-trip, not simulated revenue | **CUT** the mock commerce/order layer. No simulated dollars in the critical path. |
| Customer replies "about active orders" (lines 66, 345-354) — vague, no file I/O | Full chat round-trip incl. REAL file download + REAL deliverable upload, proven via a self-thread harness | **ADD.** This is a first-class subsystem the spec never modeled (no `threads`/`messages` tables, no download/upload actions). |
| Fiverr gigs/briefs/custom offers as co-equal surface (lines 1058-1090, 1313) | Upwork first; Fiverr is a later add | **DEFER** all Fiverr actions/states. |
| 9-agent team as named roles (lines 290-401) | Minimum role set | **COLLAPSE** to 2 reasoning roles + 3 code components (see §10). |

Two spec sections are now actively misleading and should be treated as deleted: **"MVP Principle"** (lines 619-633, simulator-first) and **"Cut From V0 → full production-grade Fiverr/Upwork integration"** (lines 1430-1431). The re-scope makes real Upwork the *first* thing, not the cut thing.

---

## 2. Target architecture — the CLI program

Single Node/TypeScript process (TS chosen because `--output-schema` consumes JSON Schema, which pairs natively with Zod via `zod-to-json-schema`; the spec already standardizes on Zod, line 684). No server, no UI.

```
pat run    --mode=execute|read --config run.config.json   # one autonomous run
pat resume <runId>                                         # crash recovery
pat report <runId>                                         # re-emit board report from log
```

```
+----------------------- pat (single process) --------------------------+
|                                                                       |
|  Worker loop (orchestrator)                                           |
|    observe -> decide(Codex) -> law/budget guard -> act -> measure ----+
|                                                            |  loop    |
|                                                            v          |
|  Codex Brain adapter            Tool executors (host code, side fx)   |
|   spawn `codex exec --json        - Browser driver (Playwright,       |
|     --output-schema S             |   persistent profile)             |
|     -o last.json -C wd            - Scanner / Submitter / Chat        |
|     --sandbox read-only`          - Downloader / Uploader             |
|   -> parse JSONL (sessionId,      - Fulfilment (capture/parse +       |
|      cost) -> read last.json      |   report gen)                     |
|   -> Zod.parse -> retry/fallback                                      |
|                                                                       |
|  Bookkeeper (host code)                                               |
|    events.jsonl (append-only WAL)  +  SQLite state projections        |
|    artifacts/  (screenshots, downloads, deliverables, uploads)        |
|    budget/connects ledger                                             |
+-----------------------------------------------------------------------+
            |                                   |
   ./data/browser-profile (durable login)   ./data/runs/<runId>/
```

**The single most important design rule:** Codex is a **decision/generation engine that returns schema-validated JSON; the host performs and logs every side effect.** Do NOT let Codex free-run a `workspace-write`/`danger-full-access` sandbox and click Upwork itself. That would be unauditable, non-idempotent, and would make the done-check's "logged proof" impossible to guarantee. Codex runs `--sandbox read-only` for decisions; all REAL external actions go through typed host executors that emit before/after events + screenshots. (Hermes-agent plugs in here as the scanner/crawler reference behind the Browser-driver seam; the plugin question is owned by another lane and is not re-investigated here.)

Stack (free/OSS, trimmed from spec lines 688-704): TypeScript, `playwright`, `zod` + `zod-to-json-schema`, `better-sqlite3` (single file, WAL), `execa` (spawn codex), `pino` (logs). Cut: Next.js, React, Tailwind, shadcn, lucide, Recharts, SSE, Drizzle (overkill for a 7-table single-writer store).

---

## 3. Finite action state machine

### 3.1 Critique of the spec's enum (line 1333)

The spec lists 21 actions but conflates run *phases* with *actions*, and ~9 are now dead:

- `create_checkout`, `record_order` — mock commerce. **CUT** (no simulated revenue in done-check).
- `create_product`, `publish_content` — digital products / organic posts. **CUT/DEFER** (not in done-check).
- `create_fiverr_gig`, `send_fiverr_custom_offer` — **DEFER** (Fiverr later).
- `create_offer` — collapses into `draft_listing`/`draft_proposal` (the offer *is* the listing/proposal).
- `execute_marketplace_action` — too generic; split into the specific submit actions.
- `pivot` (also lines 805-842 pseudocode) — **DOWNGRADE.** Pivot is not an executor; it is just the decision step choosing a different next action. The spec treats pivot as theatre. Keep it only as a logged *decision outcome* (`abandon_target`), not a state with side effects.

The spec also has NO actions for the chat round-trip (download/reply/upload) — the single biggest gap versus the done-check.

### 3.2 Re-scoped action set (~12, not 21)

Discriminated-union `Action`, each with a `precondition` and a typed executor:

```
launch_browser        // ensure persistent context; detect login -> may emit NEEDS_LOGIN
scan_opportunities    // search Upwork target terms, paginate, capture cards + screenshots
score_opportunities   // Codex: batch-score cards vs rubric (fit/risk)  [DECISION]
select_target         // Codex: pick best card (fit>=75, risk<=35) or pick listing track [DECISION]
draft_proposal        // Codex: generate ProposalPackage  [GENERATION]
draft_listing         // Codex: generate Project Catalog ListingDraft  [GENERATION]
submit_proposal       // Playwright: fill + submit  (gated: execute mode + budget + law)
submit_listing        // Playwright: create/update Project Catalog
poll_thread           // Playwright: read messages in the controlled thread
draft_reply           // Codex: compose ChatReply  [GENERATION]
send_reply            // Playwright: send message
download_file         // Playwright: download client attachment -> artifacts/
produce_deliverable   // host capture/parse + Codex report gen ("imagine we won")
upload_deliverable    // Playwright: attach + send file in thread
write_report          // host: board report from event log  (once, terminal)
stop                  // terminal
```

### 3.3 Run states (FSM) — guards, not approvals

```
INIT -> BROWSER_READY -> SCANNING -> SCORING -> DECIDING --(action)--> MEASURING -> (loop) -> REPORTING -> DONE
                                                  |                         
   side states (any point):  NEEDS_LOGIN (pause) | BLOCKED (law/budget) | ERROR (recoverable|fatal)
```

The loop, each cycle, asks Codex for the single next action from the catalog given current state; the host validates preconditions and **hard guards** (budget, connects cap, max-proposals-per-run, forbidden categories, fit/risk thresholds, no-fake-identity) BEFORE executing. A blocked action does not prompt the human (autonomy preserved) — it logs a `law_block`/`budget_block` event and the next Codex decision re-routes. This matches the spec's bounded-autonomy intent (lines 90-94) and `cto-architecture` L42-43, L133-138, but implements the guard as **code wrapping the executor**, not as the freeform "Risk Governor agent" (lines 379-389).

Critique of pseudocode (lines 804-842): keep the `observe -> decide -> law -> act -> measure -> report` skeleton, but (a) rebuild the bodies for real Upwork + chat; (b) `analyst.update_metrics()` + `ceo.write_board_report()` *every* cycle (lines 840-841) is wasteful — report once at terminal; (c) it has no resume/idempotency and no Codex; (d) the law check must wrap side-effects, not be a peer method call.

---

## 4. Durable append-only event log

The event log is the **spine** — the write-ahead log that makes resume, idempotency, the board report, and the done-check's "append-only event log" proof all possible. Build it as `./data/runs/<runId>/events.jsonl`, one validated JSON object per line, `fs.writeSync` + `fsync` after each append (durability over throughput; volume is tiny).

```jsonc
{
  "seq": 42,                         // monotonic per run
  "runId": "2026-06-25T18-30-00Z-ab12",
  "ts": "2026-06-25T18:42:11.004Z",
  "type": "action_succeeded",        // intent | action_started | action_succeeded | action_failed
                                     // | codex_call | law_block | budget_block | needs_login | note
  "action": "submit_proposal",
  "actionId": "sha256(runId|seq|action|argsHash)",  // idempotency key
  "payload": { "jobUrl": "...", "bid": 49, "connects": 12 },
  "result":  { "externalUrl": "https://www.upwork.com/...", "status": "submitted" },
  "artifactRefs": ["artifacts/submit_proposal_42_after.png"],
  "cost": { "codexTokensIn": 0, "codexTokensOut": 0, "connects": 12, "usd": 0 },
  "prevHash": "…", "hash": "…"       // optional tamper-evident chain
}
```

Critique of spec: it scatters the log across FIVE quasi-log tables — `activity_events` (line 659/1330), `agent_runs` (553), `commerce_events` (586), `risk_events` (596), `board_reports` (605). **Collapse to ONE event log + derived projections.** `agent_runs` → events of `type:"codex_call"` (carrying input/output/cost/risk). `risk_events` → `type:"law_block"`. `commerce_events` → CUT. `board_reports` → a *derived artifact*, not a stored table (regenerable from the log; spec lines 791, 1413 already say "reconcile from stored events").

---

## 5. Data model — truly needed now vs the spec's 9 tables

Spec defines 10 tables (lines 500-616). Under the re-scope:

| Spec table | Verdict | Why |
|---|---|---|
| `opportunities` | **KEEP** | Scored cards = done-check "≥ N scored opportunities". |
| `offers` | **CUT/merge** | Collapses into the application/listing draft; not a separate entity now. |
| `products` | **CUT** | Digital products not in done-check. |
| `content_posts` | **CUT** | Organic content not in done-check. |
| `agent_runs` | **CUT → events** | Becomes `codex_call` events. |
| `deliverables` | **KEEP** | The fulfilment artifact ("imagine we won"). |
| `orders` | **CUT** | No real/simulated orders in the critical path. |
| `commerce_events` | **CUT** | No commerce layer. |
| `risk_events` | **CUT → events** | Becomes `law_block` events. |
| `board_reports` | **CUT → artifact** | Derived from the event log. |

**Truly-needed core (7 tables + the log):**

1. `run_config` — mission, mode (read/execute), budget USD, connects cap, max_proposals_per_run, fit_min (75), risk_max (35), forbidden_categories, target terms, `codexSessionId`, `browserProfilePath`. (Spec never had this table; `cto-architecture` L110 flagged the gap.)
2. `opportunities` — platform, sourceUrl, rawText, parsed fields, fit, risk, sub-scores, recommended_action, screenshotRef. (Maps spec lines 1162-1192.)
3. `applications` — the record of each external attempt: platform, track, targetUrl, fit, risk, price, status (`drafted|ready|submitted|blocked|needs_login|failed`), externalUrl, screenshotRefs. (This is the spec's "Application Queue" lines 1092-1118 promoted to the data model; it is the home of done-check "≥ 1 REAL proposal/listing".)
4. `threads` — the controlled chat thread(s): platform, threadUrl, status. **(NEW — spec has nothing.)**
5. `messages` — per message: threadId, direction (in/out), text, attachmentRefs, ts. **(NEW.)**
6. `deliverables` — offer track, inputs (downloaded file refs), content, artifactRefs (report), uploaded? . (Spec lines 564-573, trimmed.)
7. `artifacts` — normalized file index (screenshots, downloads, deliverables, uploads) with local path + kind + sha256. (`cto-architecture` L116.)

Plus `events.jsonl` (the spine). Storage: one SQLite file (`better-sqlite3`, WAL) for the 7 projections **rebuilt from the event log on resume** + JSONL for the append-only spine. The spec's open question "JSON first then SQLite?" (line 1466) — for a single-writer CLI either works, but keep the **event log as the source of truth and SQLite as a rebuildable projection**; that is what makes resume safe.

---

## 6. How the worker loop calls Codex (verified against the binary)

Confirmed flags on this machine (`codex-cli 0.142.2`, `/opt/homebrew/bin/codex`):
`codex exec [--json] [--output-schema <FILE>] [-o/--output-last-message <FILE>] [-m <MODEL>] [-s/--sandbox read-only] [-C/--cd <DIR>] [--skip-git-repo-check] [--ephemeral] [PROMPT|-]` and `codex exec resume <SESSION_ID> [PROMPT|-]`.

A decision call, concretely:

```ts
// 1) compile Zod -> JSON Schema once
writeFileSync(NEXT_ACTION_SCHEMA, JSON.stringify(zodToJsonSchema(NextActionSchema)));

// 2) spawn codex non-interactively, read-only, schema-constrained
const proc = await execa("codex", [
  "exec",
  "--json",                                   // JSONL events -> capture sessionId + token cost
  "--output-schema", NEXT_ACTION_SCHEMA,      // constrain FINAL message shape
  "-o", lastMsgPath,                          // final message written here
  "-C", runWorkdir, "--skip-git-repo-check",  // PassiveOS is NOT a git repo
  "--sandbox", "read-only",                   // brain cannot touch the world
  "-m", cfg.model,
  "-",                                         // prompt via stdin
], { input: renderDecisionPrompt(state, lawText, ACTION_CATALOG) });

// 3) parse JSONL for sessionId/cost; read + Zod-validate the final message
const { sessionId, cost } = parseCodexEvents(proc.stdout);
const decision = NextActionSchema.parse(JSON.parse(readFileSync(lastMsgPath, "utf8")));
```

Two usage modes (pick per task):

- **Pure-function mode (default for decide/score/draft):** `--ephemeral`, one structured decision per call, full run context re-injected from state each time. Deterministic, testable, idempotent, replayable. Use for `score_opportunities`, `select_target`, `draft_proposal/listing`, `produce_deliverable` report.
- **Stateful-session mode (chat replies):** persist `codexSessionId` (captured from the `--json` stream) in `run_config`; continue with `codex exec resume <sessionId> -` so the brain keeps conversational memory across `draft_reply` turns and survives a crash.

Failure handling (the loop must never stall — spec line 123): on non-zero exit or Zod-parse failure, retry once with a "your previous output failed validation: <error>" prompt; if it fails again, fall back to a safe deterministic action (`write_report` then `stop`) and log a `codex_call` failure event.

This is the concrete realization of spec lines 679-680 ("structured tool-calling agents / JSON state transitions"); the spec did not know `--output-schema` existed and proposed an Ollama `generateObject` wrapper (lines 685-686, `cto-architecture` L117-123) — that is now superseded by the locked "brain = Codex" decision.

---

## 7. Zod schemas for every model output (spec line 684)

Every Codex call returns a Zod-validated object; each schema is compiled to JSON Schema and passed via `--output-schema`. Minimum set:

- `RunConfigSchema`
- `NextActionSchema` — discriminated union over the action enum + typed args + `rationale`.
- `OpportunityScoreSchema` — `fit` (0-100), `risk` (0-100), sub-scores per spec weights (lines 1194-1202: demand 25, automation-fit 25, price 15, speed 15, risk -10, competition -5, reuse 15), `recommendedAction`.
- `ProposalPackageSchema` — the 9 fields the spec already enumerates (lines 942-952: opener, 3-bullet understanding, fixed scope, timeline, price, what's-needed, proof link, close, screening answers).
- `ListingDraftSchema` — Project Catalog title/overview/tiers/requirements/FAQ/delivery (lines 1048-1056).
- `ChatReplySchema` — `text`, `needsFileFromClient`, `attachDeliverable`, `intent`.
- `LawCheckSchema` — `allowed`, `law`, `blockedReason`, `replacementAction` (used only as an *optional* Codex pre-screen; the binding gate is code, §3.3).
- `DeliverableSchema` — structured roast/QA/CSV/SEO report.
- `BoardReportSchema` — what tried/worked/failed/killed, connects spent, applications, chat outcome, next plan (lines 488-498, trimmed).

Caveats to flag: `--output-schema` constrains the **final message only**, not intermediate reasoning; and structured-output support degrades on deeply nested unions/refinements. Keep schemas flat, validate with Zod anyway (defense in depth), retry once, fallback.

---

## 8. Idempotency / resume after a crash mid-run

This is the spec's **biggest omission** and the hardest real problem, because the locked goal takes *irreversible external actions* (submit proposal, send message, upload file) where the marketplace — not our DB — is the source of truth.

Mechanism:

1. **Write-ahead intent.** Before any side-effecting action, append an `intent` event, then an `action_started` event carrying a deterministic `actionId`. After the executor returns, append `action_succeeded` (with `externalUrl` + after-screenshot) or `action_failed`.
2. **Resume = replay + reconcile.** `pat resume <runId>` rebuilds SQLite projections from `events.jsonl`, then scans for any `action_started` with no matching terminal event = an **in-doubt** action. It must NOT blindly retry. It reconciles against external truth:
   - `submit_proposal` in doubt → open Upwork "My Proposals" / "Submitted" and check for a matching entry (match on embedded idempotency marker or job URL + timestamp) before deciding to re-submit.
   - `send_reply` / `upload_deliverable` in doubt → re-read the thread tail; if the message/file is present, mark succeeded; else re-send.
3. **Idempotency keys for external actions.** Embed a unique, innocuous marker (e.g., a tracking token in the proposal/message body, or dedupe on `targetUrl`) so reconciliation can find "did this already land?"
4. **Browser durability.** The persistent profile at `./data/browser-profile` (spec line 871, 1348) means login survives a crash — KEEP. But an in-flight form submit may or may not have committed → always reconcile via platform read, never assume.
5. **Codex continuity.** Persisted `codexSessionId` + `codex exec resume` restores brain memory for the chat sub-loop.
6. **Single-writer invariant.** One `pat` process per run (lockfile on the run dir) so the append-only log has exactly one writer; SQLite WAL handles readers.

The spec's `jobs` table idea (`cto-architecture` L111, with attempts/errors) is reasonable but redundant here — the event log already encodes attempts; a separate jobs table is optional polish, cut for V0.

---

## 9. Critique of the 9-agent team (lines 290-401) → minimal roles

The 10 named agents (CEO, Opportunity Hunter, Strategist, Offer Builder, Content, Sales, Fulfilment, Commerce, Risk Governor, Analyst) are **personas, not processes.** Building them as independent agents/services would multiply Codex spawns, wreck idempotency, and make the run undebuggable — and `cto-architecture` L41 already says each "agent" should be "a role prompt plus a tool contract, not an independent service." Collapse:

| Spec agents | Collapses to | Implemented as |
|---|---|---|
| CEO + Strategist + Analyst (291-322, 391-401) | **Operator** | One Codex *decision* role: pick next action, score opportunities, select target, decide chat intent. |
| Offer Builder + Sales + Content (324-354, 334-343) | **Writer** | One Codex *generation* role: proposals, listings, chat replies, deliverable reports (one schema per artifact). Content/organic = out of done-check, deferred. |
| Opportunity Hunter (302-312) | **(no agent)** | Playwright scanner = deterministic code; scoring goes to Operator. |
| Fulfilment (356-366) | **(split)** | Capture/parse = code; report write-up = Writer. |
| Commerce (367-378) | **CUT** | No money layer in the locked deliverable. |
| Risk Governor (379-389) | **Law Engine** | Hard guards in host code (`cto-architecture` L133-138) + optional Codex pre-screen. Never a freeform agent. |

**Minimal role set: 2 Codex reasoning roles (Operator, Writer) + 3 host-code components (Browser/Tools executor, Law Engine, Bookkeeper).** From 10 "agents" to 2 prompted roles.

---

## 10. The minimal durable core that must NOT be cut

In priority order — these are the load-bearing walls:

1. **Append-only event log (the WAL).** No log → no resume, no idempotency, no board report, no done-check proof. The single most important artifact.
2. **`run_config` + the law/budget/connects guards as code.** Bounded autonomy is the only thing separating "operator" from "liability"; this is what makes "no per-action approval" safe.
3. **Persistent browser profile + live session** (`./data/browser-profile`). Real Upwork needs durable login; lose it and every crash means re-auth + CAPTCHA risk.
4. **Artifact store with external-URL + before/after screenshot capture.** The done-check *is* evidence (screenshots + URLs + log). No proof = it didn't happen.
5. **Idempotency + external-truth reconciliation for side-effecting actions** (§8). The only thing that makes "REAL submit" safe to retry.
6. **The Codex adapter with schema validation + retry/fallback** (§6-7). The brain interface; must never stall the loop.
7. **Read Mode** (spec lines 889-899). Safe rehearsal (drafts + screenshots, zero external commits) is what makes the whole system testable before burning connects/reputation. Keep it as a hard pre-execution gate, not just a UI toggle.

Everything else — Next.js UI, mock connectors, commerce ledger, products/content, Fiverr, the 9-agent expansion, SSE, charts — is cuttable now without touching the done-check.

---

## 11. KEEP / CUT / CHANGE (summary)

**KEEP** (already-correct durable core): append-only event log (659, 1330); finite action state machine (647, 1333); persistent Playwright profile (871, 1348); Read/Execute modes (889-918); opportunity scoring + weights (1182-1202); screenshot-backed fulfilment (1399-1406); proposal package fields (942-952); application queue → `applications` table (1092-1118); per-step event names (1106-1118); board report reconciled from events (791, 1413).

**CUT** (dead weight under re-scope): Next.js/React/Tailwind/shadcn/SSE/Recharts (635-704, 1320-1346); mock connectors (706-741); mock commerce / `pat_ledger` / simulated orders (709-714, 1363, 1384); `products`/`content_posts`/`orders`/`commerce_events` tables (526-562, 575-594); `agent_runs`+`risk_events`+`board_reports` as tables (→ events/artifact); the 7-extra named agents (collapse to 2 roles); Fiverr actions/flows (1058-1090, defer); Ollama-as-default brain (685-686); "simulator-first" MVP Principle (619-633).

**CHANGE** (rebuild bodies, keep skeletons): pseudocode loop (804-842) → real Upwork + chat + Codex + resume; "LLM layer" (678-687) → Codex-CLI brain with `--output-schema`/`resume`; pivot from an action to a logged decision outcome; Risk Governor agent → law-engine code wrapping executors; data model 10→7 tables + log; **ADD** the entire chat subsystem (`threads`/`messages` + download/reply/upload actions) the spec is missing.

---

## 12. Risks

| # | Risk | Severity | Mitigation |
|---|---|---|---|
| R1 | **Upwork prohibits bots/browser automation/RPA on its pages and "will not approve exceptions"** (`marketplaces.md` finding 1, evidence: Upwork "Use bots and other automation properly"). The locked goal mandates exactly this → account suspension risk on the REAL account. | **critical** | Use a dedicated/expendable account for V0; run headed + human-paced + tiny volume (≤ a couple proposals) to avoid bot fingerprints; prefer **Project Catalog listing create/update** (seller surface, more tolerant) as the primary done-check satisfier, with proposal submit as a secondary, lower-frequency action; treat residual risk as an explicit human-accepted decision (see Q1). |
| R2 | **No idempotency for irreversible external actions** (spec gap). A crash between submit and confirmation → double-submit (double connects spend / duplicate proposal) or lost record. | **high** | Write-ahead intent + `action_started`/terminal events; embedded idempotency marker; **reconcile against platform state on resume** before any retry (§8). |
| R3 | **Codex-as-brain cost/latency/flakiness.** Each loop cycle = one `codex exec` spawn (process start + model latency, seconds–tens of seconds); a full run is 12+ spawns; `--output-schema` fidelity varies by model. | **high** | Batch (score all opportunities in one call); cap cycles; `--ephemeral` for stateless steps; retry-once + deterministic fallback so the loop never stalls; pin a known-good model; record token cost from `--json` into the ledger. |
| R4 | **Login / CAPTCHA / 2FA wall mid-run** stalls the whole run. | **high** | Headed persistent profile + one-time manual login; detect auth-required → emit `NEEDS_LOGIN`, pause cleanly, resumable; never attempt to auto-solve CAPTCHA. |
| R5 | **Self-thread harness fidelity** — chat round-trip proven against a controlled thread may diverge from a real buyer thread's DOM (download/upload controls differ). | **med** | Run the harness inside the *actual* logged-in Upwork Messages UI against a thread the user controls (second account or a real owned thread), not a synthetic page; assert on real attachment/upload affordances. |
| R6 | **Playwright selector brittleness** on Upwork's changing DOM breaks scan/submit/chat. | **med** | Text-first resilient selectors (spec line 1354); screenshot-on-failure; scan is best-effort with a seeded-URL fallback; treat each executor as independently retryable. |
| R7 | **"Imagine we won" fulfilment is vacuous** without a real input artifact. | **med** | Use the self-thread harness's REAL downloaded file as the deliverable's input → the deliverable is genuinely produced from real bytes, closing the loop with the done-check's file-download requirement. |
| R8 | **Event log is the only source of truth but is a plain file** — corruption/partial-write on crash. | **low/med** | `fsync` per append; one writer (run-dir lockfile); rebuild SQLite projection from the log; optional hash-chain for tamper-evidence. |

---

## 13. Open questions (human-only)

1. **Which Upwork account, and is suspension risk acceptable?** Given R1, do we run on a dedicated/expendable account, and does the human accept possible ban as the cost of "REAL proposal submit"? (The central decision.)
2. **Does the done-check accept a Project Catalog listing create/update as the "REAL ... listing submitted," or must it be a job *proposal* submit?** This materially changes R1 exposure.
3. **What is `N`** in "≥ N scored opportunities"? (Spec waffles between 40 (line 1307) and unspecified.)
4. **Connects budget and USD cap for the first real run?** (Spec defaults: max 5 proposals, min budget $15, fit≥75, risk≤35 — confirm for the live account.)
5. **What backs the self-thread harness** — a second Upwork account, a real owned client thread, or a fixture? (Determines R5 mitigation.)
6. **Codex auth + model + spend.** ChatGPT login vs API key for headless `codex exec`? Which model? Is paid model spend an accepted hard dependency now (it is the brain, no longer "optional")?
7. **Read-Mode acceptance bar** before any Execute run — what must a rehearsal produce (drafts + screenshots for which actions) before the human green-lights a live submit?
8. **Pivot/stop triggers** (spec open Qs lines 1469-1470): what ends the run — N opportunities scored + 1 submit + 1 chat round-trip achieved, a budget wall, or a wall-clock timebox?

---
*Report scope limited to architecture & agent loop. Marketplace-automation legality is surfaced as R1/Q1 but owned by the risk lane; the Hermes-plugin question is owned by a separate agent and intentionally not re-investigated here.*
