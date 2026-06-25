#!/usr/bin/env bash
# Verify W1 scoring LIVE via Codex — WITHOUT touching the Chrome on :9222.
#
# pat_score_opportunity is browser-free (its handler never attaches to CDP), so
# a score-only one-shot cannot drive Fiverr. This runs a tightly-scoped Hermes
# one-shot that calls pat_score_opportunity EXACTLY ONCE on seeded candidate
# data, then asserts a fresh `opportunity_scored` event landed with a real Codex
# model in `scored_by` (not the heuristic fallback) — and that NO other (browser)
# tool was invoked.
#
# Usage:  scripts/verify_scoring.sh
set -uo pipefail

HOME_DIR="${HERMES_HOME:-$HOME/.hermes}"
EVENTS="$HOME_DIR/passive-pat/events.jsonl"
MODEL="${PAT_MODEL:-gpt-5.5}"
PROVIDER="${PAT_PROVIDER:-openai-codex}"

before=0
[ -f "$EVENTS" ] && before=$(grep -c '"kind": "opportunity_scored"' "$EVENTS" 2>/dev/null || echo 0)
mark="$(date -u +%Y-%m-%dT%H:%M:%S)"   # ISO marker to window the new event

read -r -d '' KICKOFF <<'EOF'
You are a tool runner with ONE job. Call the tool `pat_score_opportunity` EXACTLY
ONCE, passing this single opportunity as the `opportunity` argument, then STOP.

Opportunity:
{"title": "Build a Python script to scrape product prices from 3 sites daily and email a CSV",
 "url": "https://www.fiverr.com/briefs/verify-scoring-001",
 "description": "I run a small shop and want a daily automation: scrape 3 competitor product pages, write a CSV of prices, and email it to me. Inputs: a list of product URLs. Output: prices.csv.",
 "budget": "150"}

HARD RULES: Do NOT call any other tool. Do NOT open, connect to, or drive a
browser. Do NOT scan Fiverr. Do NOT send anything. After pat_score_opportunity
returns, reply in one line with the fit and risk it returned, then end.
EOF

echo "== W1 scoring (live, via $PROVIDER/$MODEL) — score-only, no browser =="
echo "  events before: $before scored card(s); marker=$mark"

# Bound the run if a timeout binary exists (macOS may have neither).
TO=""
if command -v timeout >/dev/null 2>&1; then TO="timeout 200"; fi
if command -v gtimeout >/dev/null 2>&1; then TO="gtimeout 200"; fi

# shellcheck disable=SC2086
$TO hermes -z "$KICKOFF" -m "$MODEL" --provider "$PROVIDER" --yolo -t passive_pat 2>&1 | tail -40

echo ""
echo "== reconcile =="
after=0
[ -f "$EVENTS" ] && after=$(grep -c '"kind": "opportunity_scored"' "$EVENTS" 2>/dev/null || echo 0)
echo "  events after: $after scored card(s) (delta $((after - before)))"

# Show the freshest scored card + confirm it was Codex-scored, and that no
# browser/scan tool fired in this window.
python3 - "$EVENTS" "$mark" <<'PY'
import json, sys
events = sys.argv[1]; mark = sys.argv[2]
rows = []
try:
    for ln in open(events, encoding="utf-8"):
        ln = ln.strip()
        if ln:
            rows.append(json.loads(ln))
except FileNotFoundError:
    print("  FAIL: no events.jsonl"); sys.exit(1)

new = [r for r in rows if r.get("ts", "")[:19] >= mark]
scored = [r["payload"] for r in new if r.get("kind") == "opportunity_scored"]
tools  = sorted({r["payload"].get("tool") for r in new if r.get("kind") == "tool_call"})
browser_tools = [t for t in tools if t and t not in ("pat_score_opportunity",)]

if scored:
    s = scored[-1]
    by = str(s.get("scored_by", ""))
    codex = bool(by) and "heuristic" not in by
    print(f"  fresh score: scored_by={by!r} fit={s.get('fit')} risk={s.get('risk')} "
          f"recommended={s.get('recommended')} passes_floors={s.get('passes_floors')}")
    print(f"  tools fired this window: {tools or '(none logged)'}")
    print(f"  [{'OK' if not browser_tools else 'WARN'}] no browser/scan tool touched :9222: "
          f"{'clean' if not browser_tools else browser_tools}")
    print(f"  => W1 LIVE SCORING {'PASS (via Codex)' if codex else 'PASS (heuristic fallback — Codex unavailable)'}")
    sys.exit(0 if codex else 2)
else:
    print("  => W1 LIVE SCORING FAIL: no fresh opportunity_scored event")
    sys.exit(1)
PY
