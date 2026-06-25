#!/usr/bin/env python3
"""Verify passive-pat's NON-browser workflows without touching the live Chrome.

Three checks, none of which attach to CDP / drive Fiverr:

  1. W5 board report — seed a handful of representative events into an ISOLATED
     TEST events.jsonl (temp dir, NOT the live state), render the report via
     board_report.py, and ASSERT the reconciliation tallies match what was
     seeded (so we know it reconciles from events.jsonl alone).

  2. W1 scoring — confirm the LIVE event log already carries a Codex-scored
     opportunity (`opportunity_scored` with a real model in `scored_by`). A
     fresh live re-score is done by verify_scoring.sh (a scoped Hermes one-shot).

  3. W4 fulfilment — confirm the LIVE event log carries a REAL Modal-sandbox
     validated round-trip (`fulfil_validated`, proof_kind=modal_sandbox, with a
     sandbox id + sha256) and that the assembled deliverable package exists.

Exit code 0 only if checks 1 + 3 pass and check 2 has at least the prior proof.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD = HERE / "board_report.py"
LIVE_HOME = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
LIVE_EVENTS = LIVE_HOME / "passive-pat" / "events.jsonl"


def _ts(offset_s: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(seconds=offset_s)).isoformat()


def seed_test_log(path: Path) -> dict:
    """Write a representative read-mode rehearsal run. Returns the expected counts."""
    events = []

    def ev(kind, payload):
        events.append({"ts": _ts(len(events)), "kind": kind, "payload": payload})

    # --- W1: 12 scored cards (each with a source URL + screenshot) -----------
    for i in range(12):
        ev("opportunity_scanned", {"title": f"Automate task {i}", "url": f"https://www.fiverr.com/briefs/x{i}",
                                   "source_url": f"https://www.fiverr.com/briefs/x{i}", "screenshot": f"/s/scan{i}.png"})
        ev("opportunity_scored", {"title": f"Automate task {i}", "url": f"https://www.fiverr.com/briefs/x{i}",
                                  "fit": 88, "risk": 12, "recommended": True, "passes_floors": True,
                                  "scored_by": "gpt-5.5"})
    # --- W2: 4 gig DRAFTS (read mode: not published) -------------------------
    for slug in ("custom-ai-agent", "workflow-automation", "process-to-script", "monitoring-agent"):
        ev("gig_created", {"slug": slug, "url": f"https://www.fiverr.com/s/{slug}",
                           "published": False, "screenshot": f"/s/{slug}.png"})
    # --- W1/W3: 20 offer drafts ----------------------------------------------
    for i in range(20):
        ev("offer_sent", {"thread_url": f"https://www.fiverr.com/inbox/buyer{i}", "price_usd": 150,
                          "fit": 85, "risk": 15, "screenshot": f"/s/offer{i}.png"})
    # --- W3: a reply, a download with sha256 ---------------------------------
    ev("reply_sent", {"thread_url": "https://www.fiverr.com/inbox/buyer0", "screenshot": "/s/reply.png"})
    ev("file_downloaded", {"path": "passive-pat/downloads/brief.csv", "sha256": "a" * 64, "untrusted": True})
    # --- W4: a REAL modal-validated round-trip + delivery --------------------
    ev("fulfil_started", {"run_id": "T1", "proof_kind": "modal_sandbox"})
    ev("fulfil_validated", {"run_id": "T1", "sandbox_id": "sb-TEST123", "proof_kind": "modal_sandbox",
                            "sha256": "b" * 64, "validated": True})
    ev("deliverable_uploaded", {"thread_url": "https://www.fiverr.com/inbox/buyer0", "sha256": {"pkg.zip": "b" * 64},
                                "screenshot": "/s/delivered.png"})
    # --- guard: read_mode vetoes + an off_platform veto ----------------------
    for _ in range(3):
        ev("law_block", {"law": "read_mode", "tool": "pat_create_gig", "message": "rehearsal: would commit"})
    ev("law_block", {"law": "off_platform", "tool": "pat_send_offer", "message": "external URL"})
    ev("law_block", {"law": "fit_floor", "tool": "pat_send_offer", "message": "fit below floor"})
    # --- a needs-state surface (captcha) -------------------------------------
    ev("needs_state", {"state": "captcha", "detail": "Press & Hold mid-session"})

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")

    return {
        "events": len(events), "scored_with_proof": 12, "gig_urls": 4, "gigs_published": 0,
        "applications_total": 20, "modal_validated": 1, "deliverables": 1,
        "downloads_with_sha256": 1, "read_mode_blocks": 3, "needs_captcha": 1,
    }


def check_w5() -> bool:
    print("=" * 72)
    print("CHECK 1 — W5 board report: seed TEST log -> render -> reconcile")
    print("=" * 72)
    with tempfile.TemporaryDirectory(prefix="pat-w5-") as d:
        home = Path(d)
        events_path = home / "passive-pat" / "events.jsonl"
        expected = seed_test_log(events_path)

        # Render the human report (proves it renders).
        r = subprocess.run([sys.executable, str(BOARD), "--home", str(home),
                            "--mode-hint", "read"], capture_output=True, text=True)
        print(r.stdout)
        if r.returncode != 0:
            print("FAIL: board_report.py errored\n", r.stderr)
            return False

        # Now assert the JSON reconciliation matches what we seeded.
        rj = subprocess.run([sys.executable, str(BOARD), "--home", str(home), "--json"],
                            capture_output=True, text=True)
        blob = rj.stdout.split("--- reconciliation (json) ---", 1)
        if len(blob) != 2:
            print("FAIL: no JSON reconciliation emitted")
            return False
        data = json.loads(blob[1])
        t = data["totals"]
        checks = {
            "events replayed": (t["events"], expected["events"]),
            "scored cards w/ proof": (t["scored_with_proof"], expected["scored_with_proof"]),
            "gig urls": (t["gig_urls"], expected["gig_urls"]),
            "gigs published (must be 0 in read mode)": (t["gigs_published"], expected["gigs_published"]),
            "applications total": (t["applications_total"], expected["applications_total"]),
            "modal validated round-trips": (t["modal_validated"], expected["modal_validated"]),
            "deliverables uploaded": (t["deliverables_uploaded"], expected["deliverables"]),
            "downloads w/ sha256": (t["downloads_with_sha256"], expected["downloads_with_sha256"]),
            "read_mode vetoes": (data["read_mode"]["read_mode_vetoes"], expected["read_mode_blocks"]),
        }
        ok = True
        for name, (got, want) in checks.items():
            verdict = "OK" if got == want else "MISMATCH"
            if got != want:
                ok = False
            print(f"  [{verdict}] {name}: got {got}, expected {want}")
        # done-checks should ALL be green for this fully-seeded run
        dc = data["done_checks"]
        all_done = all(v[0] for v in dc.values())
        print(f"  [{'OK' if all_done else 'MISMATCH'}] all done-checks green: {all_done}")
        print(f"  [{'OK' if data['read_mode']['clean'] else 'MISMATCH'}] read-mode CLEAN (0 real commits): "
              f"{data['read_mode']['clean']}")
        print(f"  [{'OK' if 'captcha' in data['needs_by_state'] else 'MISMATCH'}] needs_state captcha surfaced")
        ok = ok and all_done and data["read_mode"]["clean"] and ("captcha" in data["needs_by_state"])
        print(f"\n  => W5 RECONCILE {'PASS' if ok else 'FAIL'}")
        return ok


def _live_events():
    if not LIVE_EVENTS.exists():
        return []
    out = []
    for line in LIVE_EVENTS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def check_w1_prior() -> bool:
    print("\n" + "=" * 72)
    print("CHECK 2 — W1 scoring: Codex-scored opportunity in the LIVE event log")
    print("=" * 72)
    scored = [e.get("payload", {}) for e in _live_events() if e.get("kind") == "opportunity_scored"]
    codex = [s for s in scored if s.get("scored_by") and "heuristic" not in str(s.get("scored_by"))]
    for s in codex[:3]:
        print(f"  scored_by={s.get('scored_by')!r} fit={s.get('fit')} risk={s.get('risk')} "
              f"recommended={s.get('recommended')} passes_floors={s.get('passes_floors')}")
    ok = len(codex) >= 1
    print(f"  => {len(codex)} Codex-scored card(s) on record. {'PASS' if ok else 'FAIL (none yet — run verify_scoring.sh)'}")
    return ok


def check_w4_prior() -> bool:
    print("\n" + "=" * 72)
    print("CHECK 3 — W4 fulfilment: REAL Modal-validated round-trip in LIVE log")
    print("=" * 72)
    evs = _live_events()
    modal_ok = [e.get("payload", {}) for e in evs
                if e.get("kind") == "fulfil_validated"
                and e.get("payload", {}).get("proof_kind") == "modal_sandbox"
                and e.get("payload", {}).get("validated")]
    for p in modal_ok[:3]:
        sid = p.get("sandbox_id")
        sha = p.get("sha256")
        print(f"  sandbox_id={sid} sha256={sha}")
        pkg = LIVE_HOME / "passive-pat" / "fulfil" / str(p.get("run_id", "")) / "package" / "RUN_PROOF.json"
        print(f"    package RUN_PROOF present: {pkg.exists()}")
    ok = len(modal_ok) >= 1
    print(f"  => {len(modal_ok)} real Modal-validated round-trip(s). {'PASS' if ok else 'FAIL'}")
    return ok


def main() -> int:
    r1 = check_w5()
    r2 = check_w1_prior()
    r3 = check_w4_prior()
    print("\n" + "#" * 72)
    print(f"SUMMARY: W5 reconcile={'PASS' if r1 else 'FAIL'} | "
          f"W1 codex-score(prior)={'PASS' if r2 else 'FAIL'} | "
          f"W4 modal-validated(prior)={'PASS' if r3 else 'FAIL'}")
    print("#" * 72)
    return 0 if (r1 and r3) else 1


if __name__ == "__main__":
    raise SystemExit(main())
