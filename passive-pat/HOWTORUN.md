# passive-pat — how to run

Hermes plugin (`kind: standalone`). Codex is the brain, selected by **config**, not by this code.

## Install (drop-in)
```bash
mkdir -p ~/.hermes/plugins/passive-pat
cp -r passive-pat/* ~/.hermes/plugins/passive-pat/      # plugin.yaml + *.py (+ skills/ when added)
hermes plugins enable passive-pat                        # writes plugins.enabled
hermes plugins list                                      # confirm it loaded (check the error column)
```
Imports load as `hermes_plugins.passive_pat` — sibling modules use **relative** imports.

## Wire the Codex brain (config only)
In `~/.hermes/config.yaml`:
```yaml
plugins:
  enabled: [passive-pat]
model:
  default: "gpt-5-codex"
  provider: "openai-codex"   # run `hermes auth` once (OAuth, no API key)
```

## Operator system prompt (dedicated Pat profile)
Pat boots with NO idea it is Passive Pat unless something guaranteed-present tells it. That
"something" is `SOUL.md` (the operator prompt) placed in Pat's **own** Hermes profile home, so it
sits in the stable, cached tier of the system prompt on **every** turn (Hermes does NOT auto-list
plugin skills). Install it into a dedicated profile (never touches the default profile):
```bash
python3 scripts/install_profile.py        # -> ~/.hermes/profiles/passive-pat/SOUL.md (+ plugin link + config)
hermes -p passive-pat                      # run Pat under that profile (HERMES_HOME=~/.hermes/profiles/passive-pat)
```
The first **user turn** of a run must be the kickoff (it loads the opt-in skills Hermes won't surface
on its own — `skill_view passive-pat:pat-operator`, then each `w*`): see `kickoff.txt` (execute +
rehearsal variants). `.hermes.md` is an optional cwd-context fallback for shared-profile runs.

## Browser (authenticated Fiverr)
Pat drives the human's already-logged-in, PerimeterX-cleared Chrome over CDP — never a fresh browser.
1. Launch Chrome with `--remote-debugging-port=9222`, log into Fiverr by hand once.
2. Pat attaches via the bundled CLI: `node ".../node_modules/agent-browser/bin/agent-browser.js" connect 9222`.
   Override the CLI path with `AGENT_BROWSER_JS` if needed. **Re-snapshot before every action** (refs go stale).
   *Do not point this at a CDP port another agent already owns.*

## Run config
First read of `~/.hermes/passive-pat/run.config.json` writes nothing — defaults apply if absent
(mode=`read`, fit_min=75, risk_max=35, 4 gigs, search terms, caps). Set `"mode": "execute"` to arm.
`read` mode = rehearsal: the guard blocks every external commit (draft + screenshot only).

## State
`~/.hermes/passive-pat/events.jsonl` (append-only source of truth, fsync'd) + `pat.db`
(SQLite WAL projection, chmod 0600). W5's board report reconciles from the JSONL alone.

## Modal (fulfilment) — NOT run here
W4 builds + validates AI-generated automations in an ephemeral Modal sandbox
(image recipe: `.context/research/modal-sandbox-image.md`). Build once with `modal deploy image.py`.
No Modal creds in this environment, so it is not deployed/run here.

## Tools (10) + hooks (2)
W1-W3 (`tools_fiverr.py`): `pat_scan_opportunities`, `pat_score_opportunity`, `pat_create_gig`,
`pat_send_offer`, `pat_poll_inbox`, `pat_reply_thread`, `pat_download_attachment`,
`pat_upload_deliverable`. W4 (`modal_fulfil.py`): `pat_fulfil_in_modal`. W5 (`report.py`):
`pat_board_report`. Hooks: `pre_tool_call` Risk-Governor + `post_tool_call` event mirror.
Outbound buyer-facing tools (`pat_send_offer`/`pat_reply_thread`/`pat_create_gig`/
`pat_upload_deliverable`) require **`humanized: true`** — the guard blocks un-humanized copy.

## Verify
```bash
python3 -m py_compile *.py        # all modules compile
HERMES_PLUGINS_DEBUG=1 hermes plugins list 2>&1 | grep -i passive   # error=None, source=user
```
