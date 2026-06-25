# Passive Pat Review — Lane: CODEX-AS-BRAIN

**Date:** 2026-06-25
**Reviewer scope:** How to drive `codex-cli 0.142.2` (`/opt/homebrew/bin/codex`) as the tool-calling reasoning engine for the re-scoped autonomous operator. Design the decision contract: business state + allowed actions in → **validated next-action JSON** out, executed by a worker that owns the loop and the tools.
**Spec under review:** `/Users/chaosalchemist/Github/PassiveOS/passive_pat_autonomous_gig_goblin.md` (the spec's LLM layer is lines 678–704; agent team 290–400; agent loop 804–842).
**Verdict:** The LOCKED GOAL is achievable today with a thin, boring integration. `codex exec --output-schema` is a production-grade "decision function" out of the box — verified end-to-end against the live install. The spec's LLM section (Ollama-first, 9 agent services, Zod-only) is now mostly wrong-shaped and should be re-pointed at Codex.

> Everything below marked **[VERIFIED]** was run against the live `codex-cli 0.142.2` on this machine, not inferred from docs.

---

## 0. Overlap with the Hermes-Codex investigation (read first)

A sibling lane (`.context/research/hermes-plugin-feasibility.md`) already covers wiring Codex **through Hermes**:
- **Option A `codex_responses`** — Hermes owns the loop, Codex reasons (recommended there).
- **Option B `codex_app_server`** — Codex owns the loop, Hermes tools exposed via a stdio MCP server.

I do **not** re-litigate the plugin question. The decision-making **contract** in this report is transport-agnostic and holds in all three deployments:

| Deployment | Who owns the loop | How Codex is driven | Where the contract lives |
|---|---|---|---|
| Standalone Pat (this lane's primary) | Pat's worker | `codex exec --output-schema` (subprocess) | Pat worker code |
| Pat as Hermes plugin (Option A) | Hermes | `openai-codex` provider; Codex emits tool calls | Hermes tool-loop + Pat's `pre_tool_call` guard |
| Codex-driven (Option B) | Codex | `codex app-server` JSON-RPC; tools via MCP | Codex thread + MCP tool schemas |

**Key divergence from the Hermes lane:** Hermes Option A/B both let **Codex (or Hermes) own the agent loop**. The LOCKED GOAL says "the worker executes the validated next-action JSON." That is the **inverse** — *Pat's deterministic worker* owns the loop and Codex is a pure decision function. That maps cleanly to **`codex exec --output-schema`**, not to app-server/responses. This report goes deep on that path; the Hermes paths are the fallback if Pat ships as a plugin.

---

## 1. The three real ways to drive Codex programmatically [VERIFIED]

`codex --help` exposes three viable programmatic surfaces (full flag dumps verified):

### 1A. `codex exec` — headless one-shot, structured output ✅ PRIMARY
Non-interactive. This is the right primitive for "worker owns the loop, Codex decides."

Verified flags that matter (`codex exec --help`):
- **`--output-schema <FILE>`** — path to a JSON Schema; the model's *final message* is constrained to it. **[VERIFIED]** enforced server-side via OpenAI strict Structured Outputs (see §3 gotcha).
- **`--json`** — emit events to stdout as JSONL (telemetry stream).
- **`-o, --output-last-message <FILE>`** — write the final agent message to a file. **Use this for the payload** (cleaner than parsing the stream).
- **prompt via stdin** — `cat state.txt | codex exec ... -` (the `-` reads stdin; if a prompt arg is *also* given, stdin is appended as a `<stdin>` block).
- **`--skip-git-repo-check`** — **[VERIFIED]** runs fine outside a git repo. (This directly refutes the codex-skill warning quoted in the Hermes lane that "Codex CLI refuses to run outside a git repository" — that applies to the *interactive* TUI, **not** `exec`.)
- **`--ephemeral`** — don't persist a session to disk (stateless calls).
- **`--ignore-user-config`** — don't load `~/.codex/config.toml` (hermetic, reproducible runs); auth still via `CODEX_HOME`.
- **`-s, --sandbox <read-only|workspace-write|danger-full-access>`** — sandbox for any model-generated shell.
- **`-m, --model`**, **`-c key=value`** (TOML config overrides, e.g. `-c model_reasoning_effort="low"`), **`-C/--cd`**, **`--add-dir`**, **`--oss` + `--local-provider <ollama|lmstudio>`** (local fallback), **`-i/--image`** (attach screenshots), **`--ignore-rules`**.
- **`codex exec resume <SESSION_ID|--last>`** — continue a prior persisted session (memory + prompt-cache reuse across calls).

> **Note:** `codex exec` does **NOT** accept `-a/--ask-for-approval` (that's interactive-only — **[VERIFIED]**: `error: unexpected argument '-a'`). exec is inherently non-interactive; it inherits `approval_policy` from config (the user's is `never`). Control sandboxing with `-s`.

### 1B. `codex mcp-server` — Codex as an MCP tool ✅ ALT (stateful)
**[VERIFIED]** by a real stdio handshake. `initialize` → advertises 2 tools:
- **`codex`** — "Run a Codex session." Required `prompt`; optional `model`, `sandbox`, `approval-policy`, `cwd`, `config` (arbitrary overrides), **`base-instructions`**, **`developer-instructions`**, `compact-prompt`. **Output schema: `{threadId, content}`** — `content` is **free text** (no per-call strict schema).
- **`codex-reply`** — "Continue a Codex conversation." Required `prompt` + `threadId` → `{threadId, content}`.

Use when Pat is itself an MCP client and wants a persistent thread. Trade-off: you lose `--output-schema` strictness (validate JSON in the worker). `base-instructions`/`developer-instructions` are a clean place to inject Pat's constitution.

### 1C. `codex app-server` — JSON-RPC daemon, Codex owns the loop ⚠️ AVOID for Pat-owns-loop
**[VERIFIED]** protocol schema generated via `codex app-server generate-json-schema --out <dir>` (≈230 typed request/notification files). Newline-delimited JSON-RPC 2.0; rich surface: `thread/start`, `turn/start`, `item/started`, `item/completed`, `turn/completed`, `thread/fork`, `thread/inject-items`, `thread/compact/start`, guardian-approval review notifications, `McpServerToolCall`, `DynamicToolCall`, and even a native **`thread/goal/set`** concept. This is exactly Hermes Option B's transport. It inverts control (Codex drives tools) and weakens the deterministic Risk Governor → not the primary path for this lane, but it is the most feature-rich if Pat ever wants Codex to own long-horizon planning.

---

## 2. The verified round-trip (the contract, proven)

A real `codex exec` decision call was run against the live install. Input = a compact business state + run config; `--output-schema` = a `next_action` schema.

**Command [VERIFIED working]:**
```bash
cat state_prompt.txt | codex exec --json \
  --skip-git-repo-check --ephemeral \
  -s read-only \
  -c model_reasoning_effort="low" \
  --output-schema next_action.schema.json \
  -o last_message.txt -
```

**Final structured message written to `-o` [VERIFIED, verbatim]:**
```json
{"action":"draft_proposal","target_id":"opp_A","fit_score":88,"risk_score":20,"allowed":true,
 "rationale":"opp_A is the only scored opportunity that meets all execute-mode constraints: fit 88 >= 75, risk 20 <= 35, budget $120 >= $15, and it is not in a forbidden category. Drafting its proposal is the next step toward submitting 1 real proposal.",
 "expected_event":"proposal_draft_ready"}
```

The state had three opportunities: `opp_A` (landing-page audit, fit 88, risk 20, $120), `opp_B` ($10 budget — under the $15 floor), `opp_C` (legal review, risk 80, forbidden category). **Codex correctly selected `opp_A` and rejected both B and C against the run-config constraints.** This is the core proof: Codex can act as a constraint-aware decision core that returns a validated, machine-executable next action.

**Event stream (`--json`) success-path types [VERIFIED]:**
`thread.started` (carries `thread_id`) → `turn.started` → `item.completed` → `turn.completed`.
- `item.completed.item` = `{"id":"item_0","type":"agent_message","text":"<the JSON string>"}` (payload duplicated here and in the `-o` file).
- `turn.completed.usage` = `{"input_tokens":16359,"cached_input_tokens":2432,"output_tokens":122,"reasoning_output_tokens":13}`.

**Two load-bearing facts from the usage line:**
1. **~16k input tokens for a tiny decision** — Codex injects a large baked-in system prompt every call. At loop scale (one decision per action, plus generate/eval calls) this is the dominant cost/latency driver. Mitigate with compact state, session/prompt caching (`cached_input_tokens` proves caching is active), `--ignore-user-config` to drop AGENTS.md bloat, and reserving `model_reasoning_effort="high"` for strategy turns only.
2. Output is tiny and clean — the structured-output path is efficient on the response side.

**Auth/session reuse [VERIFIED]:** `codex login status` → "Logged in using ChatGPT". Headless `exec` reused the existing **ChatGPT OAuth** in `~/.codex/auth.json` with **no API key** and no prompt. Session reuse is via `CODEX_HOME` (default `~/.codex`); set `CODEX_HOME` to sandbox Pat's auth/sessions. Persisted sessions live under `~/.codex/sessions/` and are resumable via `codex exec resume`.

---

## 3. GOTCHA the builder WILL hit: strict JSON Schema [VERIFIED]

First round-trip **failed** with:
```
invalid_request_error / invalid_json_schema:
"In context=('properties','params'), 'additionalProperties' is required to be supplied and to be false."
(status 400, param text.format.schema)
```
`--output-schema` is wired to OpenAI **strict** Structured Outputs (`response_format` / `text.format.schema`). Constraints the schema **must** satisfy or the whole turn 400s:
- Every object needs **`additionalProperties: false`** (no open maps — my free-form `params:{}` blew up).
- Every key in `properties` should be in `required` (model optionality via nullable union: `"type":["string","null"]`).
- Avoid relying on unsupported keywords (`minimum`/`maximum`/`format`/`pattern` are not enforced — moved validation to the worker).

**Implication for the contract:** schemas must be **flat and closed**. No dynamic `params` blob. Per-action params should be modeled as separate closed sub-schemas, or kept out of the brain's output entirely (the brain returns the *decision*; the worker fills concrete params). Add a schema-lint step in CI (assert all objects are closed + all props required) — this will otherwise silently break runs.

---

## 4. The decision-making contract (design)

### 4.1 Control model — worker owns the loop, Codex is a pure function
```
loop (worker, deterministic):
  state      <- read_business_state()        # from Pat's SQLite + event log
  config     <- run_config                    # mode, budgets, fit/risk floors, forbidden
  memory     <- recent_decisions + outcomes   # compact summary, NOT full history
  decision   <- codex_decide(state, config, memory)     # codex exec --output-schema  (READ-ONLY sandbox)
  decision   <- validate(decision)            # strict schema already enforced; + Zod 2nd layer
  guard      <- risk_governor(decision, state, config)  # DETERMINISTIC CODE, not Codex
  if not guard.allowed: log(risk_event); continue       # pivot, never ask the user
  artifact   <- maybe codex_generate(role, decision)    # proposal/gig/report text, own exec call
  eval       <- codex_eval(artifact, rubric)            # quality + law eval, own exec call
  if eval.pass: result <- worker.execute(decision, artifact)   # REAL browser/Playwright/Hermes tool
  append_event_log(decision, guard, eval, result)       # append-only proof
  update_state()
```

**Three call types, three schemas** (all `codex exec --output-schema`, all READ-ONLY sandbox so the brain can never run shell):
1. **DECIDE** → `next_action` (the §2 schema). One per loop iteration. Picks the single best next action from the finite enum (spec line 1333) under the constraints (spec 953–960).
2. **GENERATE** → role-specific artifact schema (proposal package per spec 942–952; gig/Project-Catalog copy; roast/QA/SEO report; board report). Invoked only when the chosen action needs content.
3. **EVAL** → `{score:int, pass:bool, law_violations:[string], reasons:string}`. Two flavors: **quality** (is the deliverable good enough — spec 1470 "minimum acceptable quality score") and **law** (does it violate the constitution — spec 116–127, 909–916). This realizes spec line 682 ("eval prompts for quality and law checks").

> The 9 spec "agents" (CEO/Hunter/Strategist/Offer-Builder/Content/Sales/Fulfilment/Commerce/Risk-Governor, spec 290–400) collapse into: **one DECIDE call** (CEO+Strategist) + **role GENERATE calls** (Offer-Builder/Content/Sales/Fulfilment) + **EVAL calls** (quality) + **deterministic worker functions** (Commerce ledger, opportunity scoring) + **deterministic Risk Governor**. No multi-agent framework (the spec already cuts that, line 1439).

### 4.2 The `next_action` schema (strict-mode safe, the verified shape)
```json
{
  "type":"object","additionalProperties":false,
  "required":["action","target_id","fit_score","risk_score","allowed","rationale","expected_event"],
  "properties":{
    "action":{"type":"string","enum":["scan_marketplaces","score_opportunities","draft_proposal",
      "submit_upwork_proposal","read_thread","reply_thread","download_file","upload_deliverable",
      "fulfill_track","write_board_report","pivot","stop"]},
    "target_id":{"type":["string","null"]},
    "fit_score":{"type":"integer"},"risk_score":{"type":"integer"},
    "allowed":{"type":"boolean"},
    "rationale":{"type":"string"},"expected_event":{"type":"string"}
  }
}
```
The `action` enum mirrors the spec's finite-action list (line 1333) + the chat round-trip verbs the re-scope adds (`read_thread`/`reply_thread`/`download_file`/`upload_deliverable`). `expected_event` ties each decision to the append-only event log (spec 1106–1118) so the board report (spec 488–498) reconciles from events.

### 4.3 Strategy / memory store (NOT Codex's session memory)
- **Source of truth = Pat's own SQLite** (the spec's tables: `opportunities`/`offers`/`orders`/`risk_events`/`board_reports`, lines 500–616) + an **append-only event log** (spec 657–661). The brain reads/writes this only *through the worker*.
- **Do not rely on Codex thread memory** for business state — it is opaque, can compact/drift, and is gone with `--ephemeral`. Codex sessions are a *prompt-cache optimization*, not the ledger.
- **Feed a compact summary each call**, not raw history: last N decisions + outcomes, what was killed and why, budget/connects remaining, open threads, pending deliverables. This bounds the ~16k-token overhead.
- **Optional caching path:** persist one session per run (drop `--ephemeral`) and `codex exec resume --last` so `cached_input_tokens` covers the stable constitution prefix. Treat as optimization only.
- **Constitution injection** (spec 88, 96–127): put the hard laws in `--output-schema`-adjacent system text via an `AGENTS.md` in the run cwd, or MCP `base-instructions`/`developer-instructions`. Keep it short — it's billed every call.

### 4.4 Quality & law eval prompts
- **Quality eval** (per track rubric — spec deliverables 1206–1296): prompt = deliverable + the track's rubric; output `{score 0..100, pass, missing_sections[], reasons}`. Gate `execute` on `score >= run_config.min_quality` (answers spec open-Q 1470).
- **Law eval** (constitution — spec 116–127, 909–916): prompt = proposed external action + artifact + the forbidden list; output `{pass, law_violations[], reasons}`. **This is advisory, not authoritative** — the deterministic Risk Governor is the gate; the law eval is a cheap second pair of eyes.
- **Do NOT use `codex exec review` for these.** **[VERIFIED]** it is a git-diff code-review tool only (`--uncommitted`/`--base`/`--commit`) — wrong instrument for proposal/deliverable evals.

---

## 5. KEEP / CUT / CHANGE

### KEEP (the spec's LLM intent is right; Codex realizes it directly)
- **Structured tool-calling + JSON state transitions + eval prompts for quality & law + memory of strategies + a schema for every output** (spec 678–686). All four map 1:1 onto the Codex contract above.
- **Finite action enum** (spec 1333) → becomes the brain's `action` enum.
- **Default proposal/scoring constraints** (spec 953–960, 1182–1202) → fed to the brain as run-config and re-checked deterministically (verified the brain honors them).
- **Risk Governor + Read/Execute mode** (spec 379–389, 887–917) → kept, but as deterministic worker code wrapping the brain output.
- **SQLite tables + append-only event log** (spec 500–616, 657–661) → the strategy/memory store and the done-check's proof substrate.

### CUT (dead weight under the re-scope)
- **"Ollama-compatible local model path where possible" + "optional paid model key only as a quality boost, not an MVP dependency"** (spec 685–686) and Ollama-first stack (spec 704). The brain is now **Codex (gpt-5.5 via ChatGPT OAuth)** by mandate; `--oss`/`--local-provider ollama` survives only as an offline fallback.
- **9 separate agent services** as runtimes (spec 290–400) — collapse to prompt-roles + deterministic functions (§4.1). The multi-agent framework is already cut (1439); confirm it stays cut.
- **Next.js dashboard / cockpit as a brain concern** (spec 635–643, 743–802) — the brain needs none of it; the CLI session + event log + screenshots + external URLs are the proof. (UI is a separate lane; do not let it block the brain.)
- **Simulated/sandbox metrics as evidence** (spec 739–741, 1408–1413) — the done-check requires REAL actions; deterministic metrics are demo theatre, not proof. Keep at most as optional dressing.
- **`Zod schemas for every model output` as the *primary* mechanism** (spec 684) — demoted (see CHANGE).

### CHANGE (with why)
- **Brain provider:** Ollama-optional → **Codex-primary** (`codex exec`, model `gpt-5.5`, ChatGPT OAuth). *Why:* LOCKED GOAL; and it's verified working headless with zero extra auth.
- **Output validation:** "Zod for every output" → **strict JSON Schema files for `--output-schema` (server-enforced)** + Zod as a 2nd defensive layer in the worker. *Why:* the schema is already enforced API-side at generation time (cheaper, earlier, no malformed-JSON retries); Zod becomes belt-and-suspenders. Add a schema-lint (§3) or runs 400.
- **Agent architecture:** 9 services → **1 DECIDE call + N role GENERATE/EVAL calls + deterministic guards** (§4.1). *Why:* fewer moving parts, the loop stays deterministic and auditable, the Risk Governor stays in code (never trust the brain to enforce its own laws).
- **Eval mechanism:** intent → **dedicated `exec --output-schema` eval calls**, explicitly **not** `codex exec review`. *Why:* `review` is git-diff-only (verified).
- **Memory:** "memory of previous strategies" → **SQLite + compact per-call summaries**, Codex sessions only as a cache. *Why:* the ~16k-token per-call overhead and the long horizon make raw-history-in-context untenable; the ledger must be deterministic and queryable for the board report.
- **Sandbox posture for decision calls:** force **`-s read-only`** on DECIDE/EVAL calls. *Why:* the user's global config is `sandbox_mode=danger-full-access` + `approval_policy=never`; a decision call must never be able to run shell. exec inherits config unless overridden.

---

## 6. RISKS

| # | Risk | Severity | Mitigation |
|---|------|----------|------------|
| R1 | **Per-call token overhead ~16k input tokens** [VERIFIED] across a multi-call loop → cost + latency blow-up | high | Compact state summaries; persist+resume session for prompt caching (`cached_input_tokens` confirmed active); `reasoning_effort=low` for routine decisions, `high` only for strategy/pivot; batch multiple cheap sub-decisions into one call where safe; `--ignore-user-config` to drop AGENTS.md bloat. |
| R2 | **Brain trusted to enforce its own laws.** A model that "passes" the law check is not a guarantee | high | Risk Governor = **deterministic code** (budget/connects/forbidden-category/fit-risk floors). Law-eval call is advisory only. Block + log `risk_event` + pivot; never the sole gate before a REAL Upwork submit. |
| R3 | **Hallucinated/garbage action params before a REAL external action** (enum constrains type, not target validity) | high | Worker validates `target_id` exists in state, artifact passed quality+law eval, budget/connects available, Execute Mode on — *all* in code before `submit_upwork_proposal`/`upload_deliverable`. Capture before/after screenshots + external URL as proof. |
| R4 | **Strict-schema 400s** [VERIFIED] silently kill a turn (open objects / missing `required`) | med | Schema-lint in CI (all objects `additionalProperties:false`; all props `required`; no `params` open maps); keep schemas flat; pre-validate the schema file at worker startup. |
| R5 | **ChatGPT OAuth token expiry / rate limits mid-run** (`oauth_external`; also flagged by the Hermes lane) | med | Pre-flight `codex login status`; catch 401/429; backoff + re-auth path; optional API-key fallback (`codex login --with-api-key`) if billing is authorized; checkpoint the loop to SQLite so a run resumes. |
| R6 | **`--json` event schema is experimental/dotted-v2** and may shift across codex versions | med | Treat the `-o last_message.txt` payload as the contract; treat `--json` stream as best-effort telemetry; **pin the codex version** (currently 0.142.2) and re-verify on upgrade. |
| R7 | **Config inheritance surprise** — global `danger-full-access`/`never` leaks into Pat's exec calls | med | Always pass explicit `-s read-only` (decisions/evals) and `-s workspace-write` only where fulfilment needs files; consider `--ignore-user-config` + a dedicated `CODEX_HOME` for hermetic, reproducible runs. |
| R8 | **Non-determinism breaks rehearsed demos / the done-check** | low–med | Pin `-m` + `reasoning_effort`; keep the DECIDE prompt terse and constraint-heavy (verified it yields the expected pick); snapshot state→decision pairs for replay. |

---

## 7. OPEN QUESTIONS (human only)

1. **Billing/quota:** which OpenAI/ChatGPT account backs the OAuth, and is its rate limit/quota sufficient for a run of dozens of ~16k-token calls? Is an **API-key fallback authorized** (separate billing) for R5?
2. **Model & budget policy:** pin `gpt-5.5` for everything, or a cheaper/faster model for routine DECIDE calls and `gpt-5.5`+high-reasoning only for strategy/pivot? What is the $ ceiling per run?
3. **Session persistence vs privacy:** is it acceptable to persist Codex sessions under `~/.codex` (enables resume + caching, but business/client data touches disk), or must every run be `--ephemeral`?
4. **First real submit:** for the done-check's REAL Upwork proposal/listing, is a one-time human confirm required on run #1, or full-auto from the start? Who owns consequences if a guard-passing proposal is still non-compliant?
5. **Constitution location:** where do the hard laws live — `AGENTS.md` in the run cwd, MCP `base-instructions`/`developer-instructions`, or inline per-call prompt? (Trade-off: token cost vs auditability vs cache-friendliness.)
6. **Standalone vs Hermes-plugin (defer to synthesis):** if Pat ships as a Hermes plugin, the brain becomes Hermes's `openai-codex` provider (Option A) and this `codex exec` path is dev/test-only. The contract is identical either way; only the transport changes. Confirm at synthesis.

---

## Appendix — exact commands used (reproducible)

```bash
# Versions / surfaces
codex --version                       # codex-cli 0.142.2
codex --help ; codex exec --help ; codex exec resume --help ; codex login --help
codex login status                    # "Logged in using ChatGPT"

# App-server protocol schema (Codex-owns-loop transport; Hermes Option B)
codex app-server generate-json-schema --out <dir>   # ~230 typed files incl. thread/turn/item, thread/goal/set

# MCP server tool contract (Codex-as-MCP-tool)
printf '%s\n' '<initialize>' '<notifications/initialized>' '<tools/list>' | codex mcp-server
#   -> tools: codex(prompt,...)->{threadId,content}; codex-reply(threadId,prompt)->{threadId,content}

# The decision round-trip (PRIMARY contract) — verified working
cat state_prompt.txt | codex exec --json --skip-git-repo-check --ephemeral \
  -s read-only -c model_reasoning_effort="low" \
  --output-schema next_action.schema.json -o last_message.txt -
#   -> last_message.txt = strict-validated next_action JSON (picked opp_A, rejected B<$15 and C=forbidden)
#   -> events: thread.started -> turn.started -> item.completed -> turn.completed{usage:16359 in / 122 out}
```
