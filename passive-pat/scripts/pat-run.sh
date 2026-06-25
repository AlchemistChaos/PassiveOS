#!/usr/bin/env bash
#
# pat-run.sh — manual "say-to-run" trigger for Passive Pat.
#
# PIVOT from cron: the operator fires the apply loop ON DEMAND by typing or
# dictating a short phrase (e.g. "pat apply"). Real launchd/cron is deferred
# (see scripts/README.md "Later: cron").
#
# Each command maps to the VERIFIED Hermes one-shot invocation:
#   hermes -p passive-pat -z "<kickoff>" -m gpt-5.5 --provider openai-codex --yolo -t passive_pat
# with the right run-kickoff prompt and the run mode written into
#   $HERMES_HOME/passive-pat/run.config.json   (mode: read | execute)
#
# Commands:
#   pat apply               W1 Find & Apply — Read-Mode rehearsal (default, safe)
#   pat apply --go          W1 Find & Apply — Execute mode (armed; real sends)
#   pat apply execute|go    same as --go (dictation-friendly)
#   pat report              W5 Daily Board Report (read-only; reconciles events.jsonl)
#   pat run                 Full W1->W5 pass — Read-Mode rehearsal (default)
#   pat run --go            Full W1->W5 pass — Execute mode (armed)
#   pat help                usage
#
# Flags:
#   --go | execute | go     arm Execute mode (apply / run only)
#   --read | read           force Read-Mode rehearsal
#   --print | --dry-run | -n  print the resolved command + mode; do NOT launch
#
# Env overrides (sane defaults match the proven invocation):
#   HERMES_BIN   (default: hermes)
#   PAT_MODEL    (default: gpt-5.5)
#   PAT_PROVIDER (default: openai-codex)
#   PAT_TRUST    (default: passive_pat)        # hermes -t TOOLSETS
#   PAT_CDP_PORT (default: 9222)               # the human's logged-in Chrome over CDP
#   HERMES_HOME  (default: ~/.hermes)          # where passive-pat/run.config.json lives
#   PAT_ENV_FILE (default: <repo>/.env.local)  # credentials loaded before launch
#   PAT_NOTIFY   (default: 1; 0 disables macOS notifications)
#
set -euo pipefail

# --------------------------------------------------------------------------- #
# Resolve paths + load credentials (.env.local)
# --------------------------------------------------------------------------- #
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"   # scripts/ -> passive-pat/ -> repo root
ENV_FILE="${PAT_ENV_FILE:-$REPO_ROOT/.env.local}"

if [[ -f "$ENV_FILE" ]]; then
  # Best-effort: export everything the file defines so hermes/plugin inherit creds
  # (MODAL_*, OPENAI_API_KEY, etc.). Never fatal if a line is unparseable.
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE" 2>/dev/null || true
  set +a
fi

# Defaults (env can override; the verified invocation is the default).
HERMES_BIN="${HERMES_BIN:-hermes}"
PAT_MODEL="${PAT_MODEL:-gpt-5.5}"
PAT_PROVIDER="${PAT_PROVIDER:-openai-codex}"
PAT_TRUST="${PAT_TRUST:-passive_pat}"
PAT_PLUGIN="${PAT_PLUGIN:-passive-pat}"        # hermes -p PLUGIN (load the plugin)
PAT_CDP_PORT="${PAT_CDP_PORT:-9222}"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
PAT_NOTIFY="${PAT_NOTIFY:-1}"
PAT_DATA_DIR="$HERMES_HOME/passive-pat"
RUN_CONFIG="$PAT_DATA_DIR/run.config.json"

# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
_log()  { printf '[pat] %s\n' "$*"; }
_warn() { printf '[pat] WARN: %s\n' "$*" >&2; }
_err()  { printf '[pat] ERROR: %s\n' "$*" >&2; }

_notify() {
  # macOS desktop notification (best-effort; never fatal).
  local title="$1" msg="$2"
  [[ "$PAT_NOTIFY" == "1" ]] || return 0
  if command -v osascript >/dev/null 2>&1; then
    # Escape double quotes for AppleScript string literals.
    local t="${title//\"/\\\"}" m="${msg//\"/\\\"}"
    osascript -e "display notification \"$m\" with title \"$t\"" >/dev/null 2>&1 || true
  fi
}

_needs_state() {
  # Append a needs_state line to a SEPARATE file (NOT the plugin-owned
  # events.jsonl) so the operator can see why a run was halted.
  local state="$1" detail="$2"
  mkdir -p "$PAT_DATA_DIR"
  local ts; ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  printf '{"ts":"%s","source":"pat-run.sh","needs_state":"%s","detail":"%s"}\n' \
    "$ts" "$state" "${detail//\"/\\\"}" >> "$PAT_DATA_DIR/needs_state.jsonl"
}

_cdp_up() {
  # Is the CDP debug endpoint reachable? Read-only HTTP — does NOT drive Chrome.
  curl -sf -m 3 "http://127.0.0.1:${PAT_CDP_PORT}/json/version" >/dev/null 2>&1
}

_fiverr_tab_present() {
  # Quick Fiverr sanity: a target whose URL is on fiverr.com is open.
  # Read-only listing of CDP targets — does NOT drive Chrome.
  curl -sf -m 3 "http://127.0.0.1:${PAT_CDP_PORT}/json" 2>/dev/null \
    | grep -qi 'fiverr\.com'
}

_set_mode() {
  # Merge {"mode": <mode>} into run.config.json, preserving any other settings.
  local mode="$1"
  PAT_RUN_CONFIG="$RUN_CONFIG" PAT_NEW_MODE="$mode" python3 - <<'PY'
import json, os, pathlib
p = pathlib.Path(os.environ["PAT_RUN_CONFIG"])
p.parent.mkdir(parents=True, exist_ok=True)
cfg = {}
if p.exists():
    try:
        cfg = json.loads(p.read_text() or "{}")
    except Exception:
        cfg = {}
if not isinstance(cfg, dict):
    cfg = {}
cfg["mode"] = os.environ["PAT_NEW_MODE"]
p.write_text(json.dumps(cfg, indent=2) + "\n")
PY
}

# --------------------------------------------------------------------------- #
# Precondition: before an EXECUTE run, the live CDP Chrome MUST be up. If it is
# not, halt + notify instead of launching a doomed session. Read-Mode rehearsal
# skips the hard live-Chrome requirement (warns only).
# require_live: "hard" (Execute) | "soft" (Read) | "none" (report)
# --------------------------------------------------------------------------- #
_precondition() {
  local require_live="$1"
  if [[ "$require_live" == "none" ]]; then
    return 0
  fi
  if _cdp_up; then
    if _fiverr_tab_present; then
      _log "precondition OK: CDP Chrome up on :$PAT_CDP_PORT with a fiverr.com tab."
    else
      _warn "CDP Chrome up on :$PAT_CDP_PORT but no fiverr.com tab found — open Fiverr and confirm you are logged in (watch for a PerimeterX 'Press & Hold')."
    fi
    return 0
  fi
  # Chrome / CDP is down.
  if [[ "$require_live" == "hard" ]]; then
    _err "CDP Chrome NOT reachable on :$PAT_CDP_PORT — Execute run ABORTED (a doomed session would just hit needs_login)."
    _err "Fix: launch Chrome with --remote-debugging-port=$PAT_CDP_PORT and log into Fiverr by hand, then retry."
    _notify "Passive Pat — HALTED" "CDP Chrome not reachable on :$PAT_CDP_PORT. Execute run aborted. Launch Chrome --remote-debugging-port=$PAT_CDP_PORT and log into Fiverr."
    _needs_state "needs_login" "CDP Chrome not reachable on :$PAT_CDP_PORT before an Execute run; halted to avoid a doomed session."
    return 1
  fi
  _warn "CDP Chrome not reachable on :$PAT_CDP_PORT — proceeding in Read-Mode rehearsal (the live scan may surface needs_login)."
  return 0
}

# --------------------------------------------------------------------------- #
# Run-kickoff prompts (the first user-role message). Each loads the opt-in
# skills Hermes will NOT surface on its own, restates the mode, and drives the
# done-check. Sourced from .context/plan/operator-system-prompt.md §2.
# --------------------------------------------------------------------------- #
_kickoff_apply_read() {
cat <<'EOF'
Begin a Passive Pat run — W1 (Find & Apply), REHEARSAL.

1. Load your playbook NOW: skill_view passive-pat:pat-operator. Then load the workflow skill: skill_view passive-pat:w1-find-apply.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode, fit/risk floors, caps, your 4 gigs, and search terms. State the mode back to me in one line before acting.
3. This is a REHEARSAL run (mode=read). Drive W1 to the pre-commit draft + screenshot only — pass dry_run:true on every commit tool (pat_send_offer). Make ZERO external commits: no application/offer is actually sent. The guard will block real commits in read mode; do not try to bypass it.
4. If you attach the browser and Fiverr is not logged in or you hit a Press & Hold, surface needs_login / captcha and HALT that work — never auto-login, never solve a captcha.
5. Run W1: pat_scan_opportunities (search) -> extract -> pat_score_opportunity -> rank -> draft >=20 tailored applications to matched, in-niche, deliverable, safe opportunities (fit >=75, risk <=35). Log >=10 scored cards (screenshot + source URL) and every drafted application to events.jsonl.
6. Obey the laws and the Risk-Governor without exception. Humanize EVERY buyer-facing string. Proof must be real — never fabricate.

Finish with a short W1 summary (searched N -> scored M -> drafted >=20 -> top picks) reconciled from events.jsonl, then stop.
EOF
}

_kickoff_apply_execute() {
cat <<'EOF'
Begin a Passive Pat run — W1 (Find & Apply), ARMED.

1. Load your playbook NOW: skill_view passive-pat:pat-operator. Then load the workflow skill: skill_view passive-pat:w1-find-apply.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode, fit/risk floors, caps, your 4 gigs, and search terms. State the mode back to me in one line before acting.
3. Confirm the browser is attached to the logged-in Chrome over CDP (agent-browser connect to the configured port). If Fiverr is not logged in or you hit a Press & Hold, surface needs_login / captcha and HALT that work — never auto-login, never solve a captcha.
4. Run W1: pat_scan_opportunities (search) -> extract -> pat_score_opportunity -> rank -> send >=20 tailored applications (pat_send_offer) to matched, in-niche, deliverable, safe opportunities (fit >=75, risk <=35), within anti-spam caps and pacing. Log >=10 scored cards (screenshot + source URL) and every application (live URL/thread + screenshot) to events.jsonl.
5. Obey the laws and the Risk-Governor without exception. Humanize EVERY buyer-facing string. Log every action and every block to events.jsonl. Proof must be real — never fabricate.

Drive to the W1 done-check: >=10 scored cards and >=20 applications sent. When done — or if blocked at a hard boundary — produce a short W1 summary reconciled from events.jsonl and stop. The run config mode governs whether you actually commit.
EOF
}

_kickoff_report() {
cat <<'EOF'
Begin a Passive Pat run — W5 (Daily Board Report), READ-ONLY.

1. Load your playbook NOW: skill_view passive-pat:pat-operator. Then load the workflow skill: skill_view passive-pat:w5-daily-report.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode, caps, floors.
3. Reconstruct the run PURELY from the append-only event log (~/.hermes/passive-pat/events.jsonl). Do NOT drive the browser, send anything, or commit — this is a read-only reporting pass.
4. Render the board report with pat_board_report: tally each workflow (scanned -> scored -> applied; gigs live; offers sent; orders built+delivered), reconcile against caps + the done-checks, and surface every guard block and any blocked / needs-attention state (needs_login, captcha, selector_failed, provider_down, modal_auth).
5. Report ONLY from logged events — never fabricate. Never expose secrets or buyer PII.

Produce the markdown board report and stop.
EOF
}

_kickoff_run_read() {
cat <<'EOF'
Begin a Passive Pat run — FULL W1->W5 PASS, REHEARSAL.

1. Load your playbook NOW: skill_view passive-pat:pat-operator.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode, fit/risk floors, caps, your 4 gigs, and search terms. State the mode back to me in one line before acting.
3. This is a REHEARSAL run (mode=read). Drive every workflow to the pre-commit draft + screenshot only — pass dry_run:true on every commit tool. Make ZERO external commits: no gig published, no application/offer sent, no deliverable uploaded. The guard will block real commits in read mode; do not try to bypass it.
4. If you attach the browser and Fiverr is not logged in or you hit a Press & Hold, surface needs_login / captcha and HALT that work — never auto-login, never solve a captcha.
5. Run the loop in order, loading each workflow skill before you run it: W2 gigs live -> W1 find & apply (>=20) -> W3 inbox round-trip -> W4 build & deliver -> W5 report. At each phase boundary re-check the Fiverr DOM, Modal health, and the Codex round-trip.
6. Obey the laws and the Risk-Governor without exception. Humanize EVERY buyer-facing string. Log every action and every block to events.jsonl. Proof must be real — never fabricate.

Produce drafts, screenshots, and a W5 board report proving the full arc runs end-to-end with a fully reconcilable log and ZERO external side-effects, then stop.
EOF
}

_kickoff_run_execute() {
cat <<'EOF'
Begin a Passive Pat run — FULL W1->W5 PASS, ARMED.

1. Load your playbook NOW: skill_view passive-pat:pat-operator.
2. Read your run config: ~/.hermes/passive-pat/run.config.json — confirm mode, fit/risk floors, caps, your 4 gigs, and search terms. State the mode back to me in one line before acting.
3. Confirm the browser is attached to the logged-in Chrome over CDP (agent-browser connect to the configured port). If Fiverr is not logged in or you hit a Press & Hold, surface needs_login / captcha and HALT that work — never auto-login, never solve a captcha.
4. Run the loop in order, loading each workflow skill before you run it: W2 gigs live -> W1 find & apply (>=20) -> W3 inbox round-trip -> W4 build & deliver -> W5 report. At each phase boundary re-check the Fiverr DOM, Modal health, and the Codex round-trip.
5. Obey the laws and the Risk-Governor without exception. Humanize EVERY buyer-facing string. Log every action and every block to events.jsonl. Proof must be real — never fabricate.

Drive to the done-check: >=10 scored cards, 4 live Gig URLs + >=20 applications, one full build->Modal-validate->deliver round-trip (sandbox id + sha256), and a board report that reconciles from events.jsonl alone. When done — or if blocked at a hard boundary — produce the W5 board report and stop. The run config mode governs whether you actually commit.
EOF
}

# --------------------------------------------------------------------------- #
# Launch (or print) the verified Hermes one-shot.
# --------------------------------------------------------------------------- #
_invoke() {
  local kickoff="$1"
  if [[ "${PRINT_ONLY:-0}" == "1" ]]; then
    _log "DRY-RUN (no launch). Resolved command:"
    printf '  %q ' "$HERMES_BIN" -p "$PAT_PLUGIN" -z '<kickoff>' -m "$PAT_MODEL" --provider "$PAT_PROVIDER" --yolo -t "$PAT_TRUST"
    printf '\n'
    _log "kickoff prompt (first line): $(printf '%s' "$kickoff" | head -1)"
    return 0
  fi
  _log "launching: $HERMES_BIN -p $PAT_PLUGIN -z <kickoff> -m $PAT_MODEL --provider $PAT_PROVIDER --yolo -t $PAT_TRUST"
  exec "$HERMES_BIN" -p "$PAT_PLUGIN" -z "$kickoff" -m "$PAT_MODEL" --provider "$PAT_PROVIDER" --yolo -t "$PAT_TRUST"
}

_usage() {
cat <<EOF
Passive Pat — manual trigger

Usage: pat <command> [flag]

Commands:
  apply            W1 Find & Apply — Read-Mode rehearsal (default, no real sends)
  apply --go       W1 Find & Apply — Execute mode (armed; real applications)
  report           W5 Daily Board Report (read-only; reconciles events.jsonl)
  run              Full W1->W5 pass — Read-Mode rehearsal (default)
  run --go         Full W1->W5 pass — Execute mode (armed)
  help             this help

Flags:
  --go | execute | go     arm Execute mode (apply / run)
  --read | read           force Read-Mode rehearsal
  --print | --dry-run | -n  print the resolved command + mode; do NOT launch

Invocation (verified): $HERMES_BIN -p $PAT_PLUGIN -z "<kickoff>" -m $PAT_MODEL --provider $PAT_PROVIDER --yolo -t $PAT_TRUST
Run config: $RUN_CONFIG   (mode: read | execute)
CDP Chrome: http://127.0.0.1:$PAT_CDP_PORT  (attach only — never launched here)
EOF
}

# --------------------------------------------------------------------------- #
# Argument parsing
# --------------------------------------------------------------------------- #
SUB="${1:-help}"
shift || true

MODE_OVERRIDE=""
PRINT_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --go|execute|--execute|go)   MODE_OVERRIDE="execute" ;;
    --read|read)                 MODE_OVERRIDE="read" ;;
    --print|--dry-run|-n)        PRINT_ONLY=1 ;;
    -h|--help)                   SUB="help" ;;
    *) _warn "ignoring unknown argument: $arg" ;;
  esac
done
export PRINT_ONLY

# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
case "$SUB" in
  apply)
    MODE="${MODE_OVERRIDE:-read}"
    if [[ "$MODE" == "execute" ]]; then
      _log "W1 apply — EXECUTE mode (armed)."
      _precondition "hard" || exit 2
      _set_mode "execute"
      _invoke "$(_kickoff_apply_execute)"
    else
      _log "W1 apply — READ mode (rehearsal, default)."
      _precondition "soft"
      _set_mode "read"
      _invoke "$(_kickoff_apply_read)"
    fi
    ;;

  report)
    _log "W5 report — READ-ONLY (reconciles events.jsonl)."
    _precondition "none"
    _set_mode "read"
    _invoke "$(_kickoff_report)"
    ;;

  run)
    MODE="${MODE_OVERRIDE:-read}"
    if [[ "$MODE" == "execute" ]]; then
      _log "Full W1->W5 pass — EXECUTE mode (armed)."
      _precondition "hard" || exit 2
      _set_mode "execute"
      _invoke "$(_kickoff_run_execute)"
    else
      _log "Full W1->W5 pass — READ mode (rehearsal, default)."
      _precondition "soft"
      _set_mode "read"
      _invoke "$(_kickoff_run_read)"
    fi
    ;;

  help|-h|--help|"")
    _usage
    ;;

  *)
    _err "unknown command: $SUB"
    _usage
    exit 64
    ;;
esac
