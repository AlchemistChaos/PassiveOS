#!/usr/bin/env bash
# passive-pat — Read-Mode dry-run (rehearsal) GO harness.
#
# WHAT IT DOES
#   1. Stages run.config.json with mode=read (rehearsal: the Risk-Governor blocks
#      every REAL external commit; only drafts + screenshots are produced).
#   2. Runs ONE Hermes one-shot that loads the playbook + each workflow skill and
#      drives W1 -> W5 to pre-commit DRAFTS over the human-logged-in Chrome (CDP).
#   3. Reconciles the run from events.jsonl alone (scripts/board_report.py) and
#      asserts the rehearsal was CLEAN (zero real commits).
#
# !!! THIS DRIVES THE LOGGED-IN CHROME ON THE CONFIGURED CDP PORT (default 9222).
#     Run it ONLY when that Chrome is free (no other agent owns it), is logged
#     into Fiverr, and is PerimeterX-cleared. It NEVER auto-logs-in / solves
#     captchas — it attaches to the human session.
#
# Non-browser checks (W5 reconcile, W1 scoring, W4 proof) do NOT need this — see
# scripts/verify_nonbrowser.py and scripts/verify_scoring.sh.
#
# Usage:
#   scripts/dry-run.sh            # stage config + run the rehearsal + reconcile
#   scripts/dry-run.sh --stage    # ONLY stage run.config.json mode=read, then stop
#   scripts/dry-run.sh --report   # ONLY reconcile the latest run from events.jsonl
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
DATA_DIR="$HOME_DIR/passive-pat"
CONFIG="$DATA_DIR/run.config.json"
EVENTS="$DATA_DIR/events.jsonl"
MODEL="${PAT_MODEL:-gpt-5.5}"
PROVIDER="${PAT_PROVIDER:-openai-codex}"

stage_config() {
  mkdir -p "$DATA_DIR"
  # Minimal override; deep-merged over runconfig.default_config() -> stays valid.
  # mode=read is the safe rehearsal default; cdp_port 9222 = the human Chrome.
  cat > "$CONFIG" <<'JSON'
{
  "mode": "read",
  "browser": { "cdp_port": 9222, "host": "fiverr.com" }
}
JSON
  echo "staged $CONFIG -> mode=read (rehearsal: guard blocks every real commit)"
}

# The read-mode rehearsal kickoff (operator-system-prompt.md 2a + 2b), using the
# CURRENT registered tool names. W5's report is rendered by board_report.py after
# the run (pat_board_report is not a registered tool).
read -r -d '' KICKOFF <<'EOF'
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
   NOTE: dry_run:true is now SAFE on all four commit tools — pat_create_gig,
   pat_send_offer, pat_reply_thread, and pat_upload_deliverable all honor it at the
   handler level (they compose the draft + screenshot and DO NOT send/publish). In
   read mode the Risk-Governor still vetoes any commit lacking a draft flag, so the
   veto remains your proof; passing dry_run:true exercises the draft path instead.
5. Make ZERO external commits: no gig published, no application/offer actually sent, no
   deliverable actually uploaded. The guard WILL block every real commit in read mode — do
   not try to bypass it. Obey the laws and the Risk-Governor without exception. Humanize
   EVERY buyer-facing string. Log every action and every block to events.jsonl. Proof must
   be real — never fabricate a screenshot, URL, event, or run-proof.
6. When done — or if blocked at a hard boundary — summarise what ran and stop. The
   reconciled W5 board report is produced from events.jsonl by scripts/board_report.py.
EOF

case "${1:-}" in
  --stage) stage_config; exit 0 ;;
  --report)
    python3 "$HERE/board_report.py" --mode-hint read --json
    exit 0 ;;
esac

# --- full GO ---------------------------------------------------------------- #
echo "############################################################"
echo "# passive-pat READ-MODE DRY-RUN (rehearsal)"
echo "# This WILL drive the logged-in Chrome on the configured CDP port."
echo "# Ensure that Chrome is FREE, logged into Fiverr, and cleared."
echo "############################################################"
stage_config
START="$(date -u +%Y-%m-%dT%H:%M:%S)"
echo "run start (UTC marker for reconciliation): $START"
echo ""
echo ">> GO: hermes one-shot (read-mode kickoff, plugin + toolset passive_pat)"
hermes -p passive-pat -z "$KICKOFF" -m "$MODEL" --provider "$PROVIDER" --yolo -t passive_pat

echo ""
echo "############################################################"
echo "# RECONCILE (W5) — from events.jsonl alone, windowed to this run"
echo "############################################################"
python3 "$HERE/board_report.py" --since "$START" --mode-hint read --json
