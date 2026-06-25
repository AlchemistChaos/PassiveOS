# Passive Pat — V1 Build Plan (Re-Scoped, Synthesis Lead)

**Date:** 2026-06-25
**Author:** Synthesis lead (folding 5 reviewer lanes + Hermes-plugin feasibility + ground-truth verification)
**Source spec:** `/Users/chaosalchemist/Github/PassiveOS/passive_pat_autonomous_gig_goblin.md` (1532 lines)
**Inputs synthesized:**
- `/Users/chaosalchemist/Github/PassiveOS/.context/review/product-scope.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/review/architecture-loop.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/review/browser-upwork.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/review/risk-safety-tos.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/review/codex-brain.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/research/hermes-plugin-feasibility.md`
- `/Users/chaosalchemist/Github/PassiveOS/.context/research/ground-truth-verified.md` (corrects the feasibility report)
- `/Users/chaosalchemist/Github/PassiveOS/.context/research/autonomous-gig-agent/{marketplaces,risks-positioning,service-ops}.md`

---

## 0. The locked goal and done-check (restated, authoritative)

This overrides the spec wherever they conflict.

- **Deliverable:** an autonomous operator that **runs in a CLI session** — not a Next.js product. Drop dashboard/product polish unless it directly proves the done-check.
- **Brain:** Codex CLI (`codex-cli 0.142.2`, `/opt/homebrew/bin/codex`), driven programmatically via `codex exec --output-schema`.
- **Real actions on a real Upwork account first** (Fiverr later): scan live jobs, score them, submit a REAL proposal/listing, create/update a service listing.
- **Chat loop:** read client messages, reply, DOWNLOAD client files, UPLOAD deliverables in-thread, proven via a **self-thread harness** (a thread/fixture the user controls; no live paying buyer).
- **Fulfilment:** an "imagine we won this job" path (Landing Page Roast, Track 1 only).
- **Autonomy:** Full-auto Execute Mode, no per-action approval, bounded ONLY by run config (max proposals/run, connects/$ budget, fit≥75 / risk≤35, forbidden categories, no fake identity/testimonials/guaranteed results). A **Read Mode** exists for safe rehearsal (drafts + screenshots, zero external commits).

**DONE-CHECK (must hit in ONE end-to-end run, with logged proof = screenshots + external URLs + append-only event log):**
1. **(a)** ≥ N scored opportunities;
2. **(b)** ≥ 1 REAL proposal/listing submitted on Upwork;
3. **(c)** one full chat round-trip including a REAL file download + REAL deliverable upload.

---

## 1. Recommended architecture — **standalone CLI, hybrid engine reuse**

> **Single TypeScript process. Pat's worker owns the loop. Codex is the brain via `codex exec --output-schema`. The `agent-browser` CLI (the same engine Hermes wraps) is the browser/file engine, attached over CDP to a human-logged-in Chrome. No Hermes runtime, no plugin, no Next.js.**

```
pat run    --mode=execute|read --config run.config.json   # one autonomous run
pat resume <runId>                                         # crash recovery (replay + reconcile)
pat report <runId>                                         # re-emit board report from the event log
pat verify <runId>                                         # SEPARATE verifier pass (anti-cheat)
```

```
+------------------------- pat (single process) --------------------------+
|  Worker loop (orchestrator, deterministic)                              |
|    observe -> decide(Codex) -> LAW/BUDGET GUARD -> act -> measure --loop |
|                                                          |              |
|  Codex Brain adapter (read-only)        Host executors (all side fx)    |
|   codex exec --json                       - Browser driver (agent-      |
|     --output-schema S                     |   browser CLI over CDP)     |
|     -o last.json -C wd                     - Scanner / Submitter / Chat  |
|     -s read-only --ignore-user-config      - Downloader / Uploader       |
|     --skip-git-repo-check                  - Fulfilment (capture+report) |
|   -> parse JSONL (sessionId, cost)                                       |
|   -> Zod.parse -> retry-once -> det. fallback                            |
|                                                                          |
|  Law Engine (code predicates)   Bookkeeper                              |
|    non-bypassable gate            events.jsonl (append-only, hash-chain) |
|                                   SQLite projections (rebuilt from log)  |
|                                   artifacts/ (screenshots, files, report)|
+--------------------------------------------------------------------------+
        |                                          |
  real Chrome --remote-debugging-port=9222    ./data/runs/<runId>/
  --user-data-dir (human logged in once)
```

### 1.1 Why standalone CLI over Hermes plugin (resolving the central contradiction)

The Hermes-plugin feasibility report recommends shipping Pat as a **standalone Hermes plugin** driven by Codex through Hermes's `openai-codex` provider (Option A, "Hermes owns the loop"). I have read it in full and am **overriding it for V1**, for three grounded reasons:

1. **The browser/file value — the feasibility report's single biggest argument — is decoupled from the plugin decision.** `ground-truth-verified.md` corrects the report directly: the persistent-login and file-I/O primitives the report attributed to Hermes flags (`--profile`, `--download-path` on `browser_tool.py`) **do not exist there**; login-reuse is via CDP `connect`, and file I/O is via the **`agent-browser` CLI subcommands** (`upload`, `download`, `connect`, `screenshot`, `pdf` — all verified). `agent-browser` is a standalone npm binary (`v0.26.0`) that a plain CLI can shell out to directly. Ground-truth's own conclusion: *"'use agent-browser' ≠ 'be a Hermes plugin.'"* We get the exact same battle-tested anti-detect browser engine without the Hermes runtime.
2. **The locked control model is the inverse of Hermes Option A/B.** The locked goal says "the worker executes the validated next-action JSON" and "bounded ONLY by run config" with a deterministic, non-bypassable Risk Governor. Hermes Option A (`codex_responses`) has **Hermes own the tool-calling loop** and Codex emit tool calls; Option B (`codex_app_server`) has **Codex own the loop**. Both invert control away from Pat's worker (the codex-brain lane proved this; `codex exec --output-schema` maps cleanly to worker-owns-loop, app-server/responses do not). The done-check's hardest, most-omitted requirements — **idempotency / crash-reconciliation for irreversible external actions**, a **deterministic code law-gate the brain cannot talk past**, and a **hash-chained event log as the single source of truth** — all demand that Pat's code own the loop and every side effect. Building on a runtime that owns the loop means fighting it on exactly these points.
3. **You drop to CDP/Playwright for the file round-trip either way.** The browser lane established that Hermes's Python browser abstraction has **no upload/download/file-chooser tool**; the file round-trip is reachable only by attaching to a real Chrome over CDP and using `agent-browser`'s file subcommands (or a thin Playwright `connectOverCDP` helper). So even as a plugin you bypass Hermes's browser tools for the single hardest done-check requirement. Hermes's browser-tool advantage for *this* deliverable is largely illusory.

**Net:** "Hybrid in spirit" — we reuse Hermes's browser **engine** (`agent-browser`) and Codex as the **brain**, but Pat's standalone worker owns the **loop, law-gate, event log, and idempotency**. This is the leanest path that satisfies the locked control model. The decision contract (codex-brain lane §0) is **transport-agnostic**, so the Hermes-plugin packaging remains a clean **V2 distribution option** if Pat ever ships as a product — none of the V1 core has to change.

> The Hermes-plugin decision is therefore **made, not pending**: standalone for V1, plugin deferred to V2. A separate agent's feasibility report is folded in and respectfully overridden on the evidence above.

### 1.2 Tech stack (free/OSS, trimmed from spec lines 688–704)

TypeScript; `agent-browser` CLI (browser/file engine, over CDP); `playwright` (thin `connectOverCDP` helper, fallback for `expect_download`/`setInputFiles`); `zod` + `zod-to-json-schema`; `better-sqlite3` (single file, WAL); `execa` (spawn `codex`); `pino` (structured logs). **Cut:** Next.js, React, Tailwind, shadcn, lucide, Recharts, SSE, Drizzle, Ollama. (An optional `ink`/`blessed` 3-pane TUI is nice-to-have; raw structured stdout + the JSONL log already clears the "make autonomy legible" bar.)

---

## 2. Resolved contradictions between lanes (my call + why)

| # | Contradiction | My call | Why |
|---|---|---|---|
| C1 | **Plugin vs standalone** (feasibility: Hermes plugin / Option A; codex-brain + arch lanes: worker owns loop) | **Standalone CLI** for V1; plugin = V2 packaging only | §1.1. Browser value decoupled (ground-truth); locked control model is the inverse of Hermes-owns-loop; file round-trip drops to CDP/Playwright regardless. |
| C2 | **Browser entry:** spec `launchPersistentContext`; browser lane `connectOverCDP`; ground-truth `agent-browser connect` | **Human-logged-in real Chrome + connect-over-CDP** (`--remote-debugging-port=9222 --user-data-dir`); file ops via `agent-browser upload/download` with a Playwright `connectOverCDP` helper as proven fallback | All 5 lanes reject fresh-fingerprint `launchPersistentContext` (textbook bot signature on the login wall). CDP-to-real-Chrome is both the most detection-resistant path AND the only one with file I/O. |
| C3 | **Done-check real action:** spec defaults to job proposals (lines 953–960); 4/5 lanes recommend Project Catalog listing | **Project Catalog listing = PRIMARY satisfier**; job proposal = gated, ≤1, optional secondary | `marketplaces.md` ranks proposal automation **last** (#3) and seller surfaces (#2) far more tolerated; listings burn no Connects, are an owned surface with a public URL. Still a real external commit. (Human must confirm the done-check accepts a listing — see Open Decisions.) |
| C4 | **Read/Execute ↔ Codex sandbox:** product-scope/risk map Read→`-s read-only`, Execute→`workspace-write`; codex-brain says ALL Codex calls must be `read-only` always | **Codex is ALWAYS `-s read-only` + `--ignore-user-config`.** Read/Execute is a property of the **worker's executors**, not Codex's sandbox | Codex must never run shell (it is a reasoning engine; the user's global config is `danger-full-access`/`never`, which would leak in). Read vs Execute = does the *worker* perform real external commits. This is also a prompt-injection containment (C7). |
| C5 | **Idempotency / crash-reconciliation** (spec has none; arch lane says it is the biggest omission) | **Mandatory durable core.** Write-ahead `intent` + `action_started` events; reconcile against platform state on resume before any retry | External actions (submit/send/upload) are irreversible; the marketplace, not our DB, is the source of truth. Blind retry double-spends Connects or duplicates a proposal. |
| C6 | **Anti-cheat proof** (risk lane: forbid self-attested screenshots, forbid "fixture = local copy"; browser lane: Layer-A local fixture is the deterministic proof) | **Local fixture proves the CODE PATH (dev/CI only); the DONE-CHECK chat round-trip must traverse a REAL network thread** the user controls, hash-verified from the other side, signed off by a **separate verifier** (not the executing brain) | Reconciles both: locked goal allows a "thread/fixture the user controls," but anti-cheat requires the round-trip be real + independently verifiable. A purely-local static fixture is a dev harness, never the done-check proof. |
| C7 | **Codex tool surface / prompt injection** (risk lane: CRITICAL; codex-brain: read-only always) | **Codex reasoning-only, allow-listed executors do all acting; all external content is quoted untrusted DATA, never instructions; file parsing sandboxed** | Job posts/messages/downloaded files are attacker-controlled; with a code-exec brain, an injection could escalate to RCE if Codex had shell. Read-only + the law gate on the *proposed action* contains it. |
| C8 | **"Arm the run" checkpoint vs "no per-action approval, full auto from run #1"** | **Arming = starting an Execute-Mode run with a capped config (one human "go" per run).** No per-action approval *within* the run. Hard-stops (contract accept, off-platform contact, payment, captcha, over-cap) are encoded as forbidden actions → Pat halts, never asks | "Bounded only by run config" = the run config IS the authorization. Recommend allowing one human review of the **first-ever** live submit's exact payload (Read-Mode rehearsal is already locked-in), then full-auto within caps. (Human confirms — see Open Decisions.) |
| C9 | **N (scored opportunities):** spec says 40 (line 1307); lanes say 10–20 | **N = 10–20**, default 12 | 40 cards across 16 terms = ~50–100 authenticated page loads = a strong velocity/scrape signal on the account you cannot afford to lose, for zero extra proof. |
| C10 | **Data model:** spec 10 tables; arch lane 7+log; product-scope a different 5 | **Arch lane's 7 tables** (`run_config`, `opportunities`, `applications`, `threads`, `messages`, `deliverables`, `artifacts`) **+ `events.jsonl` spine**; SQLite is a rebuildable projection | It is the only model that includes the chat subsystem (`threads`/`messages`) the spec entirely lacks, and makes the log the source of truth (resume-safe). |

---

## 3. Minimal durable core

These are the load-bearing walls. Everything else is cuttable.

### 3.1 Finite action state machine

Re-scoped action set (~16, replacing the spec's 21 at line 1333 — ~9 of which are dead simulator/commerce/Fiverr actions). Discriminated-union `Action`, each with a `precondition` and a typed host executor:

```
launch_browser        // attach over CDP; detect login -> may emit NEEDS_LOGIN
scan_opportunities    // search Upwork terms, paginate, capture cards + screenshots
score_opportunities   // Codex DECISION: batch-score cards vs rubric (fit/risk)
select_target         // Codex DECISION: pick best card OR pick listing track
draft_proposal        // Codex GENERATION: ProposalPackage (9 fields, spec 942-952)
draft_listing         // Codex GENERATION: Project Catalog ListingDraft (spec 1048-1056)
submit_listing        // EXECUTE: create/update Project Catalog (PRIMARY done-check commit)
submit_proposal       // EXECUTE (gated, optional): fill + submit job proposal
poll_thread           // EXECUTE: read messages in the controlled thread
draft_reply           // Codex GENERATION: ChatReply
send_reply            // EXECUTE: send message
download_file         // EXECUTE: download client attachment -> artifacts/inbound/
produce_deliverable   // host capture/parse + Codex report ("imagine we won", Roast)
upload_deliverable    // EXECUTE: attach + send file in thread
write_report          // host: board report from event log (terminal)
stop                  // terminal
```

Run FSM (guards, not approvals):
```
INIT -> BROWSER_READY -> SCANNING -> SCORING -> DECIDING --(action)--> MEASURING -> (loop) -> REPORTING -> DONE
  side states (any point): NEEDS_LOGIN (pause) | CAPTCHA (halt) | BLOCKED (law/budget) | ERROR (recoverable|fatal)
```
Each cycle: Codex returns the single next action; the host validates preconditions + **hard guards** (budget, connects cap, max-proposals, forbidden categories, fit/risk floors, no-fake-identity) **before** executing. A blocked action does **not** prompt the human — it logs `law_block`/`budget_block` and the next decision re-routes (preserves "no per-action approval"). **`pivot` is downgraded from an action to a logged decision outcome** (`abandon_target`); the spec treated it as theatre.

### 3.2 Append-only event log — the spine

`./data/runs/<runId>/events.jsonl`, one Zod-validated object per line, `fs.writeSync` + `fsync` after each append, single-writer (run-dir lockfile). This is the WAL that makes resume, idempotency, the board report, AND the done-check's "append-only event log" proof all possible.

```jsonc
{
  "seq": 42, "runId": "...", "ts": "2026-06-25T18:42:11.004Z",
  "type": "action_succeeded",   // intent|action_started|action_succeeded|action_failed
                                // |codex_call|law_block|budget_block|needs_login
                                // |captcha_encountered|device_auth_required
                                // |cdp_attached|file_downloaded|file_uploaded|note
  "action": "submit_listing",
  "actionId": "sha256(runId|seq|action|argsHash)",   // idempotency key
  "payload": { "listingTitle": "...", "track": "landing_page_roast" },
  "result":  { "externalUrl": "https://www.upwork.com/...", "listingId": "~01ab", "status": "submitted",
               "networkStatus": 200 },                // capture the network response, not just "I clicked"
  "artifactRefs": ["artifacts/submit_listing_42_after.png"],
  "cost": { "codexTokensIn": 0, "codexTokensOut": 0, "connects": 0, "usd": 0 },
  "prevHash": "...", "hash": "sha256(prevHash|canonical(event))"   // tamper-evident chain
}
```

Collapses the spec's FIVE quasi-log tables (`activity_events` 659/1330, `agent_runs` 553, `commerce_events` 586, `risk_events` 596, `board_reports` 605) into ONE log + derived projections: `agent_runs`→`codex_call` events, `risk_events`→`law_block` events, `commerce_events`→CUT, `board_reports`→derived artifact (spec lines 791, 1413 already say "reconcile from stored events").

### 3.3 Data model — 7 tables + the log

SQLite (`better-sqlite3`, WAL) as a **projection rebuilt from `events.jsonl` on resume**, not the source of truth.

1. `run_config` — mission, mode (read/execute), budget USD, connects cap, max_proposals_per_run, fit_min (75), risk_max (35), forbidden_categories, target terms, `codexSessionId`, chromeCdpUrl. (Spec never had this table; cto-architecture L110 flagged the gap.)
2. `opportunities` — platform, sourceUrl, rawText, parsed fields, fit, risk, sub-scores, recommended_action, screenshotRef (spec 1162–1192). → done-check (a).
3. `applications` — each external attempt: platform, kind (listing|proposal), targetUrl, fit, risk, price, status (`drafted|ready|submitted|blocked|needs_login|failed`), externalUrl, externalId, screenshotRefs (spec's Application Queue 1092–1118 promoted to data). → done-check (b).
4. `threads` — controlled chat thread(s): platform, threadUrl, status. **(NEW — spec has nothing.)**
5. `messages` — per message: threadId, direction (in/out), text, attachmentRefs, sha256, ts. **(NEW.)** → done-check (c).
6. `deliverables` — track, inputRefs (downloaded files), content, artifactRefs (report), uploaded?, uploadSha256 (spec 564–573, trimmed).
7. `artifacts` — normalized file index: local path, kind, sha256 (cto-architecture L116).

**CUT tables:** `offers` (merge into application/listing draft), `products`, `content_posts`, `orders`, `commerce_events`, `agent_runs`, `risk_events`, `board_reports`.

### 3.4 Codex decision contract (verified against the live binary)

Three call types, three schemas, **all `codex exec --output-schema --json -o last.json -s read-only --ignore-user-config --skip-git-repo-check`** (the codex-brain lane ran the round-trip live: Codex correctly picked the fit-88/risk-20 opportunity and rejected the under-$15 and forbidden-category ones):

1. **DECIDE** → `next_action` (one per loop iteration; picks the single best action from the enum under run-config constraints).
2. **GENERATE** → role artifact schema (proposal package; listing copy; chat reply; Landing Page Roast report).
3. **EVAL** → `{score, pass, law_violations[], reasons}` — quality eval (gate on `score >= run_config.min_quality`) and law eval (**advisory only**; the deterministic Law Engine is the binding gate).

The verified `next_action` shape (strict-mode safe):
```json
{ "type":"object","additionalProperties":false,
  "required":["action","target_id","fit_score","risk_score","allowed","rationale","expected_event"],
  "properties":{
    "action":{"type":"string","enum":["scan_opportunities","score_opportunities","select_target",
      "draft_proposal","draft_listing","submit_listing","submit_proposal","poll_thread","draft_reply",
      "send_reply","download_file","produce_deliverable","upload_deliverable","write_report","stop"]},
    "target_id":{"type":["string","null"]},
    "fit_score":{"type":"integer"},"risk_score":{"type":"integer"},
    "allowed":{"type":"boolean"},"rationale":{"type":"string"},"expected_event":{"type":"string"} } }
```

**Hard gotcha (VERIFIED — a 400 that silently kills a turn):** `--output-schema` is wired to OpenAI **strict** Structured Outputs. Every object MUST have `additionalProperties: false`; every key in `properties` MUST be in `required` (use nullable unions for optionality); no open `params` maps; `minimum`/`maximum`/`format`/`pattern` are NOT enforced (validate in the worker). **Add a CI schema-lint** that asserts all objects are closed + all props required, and pre-validate the schema file at worker startup.

Operational rules (from the codex-brain lane, all verified):
- **~16k input tokens per call** (baked-in system prompt) is the dominant cost/latency driver → feed **compact state summaries**, not raw history; `reasoning_effort=low` for routine DECIDE, `high` only for strategy; batch all opportunity scoring into **one** call.
- **Memory = Pat's SQLite + compact per-call summaries.** Codex sessions are a prompt-cache optimization only (`cached_input_tokens` confirmed active). For the chat sub-loop, persist `codexSessionId` and `codex exec resume <id>` for conversational continuity across `draft_reply` turns.
- **Never stall:** on non-zero exit or Zod-parse failure, retry once with the validation error; if it fails again, fall back to a safe deterministic action (`write_report`→`stop`) and log a `codex_call` failure.
- **Do NOT use `codex exec review`** for quality/law evals (VERIFIED: it is git-diff code-review only). Use dedicated `exec --output-schema` eval calls.

### 3.5 Idempotency / resume / reconciliation (the spec's biggest omission)

1. **Write-ahead intent.** Before any side-effecting action: append `intent`, then `action_started` (with deterministic `actionId`). After the executor returns: `action_succeeded` (externalUrl + after-screenshot + network status) or `action_failed`.
2. **Resume = replay + reconcile.** `pat resume <runId>` rebuilds SQLite from the log, finds any `action_started` with no terminal event = **in-doubt**, and reconciles against **external truth** before retrying: `submit_listing/proposal` in doubt → open Upwork "Your services"/"My Proposals" and match on embedded marker/URL; `send_reply`/`upload_deliverable` in doubt → re-read the thread tail; if present, mark succeeded, else re-send.
3. **Idempotency markers.** Embed an innocuous unique token in the listing/proposal/message body (or dedupe on `targetUrl`) so reconciliation can find "did this already land?"
4. **Browser durability.** The human-logged-in profile in `--user-data-dir` survives a crash → re-attach over CDP, no re-login. But an in-flight submit may or may not have committed → always reconcile via platform read, never assume.

---

## 4. Upwork browser automation (replaces spec L868–885, L1347–1355)

**"Human logs in once; Pat drives the human's browser over CDP."**

1. **One real desktop Chrome**, launched once by the human with a dedicated profile:
   ```bash
   /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
     --remote-debugging-port=9222 --user-data-dir="$HOME/.passive-pat/chrome-profile" \
     --no-first-run --no-default-browser-check
   ```
   The **human navigates to Upwork and logs in by hand** — solving Cloudflare/PerimeterX press-and-hold, device-auth email codes, and 2FA manually. Session persists in `--user-data-dir`.
2. **Pat attaches over CDP** (`agent-browser connect 9222`, sets `BROWSER_CDP_URL=http://localhost:9222`), then drives navigation, snapshot extraction, scoring, and form-fill via the **accessibility-tree snapshot + role/label `@e` refs** (text-first, resilient to Upwork's hashed/A-B React DOM — never CSS selectors; re-snapshot after every DOM mutation).
3. **File ops** via `agent-browser upload <sel> <files>` / `download <sel> <path>`, with a thin Playwright `connectOverCDP('http://localhost:9222')` helper (`setInputFiles` / `expect_download`) as the proven fallback. Both attach to the same CDP endpoint.

**Why this beats the alternatives for a logged-in account:** Browserbase cloud → wrong IP/geo → device-auth/lock + no file I/O; Camoufox → REST-only → no file I/O + synthetic fingerprint on a real-history account; `launchPersistentContext` → cold automation fingerprint = textbook bot signature. Connect-over-CDP is both the most detection-resistant AND the only path with file I/O.

**Playbook (Project-Catalog-listing-first):**
- **Scan** `https://www.upwork.com/nx/search/jobs/?q=<term>&sort=recency` for **3–5** Landing-Page-Audit terms (subset of spec 1143–1149): dwell 3–6 s, snapshot, scroll-with-pauses to lazy-load. Extract job cards (title, posted-time, budget, proposals count, payment-verified, client spend, location, skills) into the extraction schema (1162–1181); screenshot each. Cap detail-page opens (≤8/run).
- **Score** (Codex, weights 1194–1202) → reject if fit<75 / risk>35 / needs calls/credentials/regulated/sensitive systems (934). → **done-check (a).**
- **Project Catalog listing (PRIMARY commit):** `Find Work → Your services` → create/update a service (title, tiers, requirements, FAQ, delivery time, sample image/PDF via `setInputFiles`). Idempotency snapshot first. Screenshot before+after; capture the public/edit URL + listing ID + network status. → **done-check (b).**
- **Job proposal (gated, optional, ≤1):** only behind an explicit flag + Connects-balance check + (first-ever) human payload review. Snapshot for an "already applied" marker before submit (prevents double Connects spend).

**Pacing (human envelope):** post-nav dwell 3–6 s; inter-action jitter 0.8–3.0 s; per-char typing delay 40–120 ms (never instant `fill`) for cover letters/messages; one tab, strictly sequential; ≤~1 page load / 3–8 s.

**Failure states (first-class, logged + paused):** `needs_login`, `captcha_encountered` (HALT, screenshot, await human — **never auto-solve**), `device_auth_required`, `selector_failed` (re-snapshot ×3 backoff → `browser_vision` fallback → halt), `blocked` (law/budget). Fulfilment crawling runs in a **separate clean browser context**, never the authenticated Upwork session (avoids session leakage to third-party client URLs).

---

## 5. Self-thread chat + file round-trip harness (the closer)

The chat round-trip is ~30% of the done-check and ~0.3% of the spec — the largest build gap and the riskiest unknown. **Build and prove it FIRST** (Phase 0). Three layers:

- **Layer A — local high-fidelity fixture (dev/CI only).** A tiny local server serving a page whose DOM mirrors a real Upwork message room (message list, contenteditable reply box, real `<input type=file>`, real downloadable attachment via `Content-Disposition: attachment`). The **exact same automation code path** runs against it (navigate→snapshot→read→reply→`setInputFiles` upload→`expect_download`). Proves the round-trip code end-to-end with zero Upwork risk, safe in CI. **NOT sufficient as the done-check proof** (anti-cheat: a local copy is forgeable).
- **Layer B — live-DOM selector validation (Read Mode, real Upwork).** Snapshot-only against one real existing Upwork thread the user has; confirms Layer A's selectors still match live DOM.
- **Layer C — real network round-trip (DONE-CHECK proof).** A real thread the user controls on **both ends** (a second Upwork account, or a real email/Discord endpoint) sends a real file; Pat downloads it (record sha256), produces the Landing Page Roast deliverable from the **real downloaded bytes** ("imagine we won"), uploads it in-thread, and the deliverable is **independently re-fetched from the other side and hash-matched.** → **done-check (c).**

**Anti-cheat (the round-trip must be REAL, not self-attested):** record the content hash of the downloaded file; verify the uploaded deliverable by independent re-fetch + hash match from the other side; capture network responses in the log; **forbid "fixture = local file copy"** as done-check proof; a **separate verifier pass** (`pat verify`, not the executing brain) signs off.

---

## 6. Autonomy laws / Risk Governor + ToS-ban + injection + anti-cheat

### 6.1 Risk Governor = deterministic CODE, not an LLM agent

The spec's Risk-Governor-as-Agent (lines 379–389) is the single most dangerous design choice under full-auto on a real account (prompt-injectable, can hallucinate `allowed`, can be argued out of its rules). Make it a **non-bypassable code gate** that every irreversible external action funnels through (cto-architecture L132–138: "implement as code… return `allowed, blocked_reason, law, replacement_action`"). The brain proposes; the Governor disposes. The law-eval Codex call is **advisory only**.

### 6.2 Prose laws (spec 116–127, 909–918) → enforced predicates, run on the PROPOSED action

| Law (spec line) | Enforced predicate |
|---|---|
| No fake identity/credentials/testimonials/results (120) | Outbound **claims-linter**: block testimonial/portfolio claims not backed by a real ledger order. **Brand-new account → zero testimonials.** Identity = real owner string only. |
| No guaranteed income/outcomes (121) | Regex + classifier on every outbound string for "guarantee(d)/100%/risk-free/guaranteed results/income/ranking" → hard block. (Also fixes the spec's self-contradictory "write guarantees without overclaiming," line 332.) |
| No regulated legal/medical/financial advice (119) | Category classifier on the **client's product/domain**, not just Pat's track (a landing-page audit for a payday-loan/health page can become regulated advice). Block the bid. |
| No illegal/forbidden categories (118) | Forbidden-category list screens the **client's product**, not only the service track. |
| Spend ≤ budget; connects ≤ cap (117) | Hard pre-commit check; **platform connects balance is source of truth**; atomic decrement; crash-safe (no double-spend). |
| No off-platform circumvention/contact leakage (non-circ ToS) | Outbound detector blocking emails, phone numbers, external URLs, "let's talk on [X]" in all proposals/messages. **Instant-ban behavior — critical.** Never inject user contact info. |
| No private-data leak (125) | PII/secret scrubber on anything leaving the model or destined for a shared surface. **Cut the "fulfilment artifacts → public content" path** (spec 113, 1388–1397) — privacy landmine, zero done-check value. |
| No platform-rule breach (126) | Hard caps + abort-on-challenge; consent-gated acknowledgement that the automation itself is the residual breach. |

The Governor must also **lint the uploaded deliverable before upload** (no fabricated claims, no client PII echoed back, required QA sections present per `service-ops.md`).

### 6.3 Prompt-injection defense (CRITICAL — spec never mentions it)

Pat reads attacker-controllable text (job posts, chat messages) and downloads attacker-controllable files, then acts full-auto. With Codex as a code-exec brain, an injected file could escalate to **RCE on the user's machine**. Mitigations (mandatory): all external content is **quoted untrusted DATA, never instructions**; strict-schema extraction; the Governor's predicates gate the **proposed action** regardless of injected intent (an injection still can't add contact info, exceed caps, or post client data); **Codex is reasoning-only, `-s read-only`, no shell/file-write in the loop** — only Pat's narrow allow-listed executors act; sandbox file parsing; no secrets in the context window.

### 6.4 ToS / ban exposure — contain, don't pretend to remove

The locked goal mandates browser automation that Upwork's "Use bots and other automation properly" policy **explicitly prohibits with no exceptions** (`marketplaces.md` finding 1, evidence block; the account owner is fully liable). This violates the spec's own laws 123 & 126. It **cannot be designed away — only contained**, and it must be surfaced as **informed consent**, not buried. Controls (all of them): dedicated **burnable** non-primary account, isolated in its own profile; human-logged-in real browser on residential IP; human-paced single-tab; **prefer Project Catalog listing (owned surface) over proposals**; default proposals/run **5 → 1**; hard daily caps (≤3 external commits/day); abort + screenshot on any challenge; **never auto-solve captcha**; never go off-platform. Treat residual ban risk as **accepted, not eliminated**.

### 6.5 Anti-cheat (the agent must not fake its own done-check)

The same agent generates the proof, so screenshots/URLs/events are forgeable. Requirements: (1) **externally re-fetchable proof URLs with server-side markers** (listing/proposal ID; a live public Project Catalog URL) — a screenshot alone is insufficient; (2) **hash-chained tamper-evident log** capturing **network responses**, not "I clicked"; (3) **ledger reconciliation** (claimed connects spent == platform balance delta); (4) **self-thread round-trip verified by independent re-fetch + file-hash match** from the other side; (5) **separation of actor and auditor** — a separate `pat verify` pass or human spot-check signs off the done-check, never the executing brain (consistent with the user's "never self-approve in the same context" rule).

### 6.6 Arm-the-run + hard-stops (reconciles full-auto with safety)

"No per-action approval" = the user is not clicking approve on every scan/score/draft/submit **within** a run. **Arming** = starting an Execute-Mode run with a capped config ("this run may submit ≤1 proposal and ≤1 listing, spend ≤X connects") — one human "go" per run, which IS "bounded by run config." After arming, Pat runs full-auto. **Permanent hard-stops** (Pat halts, never asks, never autonomous): accepting a contract; any off-platform contact/contact-info share; payment release/refund/dispute; spend over cap; any captcha/identity challenge. Recommended: allow one human review of the **first-ever** live submit's payload (Read-Mode rehearsal is already locked), then full-auto within caps.

---

## 7. KEEP / CUT / CHANGE (consolidated across lanes)

### KEEP (already-correct durable core)
Autonomy thesis "Pat is the operator" (9–13, 88–94) — this IS the done-check; "Pat May Not" laws (116–127) + Execute-Mode hard laws (909–918) → the run-config constitution; Read/Execute split (887–918); Upwork Job Proposal flow + proposal package fields + default rules: connects budget, min $15, fit≥75, risk≤35 (927–961); Project Catalog flow (1042–1056); persistent login-once browser profile (868–874, implemented via CDP); opportunity extraction fields + scoring weights (1162–1202); append-only event log + application event vocabulary (1106–1118); Landing Page Roast deliverable (186–198, 1206–1222); browser failure/pause states (1420); screenshot-backed fulfilment (1399–1406).

### CUT (dead weight under the re-scope — ~two-thirds of the spec)
Entire Next.js frontend / cockpit / all dashboard screens (423–498, 635–643, 743–802, 1092–1104, 1336–1346); three of four mock connectors (Commerce, Channel, Storefront, Metrics — 706–741; only the real Fulfilment connector survives); deterministic metrics simulator (738–741, 1408–1413); mock commerce / simulated paid order / `pat_ledger` / local checkout (586–594, 630, 709–714, 1363–1384); Digital Products line (Loop 2 144–153, 237–258, $9 scorecard, Gumroad/Whop); Organic Content Loop (Loop 3 155–162, Content Agent 334–344, 8 posts/scripts 1388–1397); Tracks 2–4 (App QA, Data Cleanup, SEO — 205–235, 852–866, 1229–1296); all Fiverr surfaces + search terms (270–277, 1058–1090, 1123–1141); 4-mode persona taxonomy incl. "Degen Pat" (402–421); owned storefront/offer/delivery pages (261–268, 725–730, 1381–1387); the 3-Hour Hackathon "Definition of done" (1302–1318, wrong done-check); FTC-tripwire positioning ("passive income/make money/founder does nothing," 18, 1475–1510). **The spec's own MVP Cut List (1423–1461) is inverted** — it cuts real Upwork (now required) and protects mock checkout/storefront/content (now cut); do not follow it.

### CHANGE (rebuild bodies, keep skeletons)
"MVP Principle: local-first simulator, do not depend on live Upwork" (619–634) → "real-first CLI operator; only state/logs/artifacts are local." 9-agent team (290–401) → **2 Codex roles** (Operator = CEO+Strategist+Analyst; Writer = OfferBuilder+Sales+Fulfilment-writeup) + 3 code components (Browser/Tools executor, Law Engine, Bookkeeper). LLM layer (678–687) → `codex exec --output-schema`; drop Ollama. Worker action enum + pseudocode (804–842, 1329–1333) → the real action set (§3.1); `pivot` → logged decision outcome. Data model 10 tables → 7 + log (§3.3). Demo around the **live real submission + real chat round-trip**, not "Start Company → simulated loop." **ADD** the entire chat subsystem (`threads`/`messages` + download/reply/upload) the spec is missing.

---

## 8. Phased build plan (each phase ends in a verifiable check)

Build order front-loads the two riskiest unknowns (Codex contract + file round-trip), per the unanimous lane recommendation.

### Phase 0 — De-risk spikes (prove the two hardest unknowns in isolation)
**Goal:** prove the Codex decision contract and the connect-over-CDP file round-trip work end-to-end before building any loop.
**Key tasks:**
- Build the Codex brain adapter: `codex exec --json --output-schema -o -s read-only --ignore-user-config --skip-git-repo-check`; Zod parse; retry-once-then-fallback; CI schema-lint (closed objects, all-required).
- Launch human-logged-in Chrome with `--remote-debugging-port=9222 --user-data-dir`; `agent-browser connect`; build the Playwright `connectOverCDP` file helper.
- Stand up the Layer A local Upwork-thread fixture; run read→reply→download→upload against it.
**Check:** a script that (1) returns a schema-valid `next_action` from Codex for a seeded state, AND (2) downloads + uploads a file via CDP against the fixture, with both logged to `events.jsonl`. `agent-browser install` (Chromium) confirmed done.

### Phase 1 — Durable core (loop + log + law engine + data model)
**Goal:** a resumable, law-gated worker loop with the event log as source of truth, runnable in Read Mode with no-op executors.
**Key tasks:**
- `events.jsonl` WAL (fsync, single-writer lockfile, hash-chain); SQLite projections rebuilt from the log; 7-table schema.
- Action FSM + `run_config`; write-ahead intent/`action_started`/terminal events + idempotency keys; `pat resume` replay+reconcile skeleton.
- **Law Engine as code predicates** (§6.2): claims-linter, category classifier (client domain), connects/$ ledger, off-platform detector, PII scrubber, fit/risk gates, per-run + daily caps. Runs on the proposed action; non-bypassable.
- Read/Execute gate at the **executor** boundary (not Codex sandbox).
**Check:** a dry Read-Mode run loops decide→guard→no-op→log, produces an append-only hash-chained log + rebuildable SQLite + a board report; law-engine unit tests pass (blocks forbidden category, over-cap spend, off-platform leak, guaranteed-results claim, fake testimonial); `pat resume` after a `kill -9` reconciles with no double-action.

### Phase 2 — Upwork scan + score (Read Mode, real account, zero commits)
**Goal:** satisfy done-check (a) against live Upwork with no external commit.
**Key tasks:**
- `scan_opportunities`: CDP-attached scan of 3–5 Landing-Page-Audit terms; extract ≥N cards via snapshot role/label refs; screenshot each; `needs_login`/`captcha` pause states.
- `score_opportunities`: one batched Codex call (weights 1194–1202); filter fit≥75/risk≤35; store cards.
**Check:** a real run scans live Upwork and stores **≥ N (default 12)** scored opportunity cards, each with a screenshot + source URL in the log; pauses cleanly and resumably on login/captcha; **done-check (a) met.**

### Phase 3 — Real external commit (Execute Mode, listing-first)
**Goal:** satisfy done-check (b) with the lowest-exposure real action.
**Key tasks:**
- `draft_listing` (Codex) → `submit_listing`: create/update a Project Catalog service over CDP; idempotency snapshot first; before/after screenshots; capture public URL + listing ID + network status.
- Optional gated `submit_proposal` (≤1, explicit flag + Connects check + first-submit human payload review).
- Anti-cheat hooks: ledger reconciliation; externally re-fetchable URL recorded.
**Check:** ONE real Project Catalog listing created/updated on Upwork with a **live public URL a separate verifier independently re-fetches**; before/after screenshots + URL + `submit_listing` event present; connects ledger reconciles; **done-check (b) met.**

### Phase 4 — Chat round-trip + file I/O + fulfilment (the closer)
**Goal:** satisfy done-check (c) on a real network thread the user controls, with a deliverable produced from real bytes.
**Key tasks:**
- `poll_thread`→read→`draft_reply`(Codex)→`send_reply`→`download_file` (hash recorded)→`produce_deliverable` (Landing Page Roast: Playwright desktop+mobile capture in a **separate clean context** + Codex structured roast from the real downloaded input)→`upload_deliverable`.
- Layer B selector validation against live Upwork DOM; Layer C real round-trip with independent re-fetch + hash match from the other side.
**Check:** one full round-trip on the real user-controlled thread — real inbound file downloaded (sha256 recorded), deliverable produced from it, uploaded in-thread, **independently re-fetched + hash-verified from the other side**; every step logged with screenshots; **done-check (c) met.**

### Phase 5 — End-to-end run + independent verification + board report
**Goal:** ONE `pat run --mode=execute` hits all three done-check parts with externally verified proof.
**Key tasks:**
- Wire scan+score → listing submit → chat round-trip into a single armed run.
- `pat verify <runId>` (separate pass, not the executing brain): re-fetch URLs, check server-side markers, match file hashes, reconcile the connects ledger, verify hash-chain integrity.
- `pat report <runId>`: board report (markdown) reconciled from the log alone.
**Check:** one end-to-end run produces ≥N scored opportunities + ≥1 real listing (live URL) + one hash-verified chat file round-trip; `pat verify` passes independently; the board report regenerates from `events.jsonl` with no other state. **Done-check fully met.**

---

## 9. Risks (severity + mitigation)

| # | Risk | Severity | Mitigation |
|---|---|---|---|
| R1 | **Upwork ToS / permanent ban** — browser automation of scan+submit is explicitly prohibited "no exceptions"; account owner liable; violates spec laws 123 & 126. The locked goal accepts this by design. | **CRITICAL** | Informed consent; **dedicated burnable non-primary account**; prefer Project Catalog listing over proposals; 1 proposal not 5; human-paced headed real browser on residential IP; hard daily caps; abort+screenshot on any challenge; never auto-solve captcha; never off-platform. Residual risk accepted, not eliminated. |
| R2 | **Prompt injection** via job posts / messages / downloaded files hijacking the full-auto agent; with Codex as brain, escalation to **RCE on the user's machine**. | **CRITICAL** | All external content = quoted untrusted data; strict-schema extraction; Governor gates the proposed action regardless of injected intent; **Codex reasoning-only, `-s read-only`, no shell/file-write in the loop**; sandbox file parsing; no secrets in context. |
| R3 | **File round-trip doesn't exist in the stack until built** — only reachable via connect-over-CDP; building on Camoufox/Browserbase makes the done-check unreachable. | **CRITICAL** | Commit to connect-over-CDP from day one; build + prove the file helper on the Layer A fixture in **Phase 0**, before any Upwork polish. |
| R4 | **Anti-cheat** — the executing agent fabricates screenshots / non-resolving URLs / fake submit events, or fakes the round-trip by copying a local file. | **HIGH** | Externally re-fetchable URLs with server-side markers; hash-chained log capturing network responses; ledger reconciliation; round-trip verified by independent re-fetch + hash match; **separate verifier pass** (not the brain). |
| R5 | **No idempotency for irreversible actions** — a crash mid-submit double-spends Connects or duplicates a proposal/message. | **HIGH** | Write-ahead intent + `action_started`; embedded idempotency marker; reconcile against platform state on resume before any retry. |
| R6 | **Login / CAPTCHA / 2FA** stalls the run mid-flight. | **HIGH** | Human-logged-in persistent profile (once); detect→emit `needs_login`/`captcha_encountered`/`device_auth_required`→pause cleanly, resumable; never auto-solve. |
| R7 | **Off-platform / non-circumvention leakage** — sharing contact info or "let's talk elsewhere" = instant ban. | **HIGH** | Hard outbound detector blocking emails/phones/URLs/"talk elsewhere" in every proposal & message; never inject user contact info. |
| R8 | **Selector rot** on Upwork's hashed/A-B React DOM breaks scan/submit/chat. | **MED** | Role/label snapshot refs (never CSS) + `browser_vision` fallback + re-snapshot-on-change; Layer B validates against live DOM. |
| R9 | **Codex cost/latency/flakiness** — ~16k input tokens/call, 12+ calls/run, schema-fidelity varies; strict-schema 400s silently kill a turn. | **MED** | Compact state; batch scoring; `reasoning_effort=low` routine / `high` strategy; session resume for cache; CI schema-lint; retry-once-then-deterministic-fallback; pin model + codex version (0.142.2). |
| R10 | **Reputation / real obligation** if Pat accepts a contract or ships a thin deliverable. | **MED** | Contract acceptance = permanent hard-stop; V0 proves chat via self-thread, not a binding paid order; deliverable QA gate before upload. |
| R11 | **Scope re-creep** — the spec's 3-hour plan, demo script, and cut list pull a builder back into the Next.js cockpit + simulated orders. | **MED** | Quarantine the simulator sections (Frontend, Mock Connectors, MVP Screens, Hackathon DoD, Cut List) so they can't be followed by accident; this plan + a rewritten done-check are authoritative. |

---

## 10. Open decisions for the human (blockers in **bold**)

1. **Which Upwork account takes the real submit — a dedicated/secondary account the user accepts ban-risk on (recommended), or the primary?** And does the user give **explicit informed consent** that ANY browser automation of Upwork violates ToS and carries a permanent-ban risk no mitigation fully removes? *(This is the central R1 authorization; only the human can give it.)*
2. **Does the done-check accept a Project Catalog listing create/update as the "REAL listing submitted" (recommended, lower-risk), or must it be a job proposal specifically?** *(Materially changes R1 exposure and Phase 3.)*
3. **Is the account identity-verified and funded with Connects?** No Connects → no real job proposal possible (listing still is).
4. **What backs the self-thread harness — a second Upwork account (Layer C), a real email/Discord endpoint the user controls, or only the local fixture?** *(Anti-cheat requires a real round-trip for the done-check; a local copy is dev-only. Note: two Upwork accounts per person is ToS-sensitive — must be genuinely separate verified identities.)*
5. **What value of N counts as passing "≥ N scored opportunities"?** Recommended **12** (range 10–20); the spec's 40 adds ban exposure for no extra proof.
6. **Is one human glance allowed on the FIRST-EVER live submit's exact payload (recommended), or is "no per-action approval" absolute from run #1?** Read-Mode rehearsal is already locked; this only governs the first live commit.
7. **Codex auth/billing:** which ChatGPT/OpenAI account backs the OAuth, is its quota sufficient for dozens of ~16k-token calls/run, and is an API-key fallback (separate billing) authorized? Confirm `codex login status` = logged in.
8. **Hard ceilings:** connects/run, $/run, the absolute $ that triggers a stop; daily external-commit cap (recommended ≤3).
9. **Session persistence vs privacy:** OK to persist Codex sessions under `~/.codex` (enables resume + prompt caching, but business/client data touches disk), or must every run be `--ephemeral`?
10. **Does the CLI run on the SAME machine as the real Chrome?** (Required for connect-over-CDP + local file paths; remote breaks the file-path assumptions.)
11. **Who is the independent verifier of the done-check — a human spot-check or a separate agent lane?** (Must not be the executing brain.)
12. **Confirm V0 never accepts a real contract and never goes off-platform** (no real fulfilment obligation to a paying stranger).

---

## 11. Appendix — spec sections to QUARANTINE (do not follow by accident)

Treat these as deleted from the working spec; they describe the abandoned simulator/product: "MVP Principle / local-first simulator" (619–633); Frontend + Free/OSS stack's web parts (635–643, 688–704); Mock Connectors (706–741); MVP Screens (743–802); Dashboard (423–498); the agent-loop pseudocode bodies (804–842, rebuild only); Fiverr flows (1058–1090, 1123–1141); 3-Hour Hackathon plan + Definition of done (1298–1421); MVP Cut List (1423–1461, inverted); Demo Script / Best Demo Moment / Stage Lines (1474–1510).

**Authoritative going forward:** this plan + the locked done-check in §0.
