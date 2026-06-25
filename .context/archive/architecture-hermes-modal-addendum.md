# Passive Pat — V1 Architecture Addendum: Hermes Plugin + Codex + Modal

**Date:** 2026-06-25
**Status:** Authoritative for V1 packaging/runtime/sandbox. Overrides §1 ("standalone CLI"),
§1.1, §1.2, and contradiction **C1** of `passive-pat-v1-plan.md`. **Everything else in the
synthesis plan still holds** — the FSM intent (§3.1), event log (§3.2), 7-table data model
(§3.3), idempotency/reconcile (§3.5), Upwork CDP automation (§4), chat/file harness (§5), and
the entire Risk Governor / laws / injection / anti-cheat chapter (§6) are carried forward
verbatim. Only *where the loop lives* and *where untrusted code runs* change.

**Locked decisions this addendum builds on:**
1. Pat ships as a **Hermes plugin** (not standalone), so its reasoning loop can call Hermes's
   own tools/skills (browser, file ops, web, skills library).
2. **Codex is the brain** via Hermes's `openai-codex` model provider (existing OAuth, no key).
3. **Modal is the sandbox** for untrusted code/browser execution — used *instead of* Hermes's
   own sandbox.

**Sources grounded against:** `passive-pat-v1-plan.md`, `ground-truth-verified.md`,
`hermes-plugin-howto.md` (PluginContext line refs), and the live Modal docs
(`modal.Sandbox.create`/`.exec`/`.filesystem`, `modal.Volume.from_name`, `modal.Secret`,
`modal.Proxy`, the Playwright web-scraper image).

---

## 0. The central tension, resolved

The synthesis's #1 anti-ban mechanism is: the authenticated Upwork browser is a **real,
human-logged-in Chrome on a residential IP**, with Pat attaching over **CDP**
(`agent-browser connect` / Playwright `connectOverCDP`). Running that authenticated session
inside a Modal **datacenter** sandbox would trip device-auth / captcha / account-lock. So the
authenticated browser **must stay local**, and Modal is confined to **untrusted, login-free,
public** work.

**Recommended split (build this):**

- **Local — residential IP, inside the Hermes process + the human's real Chrome:** every
  *authenticated* Upwork action — scan, score, submit listing/proposal, poll/reply chat, file
  download, deliverable upload — over CDP, exactly as synthesis §4 specifies. Codex (the brain)
  also runs local via the `openai-codex` provider's OAuth.
- **Modal sandbox — ephemeral, isolated, datacenter IP (fine for public pages):** the
  *untrusted fulfilment* only — crawl arbitrary **client landing-page URLs** with headless
  Playwright (no login needed), and **parse downloaded client files** (PDF/docx/zip). It
  returns a *sanitized, structured extraction* (screenshots + extracted signals as plain data),
  never executable content. This is also the synthesis **R2** mitigation (CRITICAL
  prompt-injection / RCE): all attacker-controlled rendering and file parsing happens in
  throwaway isolation, off the machine that holds the logged-in Upwork session and Codex OAuth.

**Trust-boundary nuance that makes the split clean:** the *deliverable text* (the Landing Page
Roast prose) is **not** generated in Modal. Modal produces only a sanitized `roast_input.json`
(headline, CTA copy, load timings, screenshot paths, parsed-file text). That plain data is
handed back to the local Codex brain as **quoted untrusted DATA** to write the roast; the local
guard lints the result; the local Chrome uploads it. Untrusted *execution* is isolated;
*reasoning* and the *real external commit* stay local.

### 0.1 Alternatives pressure-tested (and rejected)

| Alternative | Why it breaks | Verdict |
|---|---|---|
| **Residential proxy on a Modal-hosted authenticated browser** | Modal Proxy gives **static *datacenter* IPs** (Team/Enterprise plans only, 1–3 proxies), *not* residential. A fresh-fingerprint Chromium in a datacenter container with no device history still hits Upwork's login/device-auth wall; a 3rd-party residential proxy adds cost, latency, and its own detection surface, and you lose human-in-the-loop captcha solving. Solves nothing, adds risk. | **Reject** |
| **Whole worker in Modal, tunnel back to local Chrome (CDP over the internet)** | Exposing `:9222` via a reverse tunnel is a security hole (anyone with the URL drives your logged-in browser); every snapshot/click round-trips home↔datacenter (latency, brittleness); local download/upload **file paths break** (files land locally, worker is remote). | **Reject** |
| **Run Hermes itself in Modal** | Same authenticated-browser problem as above; also ships Codex OAuth into a datacenter as a secret (widens the trust boundary for zero gain). The local Chrome is still local regardless. | **Reject for V1** |
| **Split: local authenticated + Modal untrusted-public (recommended)** | Preserves the residential-IP/real-Chrome/CDP anti-ban mechanism untouched; confines Modal to exactly the workload it suits (public, login-free) and that most needs isolation (untrusted content → R2). Cleanly satisfies the Modal-sponsor requirement. | **ADOPT** |

---

## 1. Revised component diagram + what-runs-where

```
+======================= LOCAL MACHINE (residential IP) =========================+
|                                                                                |
|  Hermes process  (hermes v0.17.0, ~/.hermes/hermes-agent)                      |
|  +--------------------------------------------------------------------------+  |
|  |  Hermes AGENTIC LOOP  (Hermes owns observe->decide->act->observe)         |  |
|  |     brain = Codex via openai-codex provider (codex_responses, OAuth)      |  |
|  |     Codex emits TOOL CALLS; Hermes dispatches them                        |  |
|  |        |                                                                  |  |
|  |        v                                                                  |  |
|  |  [ pre_tool_call GUARD ]  <- Pat's Risk-Governor (non-bypassable veto)    |  |
|  |        |  allow                                                           |  |
|  |        v                                                                  |  |
|  |  Pat plugin tools (pat_*)        Hermes NATIVE tools/skills               |  |
|  |   - pat_scan_opportunities         - browser_* (agent-browser, CDP)       |  |
|  |   - pat_score_opportunities        - file ops, web_search                 |  |
|  |   - pat_submit_listing  *idem*     - skills library                       |  |
|  |   - pat_submit_proposal *idem*    (Codex may call these; guard gates them)|  |
|  |   - pat_poll_thread / pat_send_reply *idem*                               |  |
|  |   - pat_download_file / pat_upload_deliverable *idem*                     |  |
|  |   - pat_fulfil_in_modal  ----------------------------+                    |  |
|  |   - pat_report                                       |                    |  |
|  |        |                                             |                    |  |
|  |  [ post_tool_call MIRROR ] -> writes EVERY tool call |                    |  |
|  |                              into Pat's event log    |                    |  |
|  +--------------------------------------------------------------------------+  |
|        |  (CDP :9222)                                  |  (modal SDK)         |
|        v                                               |                      |
|  Real Chrome (human logged in once,                    |                      |
|  --user-data-dir, --remote-debugging-port=9222)        |                      |
|     -> authenticated Upwork: scan/submit/chat/files     |                      |
|                                                        |                      |
|  State: ~/.hermes/passive-pat/                          |                      |
|     pat.db (SQLite WAL, projection) | events.log (JSONL, hash-chain)          |
|     runs/<runId>/inbound/  artifacts/  (downloaded files, screenshots)        |
+================================================================================+
                                                         |
                          spawn on demand (ephemeral)     v
+===================== MODAL (datacenter IP, throwaway) ==========================+
|  modal.Sandbox  (Playwright+Chromium image, timeout~600s, terminated after)    |
|    /work/input/   <- inbound client file (copy_from_local)                     |
|    /work/runner/  <- crawl_and_parse.py (baked in image or copied in)          |
|    headless Playwright -> open PUBLIC client URL (no login)                    |
|       desktop + mobile screenshots; extract DOM signals; parse input file      |
|    /work/output/  -> roast_input.json + *.png  (copy_to_local back)            |
|    (optional) Modal Volume "pat-fulfil" for retention/audit                    |
+================================================================================+
```

### 1.1 What runs where

| Concern | Local Hermes process | Local real Chrome | Modal sandbox |
|---|---|---|---|
| Reasoning / brain (Codex) | ✅ via `openai-codex` provider (OAuth) | — | — |
| Agentic loop ownership | ✅ **Hermes owns it** | — | — |
| Risk-Governor law guard | ✅ `pre_tool_call` hook | — | — |
| Event log / SQLite / idempotency | ✅ `~/.hermes/passive-pat/` | — | — |
| Authenticated Upwork (scan/score) | drives via CDP | ✅ executes | — |
| Real external commit (listing/proposal) | drives + idempotency | ✅ executes | — |
| Chat: poll / reply / download / upload | drives + idempotency | ✅ executes | — |
| **Untrusted public crawl (client URL)** | spawns + collects | — | ✅ **headless Playwright** |
| **Untrusted file parse (PDF/docx)** | spawns + collects | — | ✅ **isolated** |
| Roast prose generation | ✅ Codex (sanitized data in) | — | — |
| Deliverable upload to thread | drives + idempotency | ✅ executes | — |
| Anti-cheat verifier pass | ✅ separate CLI/session, no model | re-fetches URLs | — |

### 1.2 Data / artifact flow across the boundary

1. **Inbound (untrusted) → Modal.** `pat_download_file` (local Chrome/CDP) saves the client
   attachment to `~/.hermes/passive-pat/runs/<runId>/inbound/<file>` and records its sha256 in
   the event log. `pat_fulfil_in_modal` spawns a sandbox and pushes the file in with
   `sb.filesystem.copy_from_local(local_path, "/work/input/<file>")` (≤5 GB read / any-size
   write per Modal docs). The **public client URL** is passed as an `exec` arg — no creds cross.
2. **Crawl/parse in Modal.** `sb.exec("python", "/work/runner/crawl_and_parse.py", url, "/work/input/<file>", "/work/output")`
   launches headless Chromium, captures desktop+mobile screenshots, extracts DOM/structured
   signals, parses the input file, and writes `roast_input.json` + PNGs to `/work/output/`.
3. **Artifact → back (sanitized).** For the hackathon, pull small artifacts directly:
   `sb.filesystem.copy_to_local("/work/output/roast_input.json", local_out)` and each PNG; then
   `sb.terminate()`. Record `roast_input.json` sha256, the input sha256, the **Modal sandbox id**
   and **image digest** in the event log (Modal-boundary provenance for anti-cheat). *Use a Modal
   Volume* (`modal.Volume.from_name("pat-fulfil", create_if_missing=True)` mounted at
   `/work/output`) **only if** artifacts must persist beyond sandbox life or exceed the
   copy-to-local comfort zone; otherwise `copy_to_local` keeps the audit trail entirely local
   and simpler. **stdout vs files:** stream `exec` stdout for progress/logging only; transfer
   actual artifacts via the filesystem/Volume API (stdout truncates and is lossy for binaries).
4. **Roast generation (local).** Local Codex writes the roast from `roast_input.json` treated as
   quoted untrusted DATA; the guard lints it; `pat_upload_deliverable` uploads via local Chrome.

---

## 2. Plugin shape

Directory `~/.hermes/plugins/passive-pat/` (user-scoped; or `./.hermes/plugins/` with
`HERMES_ENABLE_PROJECT_PLUGINS=1`). `kind: standalone`, opt-in via `plugins.enabled`. Brain is
config: `model.provider: openai-codex`. Follows the scaffold in `hermes-plugin-howto.md` §9.
Pat ships **no model-provider** — Codex selection is orthogonal config.

### 2.1 Tools Pat registers (`ctx.register_tool`, toolset `passive_pat`)

| Tool | Kind | Idempotent? | Notes |
|---|---|---|---|
| `pat_scan_opportunities` | read | n/a | drives CDP Chrome over Upwork search; extracts cards + screenshots (synthesis §4). |
| `pat_score_opportunities` | reason | n/a | batch score via **`ctx.llm`** (host LLM facade, runs on the user's Codex auth, JSON-schema'd) — no separate key; gated by `plugins.entries.passive-pat.llm.*`. |
| `pat_submit_listing` | **commit** | ✅ | PRIMARY done-check (b). Reconcile-on-call (see §2.4). |
| `pat_submit_proposal` | **commit** | ✅ | gated, ≤1, Connects check; reconcile-on-call. |
| `pat_poll_thread` | read | n/a | reads controlled thread. |
| `pat_send_reply` | **commit** | ✅ | reconcile against thread tail before re-send. |
| `pat_download_file` | **commit** | ✅ | records sha256; dedupe by source URL. |
| `pat_upload_deliverable` | **commit** | ✅ | reconcile thread tail; lint before send. |
| `pat_fulfil_in_modal` | isolate | n/a (pure) | spawns the Modal sandbox; pure w.r.t. Upwork. |
| `pat_report` | terminal | n/a | board report from the event log. |

`pat verify` is **not** a model tool — register it as a separate **CLI subcommand**
(`ctx.register_cli_command("pat", ...)` → `hermes pat verify <runId>`) running deterministic
code (re-fetch URLs, server-side markers, hash-match, ledger reconcile, hash-chain integrity)
with **no model in the loop** → preserves synthesis §6.5 actor/auditor separation.

Ship a `register_skill("pat-operator", skills/pat-operator/)` SKILL.md — the operator playbook
(below) that orients the brain. It is opt-in/explicit-load (not auto-listed), so the Pat session
loads it deliberately.

### 2.2 How the reasoning loop ALSO uses Hermes's native tools/skills

This is the *entire reason* for going plugin (the synthesis missed it). Inside the Hermes loop,
Codex can call native `browser_*` tools (agent-browser, the same engine, with CDP-connect
plumbing `BROWSER_CDP_URL` / `/browser connect`), file ops, `web_search`, and the skills
library — so Pat is no longer limited to a hand-rolled 16-action enum. Recommended division:

- **Low-level navigation/snapshot/click on PUBLIC or fixture pages** → fine to use native
  `browser_*` tools directly; the guard observes.
- **Every irreversible AUTHENTICATED Upwork commit** (listing/proposal/reply/upload/download)
  → MUST go through a `pat_*` tool, because that's where idempotency + event-log + claims/
  off-platform linting live. The guard (§2.3) **blocks native browser tools from acting on the
  authenticated Upwork tab** (gate on target URL host == upwork.com + action is mutating), so
  Codex cannot route around Pat's wrappers to submit via a raw `browser_click`.
- **Skills** (`passive-pat:pat-operator`, plus core agent-browser skills) supply reusable
  workflow patterns instead of hard-coded FSM transitions.

### 2.3 The `pre_tool_call` law guard, preserved inside the Hermes loop

`ctx.register_hook("pre_tool_call", risk_governor)`. The howto confirms the contract: the hook
receives `tool_name`, `args`, `session_id`, … ; returning `{"action":"block","message":...}`
**vetoes** the call (first block wins; tool never executes; model gets `{"error": message}`;
`post_tool_call` fires `status="blocked"`). This is a **non-bypassable code gate** — exactly the
synthesis §6.1 requirement, just relocated from "the worker funnels every action through the
Law Engine" to "every *tool call Codex emits* funnels through the hook." Carry §6.2's predicates
verbatim into the guard: claims-linter, guaranteed-results regex, client-domain category
classifier, connects/$ caps (platform balance = source of truth), **off-platform/contact-leak
detector** (instant-ban prevention), PII scrubber, fit/risk floors, per-run + daily caps.

Two real constraints from the howto, with mitigations:
- **The hook can veto but not mutate args.** To *cap* a bid instead of rejecting it, use
  `ctx.register_middleware` for kind `"tool_request"` (block = hook; modify = middleware). For
  V1, prefer **block** (deterministic, auditable) and let the brain re-propose within caps.
- **The guard's surface is now ALL reachable tools, not just Pat's.** It must also block
  dangerous native tools (shell, arbitrary file write/delete) and gate native browser mutation
  on the authenticated tab. Maintain an explicit allow/deny list keyed on `tool_name` + args.

**Structural RCE win (R2):** the `openai-codex` provider uses `api_mode="codex_responses"`
(hitting `chatgpt.com/backend-api/codex`) — Codex is a **pure responses/tool-calling brain with
no local shell**. There is no `codex exec` with the user's `danger-full-access` config to leak
(the synthesis's C4 worry). The *only* way Codex can act is by emitting a tool call, which the
guard gates. So "Codex is reasoning-only" becomes **structural**, not a flag we must remember to
set — provided the guard denies shell/file-write tools and untrusted parsing is sent to Modal.

### 2.4 Idempotency + event log preserved without a worker-owned FSM

This is the load-bearing mitigation. In the synthesis, the deterministic loop wrote
write-ahead `intent`/`action_started`/terminal events around every executor call — a single
choke point. Hermes owns the loop now, so **push that discipline down into each side-effecting
`pat_*` tool**, making each one a self-contained mini-WAL:

```
handle_submit_listing(args):
    actionId = sha256(runId | tool | argsHash)          # deterministic idempotency key
    prior = event_log.find_in_doubt(actionId)           # action_started w/ no terminal event?
    if prior:                                            # RECONCILE before re-acting
        landed = reconcile_against_upwork(args)          #   open "Your services", match marker
        if landed: append("action_succeeded", ...); return landed   # never double-submit
    append("intent", args); append("action_started", actionId)
    embed_idempotency_marker(args)                       # innocuous unique token in the body
    result = drive_chrome_via_cdp(args)                  # the real commit
    append("action_succeeded" | "action_failed", result + networkStatus + screenshotRef)
    return result
```

Because reconciliation runs **on every call**, crash-recovery is automatic: if Hermes dies
mid-submit and the session is re-run, the next `pat_submit_listing` call sees the in-doubt
marker and reconciles instead of double-spending Connects. There is no separate `pat resume`
loop to maintain — idempotency is a property of the tool, which is cleaner.

To keep the event log the **single source of truth** even for native tool calls Pat doesn't
wrap, register a **`post_tool_call` mirror hook** that appends every tool call (name, args
digest, status, result digest) to `events.log`. Pat's tools carry full idempotency/law
semantics; the mirror guarantees observability/auditability of the whole action stream and
keeps the hash-chain complete. SQLite remains a rebuildable projection of the log.

### 2.5 GAIN vs LOSE vs the synthesis's worker-owned FSM

**GAIN**
- Codex can call **Hermes's whole tool/skill library** (browser, file ops, web, skills) — the
  loop recovers from novel situations the 16-action enum never anticipated. (The locked
  rationale.)
- **No bespoke orchestration to build/maintain**: Hermes owns the loop, the Codex transport,
  retry/parse, sessions, prompt-cache. We delete the synthesis's hand-rolled loop + the
  `codex exec --output-schema` plumbing + the DECIDE/GENERATE/EVAL three-call harness.
- agent-browser + CDP-connect are already wired into Hermes; skills give reusable patterns.
- **RCE surface shrinks structurally** (codex_responses = no shell) — see §2.3.
- Clean drop-in distribution (`hermes plugins enable passive-pat`).

**LOSE (and the mitigation)**
- **The deterministic, non-bypassable loop choke point is gone** — the synthesis's #1 control
  requirement ("Pat's code owns the loop and every side effect"). The brain can now order/skip
  steps unpredictably. → *Mitigate:* every irreversible action funnels through a `pat_*` tool
  that is its own mini-WAL (§2.4); the `pre_tool_call` guard is the non-bypassable gate; native
  mutating tools on the authenticated tab are blocked.
- **Idempotency/event-logging are no longer guaranteed by loop structure.** → *Mitigate:*
  idempotency marker + reconcile-on-call inside each commit tool (§2.4) + `post_tool_call`
  mirror for full-stream logging.
- **The strict-mode `--output-schema` decision contract doesn't transfer** (that's the CLI; the
  provider is the responses API). → *Mitigate:* the typed `next_action` schema is repurposed as
  (a) the guard's tool allow-list and (b) `pat_score_opportunities`'s `ctx.llm` JSON schema.
  "Decision" = which `pat_*` tool Codex calls; "generation" = the tool-call args (listing/
  proposal/roast text), linted by the guard before commit.
- **Actor/auditor separation is muddier** when the same Hermes session could self-attest. →
  *Mitigate:* `pat verify` is a separate **CLI subcommand running pure code, no model**.
- **Per-turn latency** of the responses API + a larger system prompt vs a lean `codex exec`
  call (synthesis R9). → *Mitigate:* compact state summaries, batch scoring in one `ctx.llm`
  call, keep the loop short; this is an Open Question to measure (§5).

---

## 3. Modal integration specifics

The `pat_fulfil_in_modal` handler uses the **`modal` Python SDK from inside the Hermes
process** (synchronous APIs; `.aio` variants exist if the handler is async).

### 3.1 Image (pre-build / deploy once — never per-run)

```python
import modal

FULFIL_APP = "passive-pat-fulfil"
fulfil_image = (
    modal.Image.debian_slim(python_version="3.11")
    .run_commands(
        "pip install playwright==1.42.0",
        "playwright install-deps chromium",
        "playwright install chromium",
    )
    .pip_install("pdfplumber", "python-docx", "beautifulsoup4")   # untrusted-file parsers
    .add_local_dir("runner", remote_path="/work/runner")          # bake the crawl script in
)
```

Deploy the image/app once (`modal deploy`) so the sandbox starts from a **pre-built** image
(reference via `modal.Image.from_name(...)` if you tag it). Building inside the request path
costs minutes — avoid it.

### 3.2 Spawn → run → collect → terminate (on demand)

```python
def handle_fulfil_in_modal(args, **_kw):
    url        = args["client_url"]            # PUBLIC page, no login
    local_in   = args["inbound_file_path"]     # ~/.hermes/passive-pat/runs/<runId>/inbound/...
    local_out  = args["output_dir"]            # ...runs/<runId>/artifacts/

    sb_app = modal.App.lookup(FULFIL_APP, create_if_missing=True)
    sb = modal.Sandbox.create(
        app=sb_app,
        image=fulfil_image,
        timeout=600,          # 10 min hard cap (max 24h)
        idle_timeout=120,     # safety net
        # secrets=[modal.Secret.from_name("pat-fulfil")]  # only if a proxy/key is needed
        # proxy=modal.Proxy.from_name("pat-egress")        # only if egress allow-list needed (Team+)
    )
    try:
        if local_in:
            sb.filesystem.copy_from_local(local_in, "/work/input/inbound")
        sb.filesystem.make_directory("/work/output")
        p = sb.exec("python", "/work/runner/crawl_and_parse.py",
                    url, "/work/input/inbound", "/work/output", timeout=300)
        for line in p.stdout:           # progress only; artifacts come via filesystem
            log.debug(line)
        if p.returncode != 0:
            return _fail("modal crawl failed", p.stderr.read())
        # pull sanitized artifacts back
        sb.filesystem.copy_to_local("/work/output/roast_input.json",
                                    f"{local_out}/roast_input.json")
        for entry in sb.filesystem.list_files("/work/output"):
            if entry.name.endswith(".png"):
                sb.filesystem.copy_to_local(f"/work/output/{entry.name}",
                                            f"{local_out}/{entry.name}")
        store.append_event("modal_fulfil_done", {
            "sandbox_id": sb.object_id, "url": url,
            "input_sha256": sha256_file(local_in),
            "output_sha256": sha256_file(f"{local_out}/roast_input.json"),
        })
        return _ok({"roast_input": f"{local_out}/roast_input.json"})
    finally:
        sb.terminate()       # ephemeral / throwaway == the isolation guarantee
```

- **Image/Volume/Secret/Proxy APIs are the current ones** (verified live): `modal.Sandbox.create`,
  `sb.exec(...).stdout`, `sb.filesystem.{copy_from_local,copy_to_local,read_text,write_text,
  list_files,stat,make_directory}` (≤5 GB read / any-size write), `modal.Volume.from_name(name,
  create_if_missing=True)` mounted via `volumes={"/work/output": vol}`, `modal.Secret.from_name`,
  `modal.Proxy.from_name`. **Volume vs stdout:** use the filesystem/Volume API for artifacts;
  stdout is for logs only.
- **No Upwork secrets ever reach Modal** — that's the entire reason this workload is
  Modal-eligible. The crawl is public; if a residential egress is ever wanted, note that
  `modal.Proxy` is **datacenter static IPs, Team/Enterprise only** — fine for public crawl, not
  a residential solution (see §0.1).

### 3.3 Cold-start, latency, cost

- **Cold start:** from a *pre-built* image, container schedule + start ≈ 2–5 s; Chromium launch
  ≈ 1–2 s; a single-page desktop+mobile crawl ≈ 5–15 s. **End-to-end ≈ 10–30 s per fulfilment.**
  This is *not* in the tight authenticated loop, so it's acceptable. (If the image must build,
  it's minutes — hence pre-deploy.)
- **Latency hiding:** spawn the sandbox as soon as the client URL is known (e.g. right after
  `pat_download_file`), overlapping it with local reasoning.
- **Cost:** Modal bills per-second of sandbox CPU/RAM. A ~30 s crawl on a small instance is a
  fraction of a cent; hackathon-scale (a handful of fulfilments) is negligible. Pre-built image
  storage and a short-lived Volume are immaterial. Set `timeout`/`idle_timeout` so a hung crawl
  cannot run up cost.

---

## 4. Revised Phase 0 spike (the two hardest unknowns under the NEW architecture)

These replace the synthesis §8 Phase-0 spikes. Build both before any loop/polish.

### Spike A — Minimal Hermes plugin + one tool + one `pre_tool_call` guard, Codex as brain

**Build:** the §9-scaffold `passive-pat` plugin: `plugin.yaml` (`kind: standalone`), `__init__.py`
`register(ctx)` registering **one** tool `pat_decide_demo` (schema = the verified `next_action`
shape, closed objects / all-required) and **one** `risk_governor` `pre_tool_call` hook that
blocks a deliberately forbidden action (e.g. a submit with `risk_score > 35` or a forbidden
category). Configure `model.provider: openai-codex`; run `hermes auth`,
`hermes plugins enable passive-pat`, restart.

**Pass/fail check:**
- PASS ⇔ `hermes plugins list` shows `passive-pat` with **1 tool, 1 hook, no error**; in a Pat
  session with Codex as the provider, given a seeded compact state, **Codex calls the tool with
  schema-valid args** (Hermes validates against the tool schema), the guard **demonstrably
  vetoes** the forbidden variant (`{"action":"block",...}` → model receives `{"error":...}`,
  `post_tool_call` fires `status="blocked"`), and an allowed variant passes through and writes a
  log line under `~/.hermes/passive-pat/events.log`.
- FAIL ⇔ provider not wired / `hermes auth` lacks a Codex login / Codex emits non-schema args /
  the guard cannot block (the call executes anyway). *This is the decision/control-model risk —
  prove it first.*

### Spike B — Modal sandbox crawls a public URL with headless Playwright + screenshots, artifact returns to the local plugin

**Build:** the §3.1 image + `runner/crawl_and_parse.py` (headless Chromium → public test URL →
desktop+mobile screenshots + DOM signals → `roast_input.json`). A standalone driver (or the
`pat_fulfil_in_modal` handler) spawns a sandbox, `copy_from_local`s a sample PDF, `exec`s the
runner, `copy_to_local`s the outputs, `terminate`s.

**Pass/fail check:**
- PASS ⇔ running it against a public URL returns to the **local** machine ≥1 **non-empty**
  screenshot PNG + a `roast_input.json` with extracted signals (headline/CTA/load time + parsed
  input-file text), in **< ~60 s**, with the sandbox **terminated** afterward, and the event log
  recording `sandbox_id` + input/output sha256.
- FAIL ⇔ image won't build / Playwright can't launch Chromium in the sandbox / artifacts don't
  come back across the boundary / exceeds the timeout. *This is the Modal-boundary + isolation
  risk — prove it second.*

(Synthesis §5's **Layer A local Upwork-thread fixture** + the CDP file round-trip still belong in
Phase 0/4 as before — unchanged by this addendum — but the two spikes above are the *new*
architecture-specific unknowns.)

---

## 5. Open questions the human must still answer

Carry forward all of synthesis §10 (Upwork account/consent, listing-vs-proposal done-check, N,
first-submit review, hard ceilings, same-machine-as-Chrome, independent verifier). **New /
changed by this addendum:**

1. **Modal account & billing:** which Modal workspace/account backs this; what plan (note:
   `modal.Proxy` static IPs need Team/Enterprise — *not* required for the public crawl, only if
   you ever want an egress allow-list); what's the cost ceiling; who owns the deployed
   `passive-pat-fulfil` app/image.
2. **Where is the Modal-produced deliverable verified for anti-cheat?** The roast *input* is
   produced in Modal (untrusted), the roast *text* by local Codex, the *upload* by local Chrome,
   and the §6.5 round-trip (independent re-fetch + hash-match) happens on the real-thread side.
   Confirm the verifier treats the Modal boundary as audited via the logged `sandbox_id` + image
   digest + input/output sha256 — i.e., is "untrusted crawl ran in Modal and returned sanitized
   data with recorded provenance" acceptable, or must the verifier re-run the crawl itself?
3. **Codex via the Hermes provider, end to end:** does `hermes auth` actually hold a working
   **Codex** OAuth login on this machine (ground-truth confirms the *Codex CLI* OAuth exists and
   Hermes has *Anthropic* OAuth; the `openai-codex` provider's `chatgpt.com/backend-api/codex`
   path via `hermes auth` is unverified)? Confirm a `codex_responses` round-trip works before
   committing. If not, fallback is the synthesis `codex exec` path (but that re-introduces the
   FSM).
4. **Guard's native-tool surface:** confirm which Hermes native tools are exposed to the Pat
   session (esp. any shell / arbitrary file-write tool) so the deny-list is complete; decide
   whether to run Pat in a restricted toolset.
5. **Artifact return mechanism:** `filesystem.copy_to_local` (local-only audit trail, simplest)
   vs a Modal **Volume** (retention/persistence) — which does the verifier require?
6. **Plugin location:** user dir `~/.hermes/plugins/passive-pat` vs project
   `./.hermes/plugins/` (needs `HERMES_ENABLE_PROJECT_PLUGINS=1`).
7. **Concurrency:** can two Pat sessions run at once? If so, enforce apollo's `sync_guard`
   single-writer lock on `pat.db`/the log.
8. **Per-turn latency budget:** measure responses-API + system-prompt overhead per loop turn vs
   the synthesis's lean `codex exec` call; confirm it's acceptable for a multi-turn run (R9).

---

## Appendix — what this addendum changes in the synthesis plan

| Synthesis section | Status under this addendum |
|---|---|
| §1 "standalone CLI", §1.1, §1.2, C1 | **Replaced** — Pat is a Hermes plugin; Codex via `openai-codex`; loop owned by Hermes. |
| §3.1 FSM (16 actions) | **Repurposed** — actions become `pat_*` tools + native tools; "next action" = which tool Codex calls. |
| §3.2 event log, §3.5 idempotency/resume | **Preserved** — relocated *into* each commit tool + a `post_tool_call` mirror (§2.4). |
| §3.3 data model (7 tables + log) | **Preserved** — under `~/.hermes/passive-pat/` (apollo state pattern). |
| §3.4 Codex `--output-schema` contract | **Replaced** by tool schemas + `ctx.llm` structured calls (§2.5). |
| §4 Upwork CDP automation | **Preserved, stays local** (the anti-ban core). |
| §5 chat/file harness | **Preserved**; fulfilment crawl/parse moves to Modal. |
| §6 laws/injection/anti-cheat | **Preserved** — guard = `pre_tool_call`; R2 strengthened by Modal isolation + codex_responses no-shell; verifier = pure-code CLI. |
| §8 Phase 0 spikes | **Replaced** by §4 spikes A & B (plus the unchanged Layer-A/CDP work). |
