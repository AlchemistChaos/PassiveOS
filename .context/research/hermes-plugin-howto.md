# How to Build a Hermes Plugin (for "Passive Pat")

Read from real source in `/Users/chaosalchemist/Github/hermes-agent` and the worked
example `/Users/chaosalchemist/Github/hermes-health-apollo`. Every claim below is
backed by a file path + line range. Nothing here is speculative.

Primary source of truth: `/Users/chaosalchemist/Github/hermes-agent/hermes_cli/plugins.py`
(2094 lines). The module docstring (lines 1-32) is the canonical spec.

---

## 0. TL;DR contract

A Hermes plugin is **a directory with two files**: a `plugin.yaml` manifest and an
`__init__.py` exposing `def register(ctx): ...`. Hermes discovers it, imports the
module, and calls `register(ctx)` once, handing you a `PluginContext`. Inside
`register()` you call `ctx.register_tool(...)`, `ctx.register_hook("pre_tool_call", fn)`,
`ctx.register_skill(...)`, `ctx.register_command(...)`, etc. That's the whole surface.

- Drop it in `~/.hermes/plugins/passive-pat/`, run `hermes plugins enable passive-pat`,
  restart. `hermes plugins list` confirms it loaded.
- A `pre_tool_call` hook **can block** any tool call by returning
  `{"action": "block", "message": "..."}` — this is your Risk-Governor / autonomy-law guard.
- The reasoning brain (Codex) is selected by **config** (`model.provider: openai-codex`),
  independent of your plugin. Your tools + guard stay authoritative regardless of the brain.
- There is no per-plugin data-dir API; the convention (proven by apollo) is to write a
  SQLite DB and/or append-only log under `get_hermes_home()` (i.e. `~/.hermes/...`).

---

## 1. Discovery & loading — where Hermes looks and how it imports

Source: `hermes_cli/plugins.py`, docstring lines 5-17 and
`_discover_and_load_inner()` lines 1207-1356.

Four sources, scanned in order; **later sources override earlier ones on key collision**:

1. **Bundled** — `<repo>/plugins/<name>/` (shipped with hermes-agent).
   `get_bundled_plugins_dir()` lines 55-65 (honours `HERMES_BUNDLED_PLUGINS`).
   `memory/`, `context_engine/`, `platforms/`, `model-providers/` are skipped at top level
   (lines 1226-1230) — they have their own discovery.
2. **User** — `get_hermes_home() / "plugins"` i.e. `~/.hermes/plugins/<name>/` (lines 1240-1244).
3. **Project** — `./.hermes/plugins/<name>/`, **only if** `HERMES_ENABLE_PROJECT_PLUGINS=1`
   (lines 1247-1256).
4. **Pip / entry-point** — packages exposing the `hermes_agent.plugins` entry-point group
   (`ENTRY_POINTS_GROUP = "hermes_agent.plugins"`, line 197; `_scan_entry_points()` lines 1537-1561).

A directory plugin **must** contain `plugin.yaml` (or `.yml`) **and** `__init__.py` with a
`register()` function (docstring lines 19-21; `_load_directory_module` lines 1645-1681
raises `FileNotFoundError` if no `__init__.py`).

Directory layouts (`_scan_directory_level` lines 1386-1440):
- **Flat**: `plugins/passive-pat/plugin.yaml` → key `passive-pat`.
- **Category** (depth 2): `plugins/image_gen/openai/plugin.yaml` → key `image_gen/openai`.
  Depth capped at 2.

Import mechanism (`_load_directory_module` lines 1645-1681): the dir is imported as a
submodule of a synthetic namespace package `hermes_plugins.<slug>` where
`slug = key.replace("/", "__").replace("-", "_")`. So `passive-pat` imports as
`hermes_plugins.passive_pat`. **Inside your package use relative imports**
(`from . import tools`) or absolute `from hermes_plugins.passive_pat import ...` — bare
`import tools` will not resolve. (google_meet uses absolute `from plugins.google_meet import ...`
because it is *bundled* under the repo `plugins/` package; a user plugin should use `from . import`.)

`register(ctx)` is called at lines 1583-1604:
```python
register_fn = getattr(module, "register", None)
...
ctx = PluginContext(manifest, self)
register_fn(ctx)
```
Each plugin's `register()` is wrapped in try/except (lines 1636-1641) — a crashing plugin
is logged and skipped, it never takes down the agent.

**Debugging discovery**: `HERMES_PLUGINS_DEBUG=1` tees verbose discovery logs to stderr
(lines 89-122). `HERMES_SAFE_MODE=1` skips plugin discovery entirely (lines 1178-1181).

`discover_plugins()` is called from the CLI, gateway, oneshot, and the tool/skill/browser
subsystems (grep hits: `cli.py`, `hermes_cli/gateway.py`, `hermes_cli/oneshot.py`,
`model_tools.py`, `tools/skills_tool.py`, …) — discovery is lazy + idempotent, guarded by
`self._discovered` (lines 1165-1205).

---

## 2. The manifest (`plugin.yaml`)

Parsed into `PluginManifest` (dataclass lines 260-294; parser `_parse_manifest` lines 1442-1526).
Fields read from YAML: `name`, `version`, `description`, `author`, `requires_env`,
`provides_tools`, `provides_hooks`, `kind`.

`kind` ∈ `{standalone, backend, exclusive, platform, model-provider}`
(`_VALID_PLUGIN_KINDS` line 257). Unknown/missing → `standalone`. Semantics (lines 273-288):
- **standalone** (default): own tools/hooks; **opt-in via `plugins.enabled`**. ← Passive Pat is this.
- **backend**: pluggable backend for a core tool (image_gen, tts). Bundled ones auto-load.
- **exclusive**: single-active-provider category (memory). Activated via `<category>.provider`.
- **platform**: gateway messaging adapter (IRC, etc.). Bundled ones auto-load.
- **model-provider**: provider profile; loaded by `providers/` discovery, NOT by PluginManager
  (lines 1308-1315). See §6.

Real apollo manifest — `/Users/chaosalchemist/Github/hermes-health-apollo/plugin.yaml`:
```yaml
name: health-data
version: 0.1.0
kind: standalone
description: Local health and daily-context data store for Hermes.
provides_tools:
  - health_query
  - health_sync
  - ...
```
google_meet manifest also declares `hooks:` and `platforms:` keys for documentation
(`plugins/google_meet/plugin.yaml` lines 6-16). `provides_tools`/`provides_hooks` are
**informational** — actual registration happens in `register()`, not from the manifest.

---

## 3. Enabling a plugin (config.yaml)

Standalone + user-installed + entry-point plugins are **opt-in** (lines 1330-1348). Config
lives in `~/.hermes/config.yaml` under a `plugins:` block:
```yaml
plugins:
  enabled:
    - passive-pat        # allow-list; only names here load
  disabled:
    - some-other-plugin  # deny-list; always wins even if also in enabled
```
- `_get_enabled_plugins()` lines 223-250: `enabled` is an allow-list. Missing key → nothing
  loads (opt-in default). Matching is on the path-derived **key** or the legacy bare **name**
  (lines 1333-1336).
- `_get_disabled_plugins()` lines 207-220: explicit deny always wins (lines 1280-1285).

CLI verbs (`hermes_cli/plugins_cmd.py`): `hermes plugins enable <name>` / `disable` / `list`
/ `install` / `remove` write the config sets (`_save_enabled_set` etc. lines ~614-717).
After enabling, **restart Hermes** (apollo README line ~118: "Restart Hermes after enabling").

---

## 4. Registering capabilities — `PluginContext`

`PluginContext` is defined lines 315-1127. The methods you will use for Passive Pat:

### 4.1 `register_tool` (lines 367-405)
```python
def register_tool(self, name, toolset, schema, handler,
                  check_fn=None, requires_env=None, is_async=False,
                  description="", emoji="", override=False) -> None
```
- `name`: tool name the model calls (e.g. `pat_submit_proposal`).
- `toolset`: grouping label (e.g. `"passive_pat"`) — surfaces in the `hermes tools` TUI.
- `schema`: a JSON-schema dict for the arguments. **Two accepted shapes** (the registry
  tolerates both, observed in the two examples):
  - *bare params schema* — apollo passes `{"type":"object","properties":{...},"additionalProperties":False}`
    plus a separate `description=` (see `__init__.py` lines 75-85).
  - *full tool schema* — google_meet passes `{"name":..., "description":..., "parameters":{...}}`
    (`plugins/google_meet/tools.py` lines 78-143).
- `handler`: the callable. **Called as `handler(args: dict, **kwargs)`** and **must return a
  string** (the JSON result handed back to the model). google_meet handlers do
  `return json.dumps({"success": bool, ...})` (`tools.py` lines 236-278). apollo wraps every
  handler with `_json_tool_handler` so non-str returns get `json.dumps`'d (`__init__.py`
  lines 204-211). Extra kwargs your handler may receive include `task_id`, `session_id`,
  `parent_agent`, etc. — accept `**kwargs` and ignore what you don't need.
- `check_fn`: optional `() -> bool` gate run before the tool is offered (google_meet uses it
  to check Playwright is installed, `tools.py` lines 26-45).
- `override=True`: replace a built-in tool of the same name (e.g. swap `browser_navigate`).

Registration delegates to `tools.registry.registry.register(...)` (lines 387-400) so plugin
tools sit alongside built-ins. The plugin's tool names are tracked in
`_plugin_tool_names` for introspection (`hermes plugins list`, `hermes tools`).

google_meet's clean registration loop (`plugins/google_meet/__init__.py` lines 82-90):
```python
for name, schema, handler, emoji in _TOOLS:
    ctx.register_tool(name=name, toolset="google_meet", schema=schema,
                      handler=handler, check_fn=check_meet_requirements, emoji=emoji)
```

### 4.2 `register_hook("pre_tool_call", fn)` — the Risk-Governor guard (lines 1044-1059)
```python
def register_hook(self, hook_name, callback) -> None
```
Valid hooks: `VALID_HOOKS` set, lines 128-195. The ones that matter for Pat:
`pre_tool_call`, `post_tool_call`, `transform_tool_result`, `on_session_start/end`,
`pre_gateway_dispatch` (can skip/rewrite inbound messages), `kanban_task_*`.

**What the `pre_tool_call` callback receives** — kwargs assembled in
`get_pre_tool_call_block_message()` lines 1933-1943 (called from `model_tools.py` line 1060):
```python
fn(tool_name=..., args={...}, task_id="", session_id="",
   tool_call_id="", turn_id="", api_request_id="",
   middleware_trace=[...], telemetry_schema_version=...)
```
Always declare it as `def guard(**kwargs):` and pull what you need.

**How to BLOCK a tool call** (this is the autonomy-law enforcement point) —
`get_pre_tool_call_block_message()` lines 1907-1954:
```python
# Return this from your callback to veto the call:
{"action": "block", "message": "Reason the tool was blocked"}
```
The **first** valid block directive wins (lines 1945-1954). Anything else (e.g. `None`)
is treated as observe/allow. Enforcement happens in `model_tools.py` lines 1056-1089:
when a block is returned, the tool is **never executed** — the model instead receives
`{"error": <your message>}` and a `post_tool_call` hook fires with `status="blocked"`.
Confirmed by tests: `tests/hermes_cli/test_plugins.py` lines 825 / 840.

> **Important nuance for the Governor**: `pre_tool_call` can **veto** but **cannot mutate**
> the tool args from this hook. If you need to *rewrite* a tool call's arguments (e.g. cap a
> bid amount instead of rejecting it), use **request middleware**: `ctx.register_middleware`
> (lines 1063-1080) for kind `"tool_request"`, whose payload is applied in `model_tools.py`
> lines 1030-1038 (`_tool_request_mw.payload`). Block = hook; modify = middleware.

Hooks are isolated per-callback (`invoke_hook` lines 1705-1740) — one throwing plugin
can't break the loop. `invoke_hook` returns the list of non-None results.

### 4.3 `register_skill(name, path, description="")` (lines 1084-1127)
Ships prompt/workflow guidance as a directory containing `SKILL.md`.
```python
ctx.register_skill("pat-operator", Path(__file__).parent / "skills" / "pat-operator")
```
- Becomes resolvable as `'<plugin_name>:<name>'` (e.g. `passive-pat:pat-operator`) via
  `skill_view()`.
- **Not** auto-listed in the system prompt's `<available_skills>` — it's an explicit/opt-in
  load (docstring lines 1090-1097). `name` must match `[a-zA-Z0-9_-]+` and not contain `:`;
  `path` must exist or it raises.
- apollo example: `__init__.py` lines 161-162 register `health-coach` and `health-visuals`
  pointing at `skills/<name>/` dirs each holding a `SKILL.md`
  (real files: `health_data_assets/skills/health-coach/SKILL.md`).

### 4.4 Other registration methods on `PluginContext` (for reference)
- `register_command(name, handler, description, args_hint)` lines 462-514 — in-session slash
  command `/pat`. Handler `fn(raw_args: str) -> str|None` (sync or async).
- `register_cli_command(name, help, setup_fn, handler_fn, description)` lines 437-458 —
  terminal subcommand `hermes pat ...` (argparse). google_meet uses this for `hermes meet`.
- `dispatch_tool(tool_name, args, **kwargs)` lines 518-545 — call another registered tool
  (e.g. `delegate_task`, or the bundled `agent-browser` tools) from your own code, with
  parent-agent context wired automatically.
- `inject_message(content, role)` lines 409-433 — push a message into the live conversation
  (CLI mode only; no-op in gateway).
- `ctx.llm` property lines 326-341 — **host-owned LLM facade**: run chat/structured
  completions against the *user's active model + auth* without your own API keys
  (`agent.plugin_llm.PluginLlm`). Useful if Pat wants its own reasoning sub-calls;
  gated by `plugins.entries.<plugin_id>.llm.*`.
- `ctx.profile_name` lines 345-363 — active profile (`"default"` / profile id). Use for
  profile-scoped state.
- Provider-registration helpers (`register_browser_provider`, `register_web_search_provider`,
  `register_image_gen_provider`, `register_tts_provider`, …) lines 581-813 — only needed if
  you're shipping a *backend*; Pat doesn't need these.

---

## 5. The apollo verdict — IS it a plugin? YES.

`/Users/chaosalchemist/Github/hermes-health-apollo` is a **bona-fide Hermes plugin**, packaged
two ways at once (a pip package *and* a drop-in dir):

Evidence:
- `plugin.yaml` with `kind: standalone` + `provides_tools` (the manifest contract from §2).
- `__init__.py` exposes `def register(ctx)` (lines 67-162) calling `ctx.register_tool`,
  `ctx.register_command`, `ctx.register_cli_command`, `ctx.register_skill`.
- `pyproject.toml` declares the pip entry point (lines 29-30):
  ```toml
  [project.entry-points."hermes_agent.plugins"]
  health-data = "health_data_entry"
  ```
  and depends on `hermes-agent>=0.1,<1` (line 16). `py-modules` lists every flat module
  (lines 32-52); skills/assets are shipped as `package-data` under `health_data_assets`
  (lines 53-67).
- A dedicated entry module `health_data_entry.py` whose `register(ctx)` works **both**
  installed-as-package and as a copied dir (lines 72-191) — it locates sibling modules via
  `importlib` and resolves the skill dir from either `skills/<name>/` or the
  `health_data_assets` package (`_skill_dir` lines 194-200). This dual-mode pattern is worth
  copying for Pat if you want pip + drop-in parity.

What we learn from apollo (directly transferable to Pat):
1. **State pattern** — apollo never asks Hermes for a data dir. `store.py` defines
   `hermes_home()` (lines 20-25, via `hermes_cli.utils.get_hermes_home` with an env fallback)
   and `database_path() -> hermes_home() / "health.db"` (lines 28-29). Everything is SQLite
   under `~/.hermes/`.
2. **DB hygiene** — `initialize()` (lines 40-47) creates the dir, sets WAL
   (`PRAGMA journal_mode=WAL`, lines 50-55), chmods files `0o600` (lines 58-72), and runs a
   `schema_version`-gated migration (`_migrate` lines 117-662, `SCHEMA_VERSION = 8`).
3. **Concurrency** — `sync_guard()` (lines 715-761) uses `BEGIN IMMEDIATE` + a `sync_state`
   table row to enforce single-writer; the same trick prevents two Pat workers double-acting.
4. **Tool handlers are thin** — each handler is a one-line lambda forwarding to a module
   function and JSON-encoding the result (`__init__.py` lines 75-158). Keep business logic
   out of `register()`.
5. **Dev install** — `make install-local` runs `scripts/install_local.py` which copies the
   git-visible files into the active profile as `~/.hermes/plugins/health-data` (README
   lines 80-104, 434). For pip users: `pip install hermes-health-data && hermes plugins enable health-data`.

apollo registers **no `pre_tool_call` hook** (grep confirms only `register_command` /
`register_skill` / `register_tool`), so for the Governor guard the canonical reference is the
core enforcement in `plugins.py` + `model_tools.py`, not apollo.

---

## 6. Brain wiring — making Codex the reasoning engine

Model-provider plugins are a **separate kind**, loaded by `providers/__init__.py`, NOT by the
PluginManager (`plugins.py` lines 1308-1315 explicitly skip `kind: model-provider`).

The Codex provider — `/Users/chaosalchemist/Github/hermes-agent/plugins/model-providers/openai-codex/__init__.py`
(whole file, 16 lines):
```python
from providers import register_provider
from providers.base import ProviderProfile

openai_codex = ProviderProfile(
    name="openai-codex",
    aliases=("codex", "openai_codex"),
    api_mode="codex_responses",
    env_vars=(),                                   # OAuth external — no API key
    base_url="https://chatgpt.com/backend-api/codex",
    auth_type="oauth_external",
)
register_provider(openai_codex)
```
Its `plugin.yaml`: `name: openai-codex-provider`, `kind: model-provider`.

Discovery (`providers/__init__.py` lines 140-191): the first call to
`get_provider_profile()` / `list_providers()` imports every dir under
`plugins/model-providers/` and `$HERMES_HOME/plugins/model-providers/`, each calling
`register_provider()` at import (last-writer-wins, so a user dir overrides bundled).

**Selecting Codex as the brain** is pure config, not code (`cli-config.yaml.example`
lines 8-42):
```yaml
model:
  default: "gpt-5-codex"      # or whatever Codex model id
  provider: "openai-codex"     # <- selects the Codex ProviderProfile
```
Auth is OAuth-external (`auth_type: "oauth_external"`, `env_vars=()`): run `hermes auth`
(config comment line 19: `"openai-codex" - OpenAI Codex (requires: hermes auth)`).
Can also be a one-shot `--provider openai-codex`.

**Why Pat's tools + guard stay authoritative:** the provider only swaps *which model does the
reasoning*. Tool dispatch and the `pre_tool_call` block check live in the registry/hook layer
(`model_tools.py` lines 1056-1089), which runs on **every** tool call regardless of provider.
So: Pat = a `standalone` plugin that registers tools + a `pre_tool_call` Governor; Codex is
chosen via `model.provider`. The two are orthogonal. Pat does **not** ship a model-provider.

---

## 7. State / persistence for Passive Pat

There is no per-plugin data-dir API. Follow apollo's proven convention:

- Anchor everything at `get_hermes_home()` (canonical import used by core:
  `from hermes_constants import get_hermes_home`, `plugins.py` line 49; apollo uses the
  `hermes_cli.utils` alias). It returns the active profile home (respects `HERMES_HOME` and
  `hermes -p <profile>`), so state is automatically profile-scoped.
- Give Pat its own subdir: `get_hermes_home() / "passive-pat"`. Put inside it:
  - `pat.db` — SQLite (WAL, `0o600`, `schema_version`-gated migrations — copy apollo `store.py`).
  - `events.log` — append-only JSONL event log (one JSON object per line; never rewrite). For
    durability + queryability you can *also* mirror events into a SQLite `events` table with an
    autoincrement id and an append-only discipline (no UPDATE/DELETE).
- Use `BEGIN IMMEDIATE` + a state-row lock (apollo `sync_guard` lines 715-761) if multiple Pat
  workers/sessions can run concurrently.
- `ctx.profile_name` is available if you want to namespace further.

---

## 8. Loading & testing — exact commands

```bash
# 1. Place the plugin (drop-in / dev path — no pip needed):
mkdir -p ~/.hermes/plugins/passive-pat
cp -r passive-pat/* ~/.hermes/plugins/passive-pat/      # plugin.yaml + __init__.py + modules

# 2. Enable it (writes plugins.enabled in ~/.hermes/config.yaml):
hermes plugins enable passive-pat

# 3. Confirm discovery + that tools/hooks registered:
hermes plugins list           # shows: name, enabled, #tools, #hooks, error (if any)

# 4. Verbose discovery if something doesn't show up:
HERMES_PLUGINS_DEBUG=1 hermes plugins list 2>&1 | grep -i passive

# 5. Confirm the tool is live to the model:
hermes tools                  # plugin toolsets appear with a 🔌 prefix
hermes chat                   # then ask the agent to call pat_submit_proposal

# Troubleshooting: disable ALL plugins to isolate a problem:
HERMES_SAFE_MODE=1 hermes chat
```
(Project-scoped alternative: put it in `./.hermes/plugins/passive-pat/` and run with
`HERMES_ENABLE_PROJECT_PLUGINS=1`.)
(Pip alternative: ship a `pyproject.toml` with the `hermes_agent.plugins` entry point like
apollo, `pip install -e .`, then `hermes plugins enable passive-pat`.)

---

## 9. Copy-pasteable scaffold — `passive-pat`

### Directory layout
```
passive-pat/
├── plugin.yaml                 # manifest
├── __init__.py                 # register(ctx)  <- the entry point Hermes calls
├── tools.py                    # tool schemas + handlers
├── guard.py                    # pre_tool_call Risk-Governor hook
├── store.py                    # SQLite + append-only event log under get_hermes_home()
└── skills/
    └── pat-operator/
        └── SKILL.md            # workflow/prompt guidance, loaded as passive-pat:pat-operator
```
(Optional, for pip distribution, add a `pyproject.toml` with the
`[project.entry-points."hermes_agent.plugins"]` block from §5 — not required for drop-in.)

### `plugin.yaml`
```yaml
name: passive-pat
version: 0.1.0
kind: standalone
author: PassiveOS
description: Autonomous Upwork/Fiverr gig operator with a Risk-Governor autonomy guard.
provides_tools:
  - pat_submit_proposal
provides_hooks:
  - pre_tool_call
```

### `__init__.py`  (the minimal entry file — registers ONE tool + ONE guard hook)
```python
"""passive-pat — autonomous gig operator plugin for Hermes.

Hermes imports this as ``hermes_plugins.passive_pat`` and calls ``register(ctx)`` once.
Use relative imports for sibling modules.
"""
from __future__ import annotations

import logging
from pathlib import Path

from . import store
from .guard import risk_governor
from .tools import PAT_SUBMIT_PROPOSAL_SCHEMA, handle_submit_proposal

logger = logging.getLogger(__name__)


def register(ctx) -> None:
    """Called once by the Hermes plugin loader when passive-pat is enabled."""
    # Make sure our state dir + DB exist before any tool runs.
    store.initialize()

    # --- one tool -----------------------------------------------------------
    ctx.register_tool(
        name="pat_submit_proposal",
        toolset="passive_pat",
        schema=PAT_SUBMIT_PROPOSAL_SCHEMA,        # full tool schema (name/description/parameters)
        handler=handle_submit_proposal,            # handler(args: dict, **kw) -> JSON str
        emoji="📝",
        description="Submit a proposal/bid to a gig marketplace job.",
    )

    # --- one pre_tool_call guard (Risk-Governor / autonomy law) -------------
    ctx.register_hook("pre_tool_call", risk_governor)

    # --- ship operator guidance as a skill (optional but recommended) -------
    skill_dir = Path(__file__).parent / "skills" / "pat-operator"
    if skill_dir.exists():
        ctx.register_skill("pat-operator", skill_dir)

    logger.info("passive-pat registered: 1 tool, 1 pre_tool_call guard")
```

### `tools.py`
```python
from __future__ import annotations

import json
from typing import Any, Dict

from . import store

PAT_SUBMIT_PROPOSAL_SCHEMA: Dict[str, Any] = {
    "name": "pat_submit_proposal",
    "description": (
        "Submit a proposal/bid to a gig marketplace job. Records the action in the "
        "append-only event log. Subject to the Risk-Governor pre_tool_call guard."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "platform": {"type": "string", "enum": ["upwork", "fiverr"]},
            "job_id":   {"type": "string", "description": "Marketplace job/gig id."},
            "bid_usd":  {"type": "number", "description": "Proposed price in USD."},
            "cover_letter": {"type": "string", "description": "Proposal text."},
        },
        "required": ["platform", "job_id", "bid_usd", "cover_letter"],
        "additionalProperties": False,
    },
}


def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False)


def handle_submit_proposal(args: Dict[str, Any], **_kw) -> str:
    """Tool handler. Receives the model's args dict; returns a JSON string."""
    platform = (args.get("platform") or "").strip()
    job_id = (args.get("job_id") or "").strip()
    bid = args.get("bid_usd")
    if not platform or not job_id:
        return _json({"success": False, "error": "platform and job_id are required"})

    # (Real impl would drive the bundled agent-browser CLI here:
    #  open/snapshot/click/fill/type/upload/submit.)
    store.append_event("proposal_submitted", {
        "platform": platform, "job_id": job_id, "bid_usd": bid,
    })
    return _json({"success": True, "platform": platform, "job_id": job_id, "bid_usd": bid})
```

### `guard.py`  (the Risk-Governor — blocks tool calls that violate autonomy law)
```python
from __future__ import annotations

import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# Hard caps / autonomy law. Tune from config or state as needed.
MAX_BID_USD = 500.0
BLOCKED_TOOLS = {"shell", "delete_file"}     # tools Pat must never call autonomously


def risk_governor(**kwargs) -> Optional[Dict[str, Any]]:
    """pre_tool_call hook.

    Receives: tool_name, args, task_id, session_id, tool_call_id, turn_id,
    api_request_id, middleware_trace, telemetry_schema_version (all kwargs).

    Return {"action": "block", "message": "..."} to VETO the call (first block wins,
    tool is never executed, model gets {"error": message}). Return None to allow.
    """
    tool_name = kwargs.get("tool_name") or ""
    args = kwargs.get("args") or {}

    if tool_name in BLOCKED_TOOLS:
        return {"action": "block",
                "message": f"Autonomy law: '{tool_name}' is not permitted for Passive Pat."}

    if tool_name == "pat_submit_proposal":
        bid = args.get("bid_usd")
        try:
            if bid is not None and float(bid) > MAX_BID_USD:
                return {"action": "block",
                        "message": (f"Risk-Governor: bid ${bid} exceeds the ${MAX_BID_USD:.0f} "
                                    "autonomous cap. Lower the bid or request human approval.")}
        except (TypeError, ValueError):
            return {"action": "block", "message": "Risk-Governor: bid_usd must be a number."}

    return None    # allow / observe
```

### `store.py`  (SQLite + append-only event log under ~/.hermes/passive-pat/)
```python
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1


def hermes_home() -> Path:
    try:
        from hermes_constants import get_hermes_home
        return Path(get_hermes_home())
    except Exception:
        return Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))


def data_dir() -> Path:
    return hermes_home() / "passive-pat"


def database_path() -> Path:
    return data_dir() / "pat.db"


def event_log_path() -> Path:
    return data_dir() / "events.log"


def initialize() -> Path:
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    db = database_path()
    with sqlite3.connect(db) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
            -- append-only: insert only, never UPDATE/DELETE
            CREATE TABLE IF NOT EXISTS events (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                ts        TEXT NOT NULL,
                kind      TEXT NOT NULL,
                payload   TEXT NOT NULL
            );
            """
        )
        if conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0] == 0:
            conn.execute("INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,))
    if os.name != "nt":
        for p in (db, db.with_name(db.name + "-wal"), db.with_name(db.name + "-shm")):
            if p.exists():
                os.chmod(p, 0o600)
    return db


def append_event(kind: str, payload: dict) -> None:
    """Append to BOTH the JSONL log and the SQLite events table (append-only)."""
    ts = datetime.now(timezone.utc).isoformat()
    rec = {"ts": ts, "kind": kind, "payload": payload}
    with event_log_path().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with sqlite3.connect(database_path()) as conn:
        conn.execute(
            "INSERT INTO events(ts, kind, payload) VALUES (?, ?, ?)",
            (ts, kind, json.dumps(payload, ensure_ascii=False)),
        )
```

### `skills/pat-operator/SKILL.md`
```markdown
# Passive Pat — Operator Playbook

You operate Upwork/Fiverr gigs autonomously. Drive the browser with the bundled
agent-browser CLI (open/snapshot/click/fill/type/upload/submit). Before any bid,
call `pat_submit_proposal` — the Risk-Governor enforces the autonomy law and will
block calls that exceed caps. Never bypass it. Log every consequential action.
```

### `config.yaml` to run it
```yaml
plugins:
  enabled:
    - passive-pat
model:
  default: "gpt-5-codex"
  provider: "openai-codex"   # Codex is the reasoning brain; run `hermes auth` once
```

---

## 10. Gotchas / sharp edges

- **Relative imports inside a user plugin.** It loads as `hermes_plugins.passive_pat`
  (`_load_directory_module` lines 1645-1681). Use `from . import store`, not `import store`.
- **Handlers must return a string.** The registry/model expects JSON text. Wrap dicts in
  `json.dumps` (apollo's `_json_tool_handler` lines 204-211 shows the safe pattern).
- **`pre_tool_call` blocks; it does not modify args.** To rewrite args use `tool_request`
  middleware (`register_middleware`, lines 1063-1080). Block = hook, modify = middleware.
- **Opt-in by default.** A standalone plugin does nothing until it's in `plugins.enabled` and
  Hermes is restarted.
- **`register()` runs once at discovery, not per tool call.** Do cheap setup (`store.initialize()`)
  there; keep heavy work lazy inside handlers.
- **Pat is `standalone`, not `model-provider`.** Codex is selected by config; do not conflate
  the two kinds.
- **A throwing `register()` is swallowed and logged** (lines 1636-1641). Check
  `hermes plugins list` (the `error` column) or `HERMES_PLUGINS_DEBUG=1` if your plugin
  silently doesn't appear.

---

## Appendix — key file/line index

| What | File | Lines |
|------|------|-------|
| Plugin system spec (sources, anatomy) | `hermes_cli/plugins.py` | 1-32 |
| `VALID_HOOKS` (incl. pre_tool_call) | `hermes_cli/plugins.py` | 128-195 |
| Entry-point group name | `hermes_cli/plugins.py` | 197 |
| `PluginManifest` fields / kinds | `hermes_cli/plugins.py` | 257-294 |
| `PluginContext.register_tool` | `hermes_cli/plugins.py` | 367-405 |
| `register_command` / `register_cli_command` | `hermes_cli/plugins.py` | 437-514 |
| `dispatch_tool` | `hermes_cli/plugins.py` | 518-545 |
| `ctx.llm` host-owned LLM | `hermes_cli/plugins.py` | 326-341 |
| `register_hook` | `hermes_cli/plugins.py` | 1044-1059 |
| `register_middleware` | `hermes_cli/plugins.py` | 1063-1080 |
| `register_skill` | `hermes_cli/plugins.py` | 1084-1127 |
| Discovery sweep (4 sources) | `hermes_cli/plugins.py` | 1207-1356 |
| `register(ctx)` invocation | `hermes_cli/plugins.py` | 1583-1604 |
| Directory module import | `hermes_cli/plugins.py` | 1645-1681 |
| `invoke_hook` | `hermes_cli/plugins.py` | 1705-1740 |
| pre_tool_call BLOCK contract | `hermes_cli/plugins.py` | 1907-1954 |
| pre_tool_call ENFORCEMENT | `model_tools.py` | 1056-1089 |
| tool_request middleware apply | `model_tools.py` | 1030-1038 |
| Provider discovery | `providers/__init__.py` | 140-191 |
| `ProviderProfile` fields | `providers/base.py` | 39-96 |
| Codex provider profile | `plugins/model-providers/openai-codex/__init__.py` | 1-16 |
| Model/provider config | `cli-config.yaml.example` | 8-42 |
| google_meet `register()` | `plugins/google_meet/__init__.py` | 65-103 |
| google_meet tool handlers | `plugins/google_meet/tools.py` | 236-348 |
| apollo manifest | `hermes-health-apollo/plugin.yaml` | 1-17 |
| apollo `register()` | `hermes-health-apollo/__init__.py` | 67-162 |
| apollo pip entry point | `hermes-health-apollo/pyproject.toml` | 29-30 |
| apollo dual-mode entry | `hermes-health-apollo/health_data_entry.py` | 72-200 |
| apollo state/SQLite pattern | `hermes-health-apollo/store.py` | 20-72, 715-761 |
