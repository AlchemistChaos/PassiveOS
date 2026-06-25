# Passive Pat × Hermes-Agent: Plugin Feasibility (Deep Investigation)

**Date:** 2026-06-25
**Question:** Build Passive Pat as a **Hermes plugin**, a **standalone CLI**, or a **hybrid** — and how to wire the **Codex CLI** as the LLM brain.
**Method:** Read the live source in `/Users/chaosalchemist/.hermes/hermes-agent` (the *installed runtime*, origin = `NousResearch/hermes-agent`) and `/Users/chaosalchemist/Github/hermes-agent` (the *contribution clone*, fork = `AlchemistChaos/hermes-agent`). Spec: `/Users/chaosalchemist/Github/PassiveOS/passive_pat_autonomous_gig_goblin.md`. Architecture primer: `/Users/chaosalchemist/Github/hermes-agent-main-architecture-analysis.md`.

> **TL;DR recommendation:** Build Passive Pat as a **standalone project/user Hermes plugin package** (`provides_tools` + `register_hook`), living in **its own repo** (never inside the Nous fork), driven by **Codex via Hermes's native `openai-codex` provider** (`api_mode: codex_responses`, OAuth-external — reuses the login the user already did). This is a **hybrid in spirit**: Hermes is the runtime/agent-loop/browser engine; Passive Pat is a self-contained plugin owning the gig logic; Codex is the brain. Hermes gives us ~80% of the hard infrastructure (headed persistent browser with login reuse, file up/download, tool loop, event hooks, skills) for free.

---

## 1. Hermes Scraping / Browser Capabilities

**Stack.** Python agent framework. Browsing is **not** raw HTTP+parse — it drives a real Chromium via a dedicated CLI engine and supports stealth/anti-detect and cloud backends.

### The engine: `agent-browser` CLI (the crown jewel for Pat)
- `tools/browser_tool.py` (4,005 lines) wraps the **`agent-browser`** npm CLI via `subprocess`. It is a precompiled, per-platform native binary (`node_modules/agent-browser/`, v0.26.0, `bin/agent-browser.js`) described as *"Browser automation CLI for AI agents"*. It uses **Playwright's Chromium / Chrome-for-Testing** under the hood and exposes the page as an **accessibility tree (`ariaSnapshot`)** with element refs (`@e1`, `@e2`) — text-first, LLM-friendly, exactly the "resilient text-first selectors" the spec asks for (spec lines 1354, 1401).
- Backends are pluggable and auto-detected: **local headless/headed Chromium** (default, zero-cost), **Camofox** (anti-detect Firefox via `tools/browser_camofox.py` → local REST server, C++ fingerprint spoofing), **Browserbase** & **Browser Use** (cloud), and **Lightpanda** (fast engine). Selection precedence lives in `agent/browser_registry.py`.

### Capabilities mapped to the agent-browser CLI (`node_modules/agent-browser/README.md`)
| Pat needs | agent-browser command / flag | Hermes tool surface |
|---|---|---|
| Navigate / read page | `open`, `snapshot -i` (aria tree) | `browser_navigate`, `browser_snapshot` (`tools/browser_tool.py:2423,2631`) |
| Fill proposal/gig forms | `fill <sel> <text>`, `type`, `find label "Email" fill ...` | `browser_type`, `browser_click`, `browser_press` (`:2737,2700,2858`) |
| **Download client files** | `--download-path <path>` / `AGENT_BROWSER_DOWNLOAD_PATH`; gateable via `--confirm-actions download` | exposed through the same tool wrapper |
| **Upload deliverables** | `upload <sel> <files>` | covered by the tool wrapper |
| Screenshots (desktop/mobile/full/annotated) | `screenshot [path] --full --annotate` | `browser_vision`, `browser_get_images` (`:3205,3144`) |
| PDF export of report | `pdf <path>` | available |
| **Log in once, reuse session** | `--profile <path>` (full persistent profile: cookies, IndexedDB, SW, cache), `--session-name`, **Chrome profile reuse**, `--auto-connect` + `state save`, `--state <path>` | persistent profile survives across agent tasks — `tools/browser_tool.py:3574` comment: *"profile (and its session cookies) must survive across agent tasks"* |
| Attach to the user's **already-logged-in** real browser | `connect <port>` (CDP) → sets `BROWSER_CDP_URL` (`/browser connect`) | `tools/browser_cdp_tool.py` (raw CDP passthrough escape hatch) + `tools/browser_supervisor.py` (persistent CDP WS) |
| Cookies / storage control | `cookies [set/clear]`, `storage local/session` | via CDP / eval |
| Chained actions | `batch "open ..." "click @e1" "screenshot"` | batched tool calls |
| Native dialogs / iframes / low-level | raw CDP | `browser_cdp`, `tools/browser_dialog_tool.py` |

**Conclusion:** Every hard browser requirement in the Passive Pat spec — persistent headed login reuse, resilient form-filling, real chat read/reply (navigate + snapshot + fill + click on the Fiverr/Upwork inbox DOM), client-file download, deliverable upload, screenshots, PDF — is **already a first-class capability**. There is *zero* browser engineering to do; we only write Fiverr/Upwork-specific page logic.

**Precedent that de-risks Pat:** `plugins/google_meet/` is a bundled `standalone` plugin that joins Google Meet by driving **headed Chrome with a signed-in profile on the user's Mac** (its v3 "remote node host" mode). This proves the exact pattern Pat needs — a plugin orchestrating a logged-in headed browser — is already shipped and supported.

---

## 2. Plugin / Extension System

This is the most important finding. Hermes has a **documented, multi-surface plugin API** (`hermes_cli/plugins.py`, 2,093 lines; guide at `website/docs/guides/build-a-hermes-plugin.md`).

### How a plugin is structured
```
<plugin>/
├── plugin.yaml      # manifest: name, kind, provides_tools, provides_hooks, requires_env
├── __init__.py      # def register(ctx): ...   (called once at startup)
├── schemas.py       # JSON tool schemas the LLM sees
└── tools.py         # handlers: def handler(args: dict, **kwargs) -> str (JSON)
```

### `PluginContext` (the `ctx` facade) — registration methods (`hermes_cli/plugins.py:315`)
- **`register_tool(name, toolset, schema, handler, check_fn=, override=)`** — adds tools the model can call. `check_fn` hides a tool when unavailable. **`override=True`** lets a plugin *replace a built-in tool* — the docs explicitly cite *"swap the default browser tool for a headed-Chrome CDP backend"* (guide §"Overriding a built-in tool", lines 552–573).
- **`register_hook(hook_name, callback)`** — lifecycle hooks: `pre_tool_call` (can **block** a tool via shell-hook JSON), `post_tool_call`, **`pre_llm_call`** (inject context into the turn — RAG/guardrail mechanism), `post_llm_call`, `on_session_start/end`, plus **approval lifecycle hooks** (`plugins.py:156`) and `kanban_*` hooks.
- **`register_command` / `register_cli_command`** — in-session `/slash` commands and `hermes <plugin>` CLI subcommands.
- **`register_skill(name, SKILL.md)`** — bundle skills (namespaced, e.g. `passive-pat:upwork-proposal`).
- **`dispatch_tool(name, args)`** — call any other tool (built-in or plugin) through the full approval/redaction/budget pipeline — usable from hooks and slash commands.
- Specialized registries also exist: `register_model_provider` (via `providers.register_provider`), `register_platform`, `register_memory_provider`, `register_browser_provider`, `register_image_gen_provider`, `register_context_engine`.

### Manifest `kind` values observed
`standalone` (own tools/hooks), `backend` (provides a provider), `model-provider`, `platform`. Pat = `standalone` with `provides_tools` + `provides_hooks`. Reference tool-providing plugins: `plugins/spotify/plugin.yaml` (7 tools), `plugins/google_meet/plugin.yaml` (5 tools + `on_session_end`).

### **Plugin discovery sources (decisive for repo-safety)** — `hermes_cli/plugins.py:1–30`
1. **Bundled** — `<repo>/plugins/` (would require touching the Nous fork — avoid)
2. **User** — `~/.hermes/plugins/<name>/`
3. **Project** — `./.hermes/plugins/<name>/` (opt-in via `HERMES_ENABLE_PROJECT_PLUGINS`)
4. **Pip** — entry-point group `hermes_agent.plugins` (`pip install hermes-plugin-passive-pat`)

**Passive Pat can therefore live entirely outside NousResearch's codebase** as a user/project/pip plugin. No fork, no PR, no merge-conflict exposure.

---

## 3. Codex Wiring Options (Codex-as-Brain)

Hermes already treats **Codex CLI as a first-class LLM provider**. The user's `codex-cli 0.142.2` is well above the tested floor (`MIN_CODEX_VERSION = (0,125,0)`, `agent/transports/codex_app_server.py:29`). Two runtimes:

### Option A — `codex_responses` (Hermes owns the loop; Codex is the reasoning engine) ✅ recommended
- Provider profile: `plugins/model-providers/openai-codex/__init__.py`
  ```python
  ProviderProfile(name="openai-codex", aliases=("codex","openai_codex"),
      api_mode="codex_responses", env_vars=(),  # no API key
      base_url="https://chatgpt.com/backend-api/codex", auth_type="oauth_external")
  ```
- Auth reuses the **ChatGPT/Codex OAuth** the user already completed — `hermes auth add openai-codex` stores it in `~/.hermes/auth.json` (codex skill SKILL.md notes a CLI OAuth session may also live at `~/.codex/auth.json`; a missing `OPENAI_API_KEY` is *not* proof of missing auth).
- Format/normalization handled by `agent/codex_responses_adapter.py` (1,336 lines) + `agent/codex_runtime.py:run_codex_stream`.
- **Why this fits Pat:** Hermes runs the tool-calling loop, so **Pat's plugin tools and the Risk-Governor `pre_tool_call` hook are fully in force**. Codex just reasons and emits tool calls. Set `model.provider: openai-codex` in `~/.hermes/config.yaml`.

### Option B — `codex_app_server` (Codex owns the loop; Hermes tools exposed via MCP)
- `agent/transports/codex_app_server.py` spawns **`codex app-server`** (newline-delimited JSON-RPC 2.0 over stdio: `initialize` → `thread/start` → `turn/start` → stream `item/*` → `turn/completed`). Gated by `model.openai_runtime == "codex_app_server"`; reuses `CODEX_HOME` (the user's `~/.codex`).
- Hermes exposes a **curated subset of its tools to Codex via a stdio MCP server** (`agent/transports/hermes_tools_mcp_server.py`) registered in `~/.codex/config.toml [mcp_servers.hermes-tools]` — includes `web_search`, `browser_navigate/_click/_type/_snapshot/...`, `vision_analyze`, `image_generate`, skills, kanban. Switching runtime auto-migrates MCP config (`hermes_cli/codex_runtime_switch.py:196`).
- **Caveat for Pat:** in this mode Codex builds its own tool list; Pat's custom plugin tools would have to be added to the exposed MCP set, and `EXPOSED_TOOLS` *excludes* loop-stateful tools (`delegate_task`, `memory`, `session_search`). More plumbing, less control over the law guard. Use only if we specifically want Codex's native shell/apply_patch loop.

**Constraint to note:** the codex skill warns the standalone Codex CLI "refuses to run outside a git repository" and is interactive (`pty=true`) — relevant only if we shell out to `codex exec` directly; the provider/app-server paths above avoid that.

---

## 4. Fit Gap Analysis (Have / Missing)

### Have for free (from Hermes)
| Pat requirement | Hermes provides |
|---|---|
| Persistent **logged-in headed browser** on Fiverr/Upwork | `agent-browser --profile` + `/browser connect` CDP attach; google_meet precedent |
| Resilient scraping of cards/jobs | aria-tree snapshots + find-by-label/role/text |
| Form-filling for proposals/gigs | `fill`/`type`/`click` tools |
| **Read/reply in chat threads** | navigate + snapshot inbox DOM + fill/click (same primitives) |
| **Download client files / upload deliverables** | `--download-path`, `upload <sel> <files>` |
| Screenshots + PDF reports (fulfilment artifacts) | `screenshot --full/--annotate`, `pdf` |
| Agent loop, iteration budget, parallel tool batching | `run_agent.py` (`IterationBudget`, `_PARALLEL_SAFE_TOOLS`), `agent/conversation_loop.py`, `agent/tool_executor.py` |
| **Event log** | SQLite session DB + FTS5 (`hermes_state.py`); `post_tool_call` hook can append to Pat's own ledger |
| **Autonomy/law guard** | `pre_tool_call` hook (blocking) + approval-lifecycle hooks + shell hooks with `pre_tool_call` JSON blocking + `--confirm-actions eval,download` browser gate + `tools/tool_guardrails.py`, `tools/url_safety.py`, `tools/website_policy.py` |
| Codex as brain | native `openai-codex` provider (§3) |
| Memory of strategies/outcomes | built-in memory + `register_memory_provider` |
| Read/Execute mode bound | model the toggle as plugin config that flips which tools pass `check_fn` / which actions the `pre_tool_call` guard allows |

### Missing / to build (the actual Passive Pat work)
1. **Domain tools** — `fiverr_scan`, `upwork_scan`, `extract_opportunity`, `score_opportunity`, `draft_proposal`, `submit_upwork_proposal`, `create_fiverr_gig`, `send_custom_offer`, `read_thread`, `reply_thread`, `record_order`, `fulfill_track`, `write_board_report`. These are thin orchestrations over existing `browser_*` tools.
2. **Opportunity scoring + the four offer tracks** — pure business logic (spec §Opportunity Scoring, weights).
3. **Risk Governor** — implement the autonomy laws as a `pre_tool_call` hook that inspects the action + budget/connects ledger and blocks/pivots; log `risk_events`.
4. **Business state / ledger DB** — Pat's own SQLite (`opportunities`, `offers`, `orders`, `commerce_events`, `risk_events`, `board_reports`) — Pat owns this; Hermes's session DB is for conversation, not business state.
5. **Application-queue + cockpit UI** — Hermes is headless/CLI/gateway; it has **no dashboard for Pat's business board**. The spec's Next.js cockpit (live feed, opportunity/product cards, board report) must be built separately and read Pat's SQLite/event log. This is the single biggest "Hermes does not give you this" gap.
6. **Fiverr/Upwork selector packs + login-pause UX** — the `Needs login` pause/resume flow and per-platform DOM logic.

---

## 5. Recommendation

**Build Passive Pat as a standalone Hermes plugin package in its own repository, brained by Codex via the `openai-codex` provider, with a thin separate Next.js cockpit reading Pat's own SQLite. (Hybrid posture: Hermes = runtime + browser + loop; Pat = plugin; Codex = brain; cockpit = separate app.)**

### Why plugin over standalone-CLI
- A from-scratch standalone CLI would reimplement the persistent headed browser with login reuse, stealth, file up/download, the tool-calling loop, hooks, and Codex integration — all of which Hermes already ships and battle-tests. That is months of the hardest, most brittle work (anti-detect browsing) discarded.
- The plugin API is explicitly designed for this: `provides_tools` + `pre_tool_call` guard + `register_skill` + `override=True` browser swap. The google_meet plugin is a working precedent for a logged-in-headed-browser plugin.

### Why not build *inside* the Nous repo (repo-safety, §addresses Q4)
- `~/.hermes/hermes-agent` → `origin = NousResearch/hermes-agent`; `~/Github/hermes-agent` → `fork = AlchemistChaos/...`, `origin = NousResearch`. The `contributing-to-hermes-agent` skill (`~/.claude/skills/contributing-to-hermes-agent/SKILL.md`) mandates a **fork-based PR workflow** and "never commit personal config." Putting a commercial, account-driving gig operator into bundled `plugins/` would (a) entangle proprietary business logic with an upstream PR process, (b) risk leaking accounts/keys into a public fork, and (c) create perpetual merge conflicts on every upstream pull.
- **Plugin discovery sources 2–4 (user/project/pip)** let Pat load into the *running* Hermes (`~/.hermes/hermes-agent`) with zero edits to Nous's tree. Ship Pat as `~/.hermes/plugins/passive-pat/` during dev, then a pip package (`hermes_agent.plugins` entry point) for distribution.

### Fastest viable path
1. `hermes auth add openai-codex` (reuse existing Codex login); set `model.provider: openai-codex` in `~/.hermes/config.yaml`. Verify a one-shot turn runs through Codex.
2. Scaffold `~/.hermes/plugins/passive-pat/` (`plugin.yaml` with `provides_tools` + `provides_hooks`, `__init__.py:register(ctx)`, `schemas.py`, `tools.py`). Smoke-test with one trivial tool (`/plugins` shows it).
3. Configure the persistent browser profile (`AGENT_BROWSER_PROFILE=./data/browser-profile`), open Fiverr/Upwork headed, log in once. Implement `fiverr_scan`/`upwork_scan` as thin wrappers over `dispatch_tool("browser_navigate"/"browser_snapshot", ...)`; emit opportunity cards to Pat's SQLite.
4. Add the Risk Governor `pre_tool_call` hook (budget/law/connects checks) and the Read/Execute gate; log every external action.
5. Add fulfilment (`browser_navigate` + `screenshot --full` + `pdf`) for the Landing-Page-Roast track.
6. Build the Next.js cockpit as a separate app reading Pat's event log / ledger (this is independent of Hermes and can proceed in parallel).

### Risks
- **ToS / account safety.** Automating Fiverr/Upwork logins and proposal submission can violate platform rules and risk bans (the spec's own laws forbid breaking platform rules). Use Camofox/stealth, conservative rate limits, headed real-session reuse, and keep Execute Mode behind the Risk Governor. This risk is identical for plugin or standalone — Hermes doesn't change it, but its `--confirm-actions` and `pre_tool_call` blocking make bounding it easier.
- **DOM drift.** Fiverr/Upwork markup changes break selectors; mitigate with aria-tree + find-by-label/text (already the engine's default) over brittle CSS.
- **Codex Responses runtime maturity / OAuth refresh.** `oauth_external` tokens can expire mid-run; have a re-auth path and fall back to `api_key` if needed.
- **No business dashboard in Hermes.** The cockpit is net-new; budget for it.
- **`override=True` / app-server runtime are advanced surfaces** — prefer Option A (`codex_responses`) so Pat's hooks stay authoritative; treat app-server as optional.

---

## Key file references
- Browser engine wrapper: `/Users/chaosalchemist/.hermes/hermes-agent/tools/browser_tool.py`
- Stealth backend: `/Users/chaosalchemist/.hermes/hermes-agent/tools/browser_camofox.py`
- Raw CDP escape hatch: `/Users/chaosalchemist/.hermes/hermes-agent/tools/browser_cdp_tool.py`
- Browser provider ABC/registry: `agent/browser_provider.py`, `agent/browser_registry.py`
- agent-browser CLI + capabilities: `node_modules/agent-browser/README.md` (v0.26.0)
- Plugin loader / `PluginContext`: `/Users/chaosalchemist/.hermes/hermes-agent/hermes_cli/plugins.py`
- Plugin authoring guide: `/Users/chaosalchemist/.hermes/hermes-agent/website/docs/guides/build-a-hermes-plugin.md`
- Tool-providing plugin precedents: `plugins/spotify/`, `plugins/google_meet/`
- Codex provider profile: `plugins/model-providers/openai-codex/__init__.py`
- Codex runtimes: `agent/codex_runtime.py`, `agent/codex_responses_adapter.py`, `agent/transports/codex_app_server.py`, `agent/transports/hermes_tools_mcp_server.py`, `hermes_cli/codex_runtime_switch.py`
- Agent loop: `agent/conversation_loop.py`, `agent/tool_executor.py`, `run_agent.py` (`IterationBudget`)
- Guardrails: `tools/tool_guardrails.py`, `tools/url_safety.py`, `tools/website_policy.py`
- Repo-safety: `~/.claude/skills/contributing-to-hermes-agent/SKILL.md`
