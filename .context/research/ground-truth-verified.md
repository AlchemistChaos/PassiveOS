# Ground-Truth Verification (main-loop checked, not agent-claimed)

Verified directly via CLI on the build machine. Corrects the imprecise API claims in
`hermes-plugin-feasibility.md`. Use THESE facts for the plan and execution.

## Codex CLI — headless brain: CONFIRMED ✅
- Binary: `/opt/homebrew/bin/codex`, `codex-cli 0.142.2`.
- `codex exec [PROMPT]` (alias `e`) = non-interactive run. Prompt via arg or **stdin** (`-` or piped). `-m/--model`, `-c key=value` config overrides, `-i/--image`.
- **`codex exec --output-schema <FILE>`** = path to a JSON Schema describing the model's final response shape → **native validated structured output** (this is the "return a validated next-action JSON" contract, for free).
- `--json` = print events to stdout as JSONL (stream). `-o/--output-last-message <FILE>` = write final message to a file.
- `codex mcp-server` = run Codex as an MCP server over stdio (alt integration path).
- `codex mcp` = manage external MCP servers Codex can call.
- Auth: existing Codex OAuth login on this machine (no API key needed).

## Hermes runtime: CONFIRMED present ✅
- `hermes` at `/Users/chaosalchemist/.local/bin/hermes`, **v0.17.0 (2026.6.19)**, project `~/.hermes/hermes-agent`.
- Has Anthropic OAuth + auth.json + config.yaml.
- Plugin loading dirs (per feasibility agent, not yet re-verified): `~/.hermes/plugins/`, `./.hermes/plugins/`, pip entry points → a Pat plugin need NOT live in the Nous fork.
- `tools/browser_tool.py` (~3,200 lines) = Python wrapper that shells out to the `agent-browser` CLI; adds vision/screenshot analysis, Lightpanda + Chrome fallbacks, CDP-connect plumbing (`BROWSER_CDP_URL`, `browser.cdp_url`, `/browser connect`).

## agent-browser CLI — the actual browser engine: CONFIRMED ✅ (v0.26.0)
- Bundled at `~/.hermes/hermes-agent/node_modules/agent-browser`, bin `./bin/agent-browser.js` (run via node). **NOT on PATH** as `agent-browser`.
- **Setup gap:** needs Chromium installed first (`agent-browser install` downloads Playwright chromium/headless-shell). Must run this before any browser action.
- Real first-class commands (verified via `--help`):
  - `upload <sel> <files...>` — upload files (deliverable upload) ✅
  - `download <sel> <path>` — download file by clicking element (client file download) ✅
  - `connect <port|url>` — connect to a browser via CDP (reuse the user's logged-in Chrome → solves Upwork login wall) ✅
  - `screenshot [path]`, `pdf <path>` — proof artifacts ✅
  - `fill`, `type`, `click`, `dblclick`, `press`, `select`, `hover`, `check`, `drag`, `keyboard type/inserttext` — proposal/form interaction ✅
  - `snapshot` — accessibility tree with refs (text-first, resilient selectors for AI) ✅
  - `eval <js>` — run JS in page; `open <url>`, `back`, `forward`, `reload`, `wait`, `scroll` ✅
  - `close [--all]` — sessions exist (implies a session/keep-alive model).
  - `skills get core --full` — ships workflow patterns; specialized skills for electron/slack/exploratory testing/cloud providers.

## Corrections to the Hermes feasibility agent's claims
- ❌ It cited `--profile` and `--download-path` flags on `browser_tool.py`. Those strings are NOT in that file. Login-reuse is via **CDP `connect`**, not a `--profile` flag. File up/down are `agent-browser` **subcommands** (`upload`/`download`), not Python-wrapper flags.
- ✅ But the underlying CAPABILITIES it claimed (upload, download, screenshot, pdf, form-fill, session reuse) are all REAL — just exposed through the `agent-browser` CLI surface above.

## Implication for the architecture call
- The browser/file value is **decoupled** from the Hermes-plugin decision: a standalone tool can shell out to `agent-browser` (or `browser_tool.py`) directly.
- So "use agent-browser" (evidence: yes) ≠ "be a Hermes plugin" (still open, pending the 5-lane reviewers).
- Both load-bearing assumptions (Codex-as-headless-brain, agent-browser file/form primitives) are now VERIFIED real. The plan rests on solid ground.
