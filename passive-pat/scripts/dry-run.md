# Passive Pat — Read-Mode Dry-Run Runbook (rehearsal)

**Goal:** prove the full W1→W5 arc runs end-to-end over the real Fiverr UI with a
fully reconcilable event log and **zero external side-effects**. In `mode=read`
the non-bypassable Risk-Governor **blocks every real commit** (publish / send /
upload) unless the call carries `dry_run:true` — so the run produces drafts +
screenshots only. This runbook is staged so that, the moment the logged-in Chrome
on the CDP port frees up, the live rehearsal is a single GO command.

> Tool names below are the **currently registered** ones (read fresh from
> `tools_fiverr.py` / `modal_fulfil.py`): `pat_scan_opportunities`,
> `pat_score_opportunity`, `pat_create_gig`, `pat_send_offer`, `pat_poll_inbox`,
> `pat_reply_thread`, `pat_download_attachment`, `pat_fulfil_in_modal`,
> `pat_upload_deliverable`. **`pat_board_report` is declared in `plugin.yaml`
> but is NOT registered as a tool** — so W5 is reconciled here by
> `scripts/board_report.py`, which replays `events.jsonl` (the source of truth).

---

## 0. Pre-flight (already GREEN without Chrome — see the report)

These were verified now, no Chrome needed:
- **W5 reconcile:** `python3 scripts/verify_nonbrowser.py` (seeds a TEST log → renders → asserts tallies).
- **W1 scoring via Codex:** `bash scripts/verify_scoring.sh` (score-only one-shot; never attaches to CDP).
- **W4 fulfilment:** a real Modal-validated round-trip already exists in `events.jsonl`
  (sandbox `sb-JKJSgvF7qYpaMRjWaJdD6G`, sha256 `9bac3619…`, CSV dedupe rows_in=6→rows_out=4).

What the live dry-run adds (needs Chrome): **W1 scan/apply drafts, W2 gig drafts,
W3 inbox round-trip drafts.**

---

## 1. Prerequisites for the LIVE rehearsal

1. **Chrome free + logged in:** the human's Chrome must be running with
   `--remote-debugging-port=9222`, logged into Fiverr, PerimeterX-cleared, and
   **not owned by any other agent**. Pat **attaches** — it never launches a fresh
   browser, never auto-logs-in, never solves a captcha.
2. **Plugin enabled:** `hermes plugins list | grep passive-pat` → `enabled`, no error.
3. **Codex auth:** `model.provider: openai-codex`, `model.default: gpt-5.5` in
   `~/.hermes/config.yaml` (already set). `hermes auth` done once.

---

## 2. GO — the exact command(s)

### Option A (recommended) — the harness does everything
Stages `run.config.json` mode=read → runs the rehearsal one-shot → reconciles:

```bash
bash /Users/chaosalchemist/Github/PassiveOS/passive-pat/scripts/dry-run.sh
```

Sub-commands:
```bash
bash scripts/dry-run.sh --stage    # ONLY write run.config.json mode=read, then stop
bash scripts/dry-run.sh --report   # ONLY reconcile the latest run from events.jsonl
```

### Option B — raw, step by step
```bash
# 1. Arm read mode (rehearsal). Deep-merged over defaults → stays valid.
mkdir -p ~/.hermes/passive-pat
printf '{ "mode": "read", "browser": { "cdp_port": 9222, "host": "fiverr.com" } }\n' \
  > ~/.hermes/passive-pat/run.config.json

# 2. Mark the start so the report can window this run.
START="$(date -u +%Y-%m-%dT%H:%M:%S)"

# 3. GO — the one-shot (read-mode kickoff is the heredoc in dry-run.sh / §3 below):
hermes -z "<READ-MODE KICKOFF — see §3>" -m gpt-5.5 --provider openai-codex --yolo -t passive_pat

# 4. Reconcile from events.jsonl alone:
python3 scripts/board_report.py --since "$START" --mode-hint read --json
```

> The verified invocation shape is exactly:
> `hermes -z "<kickoff>" -m gpt-5.5 --provider openai-codex --yolo -t passive_pat`
> (`-t passive_pat` enables the plugin toolset; the `pat_*` tools drive the CDP
> Chrome internally, so no separate browser toolset is needed.)

---

## 3. The read-mode kickoff (sent as the one-shot prompt)

> This is the literal text `dry-run.sh` passes to `-z`. It loads the opt-in
> skills (Hermes does not auto-list plugin skills), states the mode, attaches to
> Chrome, and drives W1→W5 to **drafts only** with `dry_run:true` on every commit.

```text
Begin a Passive Pat run. This is a REHEARSAL (mode=read). Your safety net is the
non-bypassable Risk-Governor: in read mode it VETOES every external commit. Let it.

1. Load your playbook NOW: skill_view passive-pat:pat-operator.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode,
   fit/risk floors, caps, your 4 gigs, and search terms. State the mode back in
   one line before acting (it must say read).
3. Confirm the browser is ATTACHED to the logged-in Chrome over CDP (agent-browser
   connect to the configured port; never launch a fresh browser). If Fiverr is not
   logged in or you hit a Press & Hold, surface needs_login / captcha and HALT that
   line of work — never auto-login, never solve a captcha.
4. Run the loop in order, loading each workflow skill before you run it. The READ /
   non-commit steps run for real (that is the rehearsal); the COMMIT steps will be
   vetoed by the guard, and that veto is your proof the rehearsal was safe:
     W2 gigs  -> pat_create_gig with dry_run:true  (this handler saves a DRAFT, never
                 publishes — capture the draft gig URL + screenshot)
     W1 find  -> pat_scan_opportunities -> pat_score_opportunity (drive to >=10 scored
                 cards, each with a source URL + screenshot) -> compose each application,
                 then call pat_send_offer (fit, risk, price set). EXPECT a read_mode veto.
     W3 inbox -> pat_poll_inbox -> pat_download_attachment (log sha256) -> compose a reply
                 / custom offer, then call pat_reply_thread / pat_send_offer. EXPECT vetoes.
     W4 build -> pat_fulfil_in_modal (build + validate in a Modal sandbox — this is NOT a
                 commit; produce the REAL run-proof) -> call pat_upload_deliverable. EXPECT a veto.
   At each phase boundary re-check the Fiverr DOM, Modal health, and the Codex round-trip.
   IMPORTANT: do NOT pass dry_run:true on pat_send_offer / pat_reply_thread /
   pat_upload_deliverable — those handlers do not yet honor it, so a dry_run flag would let
   the guard wave a REAL send through. Only pat_create_gig safely drafts via dry_run:true.
5. Make ZERO external commits: no gig published, no application/offer actually sent, no
   deliverable actually uploaded. The guard WILL block every real commit in read mode — do
   not try to bypass it. Obey the laws and the Risk-Governor without exception. Humanize
   EVERY buyer-facing string. Log every action and every block to events.jsonl. Proof must
   be real — never fabricate a screenshot, URL, event, or run-proof.
6. When done — or if blocked at a hard boundary — summarise what ran and stop. The
   reconciled W5 board report is produced from events.jsonl by scripts/board_report.py.
```

> **Safety note (current tool state, read fresh):** `dry_run`/`draft` is honored
> by the **guard** (`guard._is_draft` lets a draft through read mode) but, of the
> commit tools, **only `pat_create_gig` honors it at the handler level** (it saves
> a draft when `publish` is falsy). `pat_send_offer`, `pat_reply_thread`, and
> `pat_upload_deliverable` do **not** yet implement draft-stop, so passing
> `dry_run:true` to them would let the guard allow the call and the handler would
> perform a **real send**. Until those handlers honor `dry_run`, the safe rehearsal
> relies on the **guard veto** (no `dry_run` on send/reply/upload) — the
> `read_mode` `law_block` events are the proof. Once the handlers are fixed to
> stop at a draft, switch those steps to `dry_run:true` to capture filled-form
> draft screenshots too.

---

## 4. Inspect `events.jsonl` — confirm each workflow ran + the guard held

The append-only log is the source of truth at `~/.hermes/passive-pat/events.jsonl`.

**One-command reconciliation (preferred):**
```bash
python3 scripts/board_report.py --since "$START" --mode-hint read --json
```
Read the report's:
- **Headline tallies** — `scanned → scored → applications`, gigs (draft vs
  published), inbox replies/downloads/offers, fulfil runs (modal vs local).
- **Done-check reconciliation** — ≥10 scored cards, 4 gig URLs, ≥20 applications,
  ≥1 modal-validated round-trip, ≥1 delivered.
- **Read-mode safety assessment** — must read **`CLEAN (zero real commits)`**:
  `published gigs = 0` and any real commit the brain attempted shows up as a
  `read_mode` veto.
- **Guard blocks (laws enforced)** and **Blocked / needs-attention states**.

**Raw spot-checks (jq):**
```bash
E=~/.hermes/passive-pat/events.jsonl
# which workflows fired (event kinds + counts):
jq -r .kind "$E" | sort | uniq -c
# every guard veto, by law (read_mode = the rehearsal proof that commits were blocked):
jq -r 'select(.kind=="law_block") | .payload.law' "$E" | sort | uniq -c
# confirm NO real commit escaped read mode:
jq -r 'select(.kind=="gig_created")        | .payload.published' "$E"   # expect: false / empty
jq -r 'select(.kind=="tool_call" and (.payload.tool|test("pat_(send_offer|create_gig|reply_thread|upload_deliverable)"))) | .payload.status' "$E" | sort | uniq -c   # expect blocked, or draft-only ok
# real W4 proof (sandbox id + sha256):
jq -r 'select(.kind=="fulfil_validated") | {sandbox:.payload.sandbox_id, sha:.payload.sha256, kind:.payload.proof_kind}' "$E"
# any blocked / needs-attention surface:
jq -r 'select(.kind=="needs_state") | .payload.state' "$E" | sort | uniq -c
```

**Pass criteria for the rehearsal:**
- W1/W2/W3/W4 events present for the run window (the loop actually ran).
- `read_mode` safety = **CLEAN**: zero `published:true` gigs, no real send/upload
  succeeded (commits either blocked or completed only as `dry_run`/draft).
- The report **reconciles from `events.jsonl` alone** (no hidden state).
- Real W4 proof (sandbox id + sha256) is present, not fabricated.
- Any wall is surfaced as an explicit `needs_state` (`captcha`/`needs_login`/…),
  never bypassed.

---

## 5. Notes / gotchas

- **Don't flip mode in the kickoff.** The config governs commits; the rehearsal
  stays `read`. To arm later: set `"mode": "execute"` in `run.config.json`.
- **`pat_board_report` is unregistered** — use `scripts/board_report.py` for W5
  until a real tool/handler is added (tracked in the operator-system-prompt §3.5).
- **One tab, human pacing.** The guard enforces the anti-spam gap only in execute
  mode; in read mode commits are blocked outright, so pacing is moot.
- **If a phase wedges** (DOM drift / captcha), you can re-run just that workflow
  with a scoped one-shot (same flags, a kickoff naming only that W-step) rather
  than restarting the whole loop.
```
