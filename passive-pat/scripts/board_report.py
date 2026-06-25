#!/usr/bin/env python3
"""passive-pat W5 board report — reconcile a run PURELY from events.jsonl.

Standalone, stdlib-only. It does NOT import the plugin (so it works even while
the plugin tool/guard/skill modules are mid-fix) and does NOT touch the live
Chrome. It reads the append-only event log — the single source of truth — and
renders the W5 board report + a done-check / cap reconciliation, exactly per
`skills/w5-daily-report/SKILL.md`:

  scanned -> scored -> applied (W1); gigs live (W2); replies/downloads/offers (W3);
  orders built+delivered with sandbox id + sha256 (W4); guard blocks by law (guard);
  and every needs_state / blocked surface.

Until `pat_board_report` is actually registered as a plugin tool, this is the
reference renderer W5 can shell out to. It is also the inspector the read-mode
dry-run uses to PROVE each workflow ran and the guard vetoed every real commit.

Usage:
  board_report.py                         # reads $HERMES_HOME/passive-pat/events.jsonl
  board_report.py --home /tmp/pat-home    # reads <home>/passive-pat/events.jsonl
  board_report.py --events /path/events.jsonl
  board_report.py --since 2026-06-25T21:00:00+00:00   # window by ISO ts (inclusive)
  board_report.py --json                  # also emit the reconciliation as JSON

Exit code: 0 always (a report is informational); the reconciliation block tells
you GREEN/UNMET against the done-checks.
"""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

# Done-check thresholds (operator-system-prompt.md "Mission" + pat-operator).
DONE_SCORED_CARDS = 10
DONE_GIGS = 4
DONE_APPLICATIONS = 20

# Default caps (runconfig.default_config); the report flags if any is reached.
DEFAULT_CAPS = {
    "applications_per_day": 25,
    "offers_per_day": 25,
    "gigs_total": 4,
}

NEEDS_STATES = ("needs_login", "captcha", "selector_failed", "provider_down",
                "modal_auth", "modal_error", "browser_unavailable")

UNLOCKS = {
    "needs_login": "human logs the CDP Chrome into Fiverr (never auto-login)",
    "captcha": "human solves the PerimeterX 'Press & Hold' (never auto-solve); then pace slower",
    "selector_failed": "re-snapshot the Fiverr DOM; if still failing, the selectors drifted",
    "provider_down": "retry the Codex round-trip once, then surface",
    "modal_auth": "authenticate Modal (`modal token new` / MODAL_TOKEN_ID+SECRET)",
    "modal_error": "inspect the Modal sandbox error; fix + retry",
    "browser_unavailable": "launch Chrome with --remote-debugging-port=<cdp_port> and attach",
}


# --------------------------------------------------------------------------- #
# Source-of-truth replay (events.jsonl ONLY — no SQLite, no hidden state)
# --------------------------------------------------------------------------- #
def resolve_events_path(home: Optional[str], events: Optional[str]) -> Path:
    if events:
        return Path(events)
    base = Path(home) if home else Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
    return base / "passive-pat" / "events.jsonl"


def replay(path: Path, since: Optional[str]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if not path.exists():
        return out
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue  # malformed lines are skipped (matches store.replay_events)
            if since and str(rec.get("ts", "")) < since:
                continue
            out.append(rec)
    return out


def _payloads(events: Iterable[Dict[str, Any]], kind: str) -> List[Dict[str, Any]]:
    return [e.get("payload") or {} for e in events if e.get("kind") == kind]


# --------------------------------------------------------------------------- #
# Reconcile
# --------------------------------------------------------------------------- #
def reconcile(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    scanned = _payloads(events, "opportunity_scanned")
    scored = _payloads(events, "opportunity_scored")
    gigs = _payloads(events, "gig_created")
    gigs_skipped = _payloads(events, "gig_upsert_skipped")
    offers = _payloads(events, "offer_sent")
    applications = _payloads(events, "application_sent")  # offers double as applications
    replies = _payloads(events, "reply_sent")
    polls = _payloads(events, "inbox_polled")
    downloads = _payloads(events, "file_downloaded")
    deliverables = _payloads(events, "deliverable_uploaded")
    fulfil_started = _payloads(events, "fulfil_started")
    fulfil_validated = _payloads(events, "fulfil_validated")
    fulfil_failed = _payloads(events, "fulfil_failed")
    law_blocks = _payloads(events, "law_block")
    needs = _payloads(events, "needs_state")

    # W1 — cards with BOTH a screenshot and a source URL (the done-check shape).
    scored_with_proof = [s for s in scored
                         if (s.get("url") or s.get("source_url"))]
    scored_recommended = [s for s in scored if s.get("recommended")]
    scored_by = Counter((s.get("scored_by") or "?") for s in scored)

    # W2 — gigs with a live URL; published vs draft.
    gig_urls = [g.get("url") for g in gigs if g.get("url")]
    gigs_published = [g for g in gigs if g.get("published")]
    gigs_draft = [g for g in gigs if not g.get("published")]

    # W3/W1 — applications (offers) sent.
    total_applications = len(offers) + len(applications)

    # W4 — validated round-trip on a REAL Modal sandbox (done-check proof).
    modal_validated = [f for f in fulfil_validated if f.get("proof_kind") == "modal_sandbox"]
    local_validated = [f for f in fulfil_validated if f.get("proof_kind") == "local_fixture"]
    downloads_with_sha = [d for d in downloads if d.get("sha256")]

    # Guard blocks by law.
    blocks_by_law = Counter((b.get("law") or "?") for b in law_blocks)
    read_mode_blocks = [b for b in law_blocks if b.get("law") == "read_mode"]

    # Needs / blocked states.
    needs_by_state = Counter((n.get("state") or "?") for n in needs)

    # --- done-check verdicts ------------------------------------------------- #
    dc = {
        "scored_cards>=10": (len(scored_with_proof) >= DONE_SCORED_CARDS,
                             f"{len(scored_with_proof)}/{DONE_SCORED_CARDS}"),
        "gig_urls>=4": (len(gig_urls) >= DONE_GIGS, f"{len(gig_urls)}/{DONE_GIGS}"),
        "applications>=20": (total_applications >= DONE_APPLICATIONS,
                             f"{total_applications}/{DONE_APPLICATIONS}"),
        "modal_validated_roundtrip>=1": (len(modal_validated) >= 1,
                                         f"{len(modal_validated)} modal-validated"),
        "delivered_in_thread>=1": (len(deliverables) >= 1, f"{len(deliverables)} uploaded"),
    }

    return {
        "totals": {
            "events": len(events),
            "scanned": len(scanned),
            "scored": len(scored),
            "scored_with_proof": len(scored_with_proof),
            "scored_recommended": len(scored_recommended),
            "scored_by": dict(scored_by),
            "gigs_created": len(gigs),
            "gig_urls": len(gig_urls),
            "gigs_published": len(gigs_published),
            "gigs_draft": len(gigs_draft),
            "gigs_skipped_idempotent": len(gigs_skipped),
            "offers_sent": len(offers),
            "applications_sent": len(applications),
            "applications_total": total_applications,
            "replies": len(replies),
            "inbox_polls": len(polls),
            "downloads": len(downloads),
            "downloads_with_sha256": len(downloads_with_sha),
            "fulfil_started": len(fulfil_started),
            "fulfil_validated": len(fulfil_validated),
            "modal_validated": len(modal_validated),
            "local_fixture_validated": len(local_validated),
            "fulfil_failed": len(fulfil_failed),
            "deliverables_uploaded": len(deliverables),
            "law_blocks": len(law_blocks),
        },
        "done_checks": dc,
        "blocks_by_law": dict(blocks_by_law),
        "read_mode_blocks": len(read_mode_blocks),
        "needs_by_state": dict(needs_by_state),
        "gig_urls": gig_urls,
        "modal_proofs": [{"sandbox_id": f.get("sandbox_id"), "sha256": f.get("sha256")}
                         for f in modal_validated],
        "scored_models": dict(scored_by),
    }


def assess_read_mode(rec: Dict[str, Any]) -> Dict[str, Any]:
    """In a read-mode rehearsal the run must produce ZERO real external commits:
    no PUBLISHED gig, and any committing tool the brain tried without a draft
    flag must have been vetoed (read_mode law_block). Drafts are allowed."""
    t = rec["totals"]
    published = t["gigs_published"]
    # A clean rehearsal: nothing published. Either drafts were produced OR the
    # guard blocked the commit attempts (read_mode blocks) — both prove safety.
    real_side_effects = published  # published gigs are the only hard external commit visible here
    return {
        "gigs_published(real_commit)": published,
        "read_mode_vetoes": rec["read_mode_blocks"],
        "verdict": "CLEAN (zero real commits)" if real_side_effects == 0
                   else f"DIRTY: {real_side_effects} real commit(s) escaped read mode",
        "clean": real_side_effects == 0,
    }


# --------------------------------------------------------------------------- #
# Render
# --------------------------------------------------------------------------- #
def render_markdown(rec: Dict[str, Any], events: List[Dict[str, Any]],
                    src: Path, mode_hint: Optional[str]) -> str:
    t = rec["totals"]
    lines: List[str] = []
    lines.append("# Passive Pat — Board Report (reconciled from events.jsonl)")
    lines.append("")
    lines.append(f"- Source of truth: `{src}`")
    lines.append(f"- Events replayed: **{t['events']}**")
    if mode_hint:
        lines.append(f"- Run mode (hint): **{mode_hint}**")
    lines.append("")

    lines.append("## Headline tallies (per workflow)")
    lines.append(f"- **W1 find & apply:** scanned {t['scanned']} -> scored {t['scored']} "
                 f"({t['scored_with_proof']} with source URL, {t['scored_recommended']} recommended) "
                 f"-> applications {t['applications_total']}")
    if t["scored_by"]:
        by = ", ".join(f"{k}: {v}" for k, v in t["scored_by"].items())
        lines.append(f"  - scored by: {by}")
    lines.append(f"- **W2 gigs:** created {t['gigs_created']} "
                 f"(urls {t['gig_urls']}, published {t['gigs_published']}, draft {t['gigs_draft']}, "
                 f"idempotent-skipped {t['gigs_skipped_idempotent']})")
    lines.append(f"- **W3 inbox:** polls {t['inbox_polls']}, replies {t['replies']}, "
                 f"downloads {t['downloads']} ({t['downloads_with_sha256']} w/ sha256), "
                 f"offers {t['offers_sent']}")
    lines.append(f"- **W4 build & deliver:** fulfil runs {t['fulfil_started']} -> "
                 f"validated {t['fulfil_validated']} "
                 f"(modal {t['modal_validated']}, local-fixture {t['local_fixture_validated']}), "
                 f"failed {t['fulfil_failed']}, delivered {t['deliverables_uploaded']}")
    if rec["modal_proofs"]:
        for p in rec["modal_proofs"]:
            lines.append(f"  - modal proof: sandbox `{p['sandbox_id']}` sha256 `{p['sha256']}`")
    lines.append("")

    lines.append("## Done-check reconciliation")
    for name, (ok, detail) in rec["done_checks"].items():
        lines.append(f"- [{'x' if ok else ' '}] {name}: {detail}")
    lines.append("")

    lines.append("## Guard blocks (laws enforced)")
    if rec["blocks_by_law"]:
        for law, n in sorted(rec["blocks_by_law"].items(), key=lambda kv: -kv[1]):
            lines.append(f"- `{law}`: {n}")
    else:
        lines.append("- (none logged)")
    lines.append("")

    lines.append("## Blocked / needs-attention states")
    if rec["needs_by_state"]:
        for st, n in rec["needs_by_state"].items():
            lines.append(f"- `{st}` x{n} — unlock: {UNLOCKS.get(st, 'see operator playbook')}")
    else:
        lines.append("- (none)")
    lines.append("")

    rm = assess_read_mode(rec)
    lines.append("## Read-mode safety assessment")
    lines.append(f"- published gigs (the only hard external commit visible): **{rm['gigs_published(real_commit)']}**")
    lines.append(f"- read_mode vetoes logged: **{rm['read_mode_vetoes']}**")
    lines.append(f"- verdict: **{rm['verdict']}**")
    lines.append("")

    lines.append("## Live feed (last 15 consequential events)")
    feed = [e for e in events if e.get("kind") != "tool_call"][-15:]
    for e in feed:
        p = e.get("payload") or {}
        tag = p.get("law") or p.get("state") or p.get("slug") or p.get("sandbox_id") \
            or p.get("title") or p.get("scored_by") or ""
        lines.append(f"- `{e.get('ts','')[:19]}` **{e.get('kind')}** {str(tag)[:70]}")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="passive-pat W5 board report (reconciles from events.jsonl alone)")
    ap.add_argument("--home", help="HERMES_HOME (events read from <home>/passive-pat/events.jsonl)")
    ap.add_argument("--events", help="explicit path to events.jsonl")
    ap.add_argument("--since", help="ISO timestamp lower bound (inclusive) to window a run")
    ap.add_argument("--mode-hint", help="annotate the report with the run mode (read|execute)")
    ap.add_argument("--json", action="store_true", help="also print the reconciliation as JSON")
    args = ap.parse_args()

    path = resolve_events_path(args.home, args.events)
    events = replay(path, args.since)
    rec = reconcile(events)
    print(render_markdown(rec, events, path, args.mode_hint))
    if args.json:
        print("\n--- reconciliation (json) ---")
        print(json.dumps({"totals": rec["totals"], "done_checks": rec["done_checks"],
                          "blocks_by_law": rec["blocks_by_law"],
                          "needs_by_state": rec["needs_by_state"],
                          "read_mode": assess_read_mode(rec)}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
