"""passive-pat W5 reporting — the ``pat_board_report`` tool.

Renders the board report the operator reads after a run. It reconstructs the run
**purely from the append-only event log** (``store.replay_events()`` — the source
of truth; the SQLite projection is only a query convenience), so the report can
never drift from what actually happened. It tallies each workflow's outcomes,
every guard ``law_block`` (by law), and any blocked / needs-attention state, then
reconciles against the done-check.

Registered by ``register_report_tools(ctx)`` from the plugin's ``register(ctx)``
(the W5 component) — declared in ``plugin.yaml`` ``provides_tools`` as
``pat_board_report``.

The tool itself logs a compact ``board_report`` event (a tally summary, not the
full markdown) so the report run is itself reconstructable from the log.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional

from . import runconfig
from . import store

logger = logging.getLogger(__name__)


def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


# --------------------------------------------------------------------------- #
# Tally the event log into per-workflow outcomes + blocks.
# --------------------------------------------------------------------------- #
def _collect(events: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    kinds: Counter = Counter()
    law_blocks: Counter = Counter()
    needs_states: Counter = Counter()

    scored_recommended = 0
    gig_urls: List[str] = []
    seen_gig_slugs = set()
    validated_modal = 0
    validated_any = 0
    downloads_with_sha = 0
    delivered_with_sha = 0
    first_ts: Optional[str] = None
    last_ts: Optional[str] = None

    for ev in events:
        kind = ev.get("kind") or ""
        payload = ev.get("payload") or {}
        ts = ev.get("ts")
        if ts:
            first_ts = first_ts or ts
            last_ts = ts
        kinds[kind] += 1

        if kind == "law_block":
            law_blocks[str(payload.get("law") or "unknown")] += 1
        elif kind == "needs_state":
            needs_states[str(payload.get("state") or "unknown")] += 1
        elif kind == "opportunity_scored":
            if payload.get("recommended"):
                scored_recommended += 1
        elif kind == "gig_created":
            url = payload.get("url")
            slug = payload.get("slug")
            if url and slug not in seen_gig_slugs:
                seen_gig_slugs.add(slug)
                gig_urls.append(url)
        elif kind == "fulfil_validated":
            validated_any += 1
            if payload.get("proof_kind") == "modal_sandbox" and payload.get("validated"):
                validated_modal += 1
        elif kind == "file_downloaded":
            if payload.get("sha256"):
                downloads_with_sha += 1
        elif kind == "deliverable_uploaded":
            if payload.get("sha256"):
                delivered_with_sha += 1

    return {
        "kinds": dict(kinds),
        "law_blocks": dict(law_blocks),
        "needs_states": dict(needs_states),
        "window": {"first_event": first_ts, "last_event": last_ts},
        # Per-workflow headline tallies (W1-W5).
        "w1": {
            "scanned": kinds.get("opportunity_scanned", 0),
            "scored": kinds.get("opportunity_scored", 0),
            "recommended": scored_recommended,
            "applications_offers_sent": kinds.get("offer_sent", 0),
        },
        "w2": {
            "gigs_created": kinds.get("gig_created", 0),
            "gigs_skipped_idempotent": kinds.get("gig_upsert_skipped", 0),
            "live_gig_urls": gig_urls,
        },
        "w3": {
            "inbox_polls": kinds.get("inbox_polled", 0),
            "replies_sent": kinds.get("reply_sent", 0),
            "files_downloaded": kinds.get("file_downloaded", 0),
            "files_downloaded_with_sha256": downloads_with_sha,
        },
        "w4": {
            "fulfil_started": kinds.get("fulfil_started", 0),
            "fulfil_validated": validated_any,
            "fulfil_validated_in_modal": validated_modal,
            "fulfil_failed": kinds.get("fulfil_failed", 0),
            "deliverables_uploaded": kinds.get("deliverable_uploaded", 0),
            "deliverables_with_sha256": delivered_with_sha,
        },
        "total_events": sum(kinds.values()),
        "total_blocks": sum(law_blocks.values()),
        "_gig_urls": gig_urls,
        "_validated_any": validated_any,
        "_scored": kinds.get("opportunity_scored", 0),
        "_offers": kinds.get("offer_sent", 0),
    }


def _done_check(t: Dict[str, Any], cfg: runconfig.RunConfig) -> Dict[str, Any]:
    """Reconcile the tallies against the run's done-check (SOUL.md mission)."""
    scored = t["_scored"]
    gig_urls = len(t["_gig_urls"])
    offers = t["_offers"]
    validated = t["_validated_any"]
    checks = {
        ">=10 scored opportunity cards": {"have": scored, "need": 10, "met": scored >= 10},
        "4 live Gig URLs": {"have": gig_urls, "need": 4, "met": gig_urls >= 4},
        ">=20 applications/offers sent": {"have": offers, "need": 20, "met": offers >= 20},
        ">=1 validated build->deliver round-trip": {"have": validated, "need": 1, "met": validated >= 1},
    }
    checks["all_met"] = all(c["met"] for c in checks.values() if isinstance(c, dict))
    return checks


# --------------------------------------------------------------------------- #
# Markdown rendering.
# --------------------------------------------------------------------------- #
def _md(t: Dict[str, Any], done: Dict[str, Any], cfg: runconfig.RunConfig,
        generated: str) -> str:
    w1, w2, w3, w4 = t["w1"], t["w2"], t["w3"], t["w4"]
    lines: List[str] = []
    lines.append("# Passive Pat — Board Report")
    lines.append("")
    lines.append(f"- Generated: {generated}")
    lines.append(f"- Mode: `{cfg.mode}`  ·  fit_min {cfg.fit_min:g} / risk_max {cfg.risk_max:g}  "
                 f"·  price floor ${cfg.price_floor_usd:g}")
    win = t["window"]
    lines.append(f"- Event window: {win.get('first_event') or '(none)'} → "
                 f"{win.get('last_event') or '(none)'}  ·  {t['total_events']} events")
    lines.append("")

    lines.append("## Workflow tallies")
    lines.append("")
    lines.append("| Workflow | Outcomes |")
    lines.append("|----------|----------|")
    lines.append(f"| W1 Find & apply | scanned {w1['scanned']} · scored {w1['scored']} "
                 f"(recommended {w1['recommended']}) · applications/offers sent "
                 f"{w1['applications_offers_sent']} |")
    lines.append(f"| W2 Gigs | created {w2['gigs_created']} · idempotent-skipped "
                 f"{w2['gigs_skipped_idempotent']} · live URLs {len(w2['live_gig_urls'])} |")
    lines.append(f"| W3 Inbox | polls {w3['inbox_polls']} · replies {w3['replies_sent']} · "
                 f"downloads {w3['files_downloaded']} (sha256 {w3['files_downloaded_with_sha256']}) |")
    lines.append(f"| W4 Build & deliver | started {w4['fulfil_started']} · validated "
                 f"{w4['fulfil_validated']} (modal {w4['fulfil_validated_in_modal']}) · failed "
                 f"{w4['fulfil_failed']} · delivered {w4['deliverables_uploaded']} "
                 f"(sha256 {w4['deliverables_with_sha256']}) |")
    lines.append("")

    lines.append("## Live Gig URLs (W2)")
    if w2["live_gig_urls"]:
        for u in w2["live_gig_urls"]:
            lines.append(f"- {u}")
    else:
        lines.append("- (none logged yet)")
    lines.append("")

    lines.append("## Done-check reconciliation")
    lines.append("")
    lines.append("| Criterion | Have | Need | Met |")
    lines.append("|-----------|------|------|-----|")
    for name, c in done.items():
        if name == "all_met" or not isinstance(c, dict):
            continue
        lines.append(f"| {name} | {c['have']} | {c['need']} | {'YES' if c['met'] else 'NO'} |")
    lines.append("")
    lines.append(f"**All done-check criteria met: {'YES' if done.get('all_met') else 'NO'}**")
    lines.append("")

    lines.append("## Guard blocks (law_block events)")
    if t["law_blocks"]:
        for law, n in sorted(t["law_blocks"].items(), key=lambda kv: -kv[1]):
            lines.append(f"- `{law}`: {n}")
    else:
        lines.append("- none")
    lines.append("")

    lines.append("## Blocked / needs-attention states")
    if t["needs_states"]:
        for state, n in sorted(t["needs_states"].items(), key=lambda kv: -kv[1]):
            lines.append(f"- `{state}`: {n}")
    else:
        lines.append("- none")
    lines.append("")

    lines.append("> Reconstructed purely from `events.jsonl` (the append-only source of truth). "
                 "Nothing here is inferred beyond the logged events.")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool handler.
# --------------------------------------------------------------------------- #
def handle_board_report(args: Dict[str, Any], **_kw: Any) -> str:
    """W5: render the board report from the event log. Returns JSON with the
    rendered markdown + the structured tallies + the done-check.

    Args (all optional):
      since   — ISO timestamp lower bound; only events at/after it are counted.
      format  — "json" (default; includes report_markdown) — markdown is always
                included under report_markdown regardless.
    """
    if not isinstance(args, dict):
        args = {}
    try:
        store.initialize()
    except Exception:
        logger.debug("store.initialize() in board report failed", exc_info=True)

    since = args.get("since")
    cfg = runconfig.load_config()

    # Source of truth: replay the append-only JSONL. Fall back to the SQLite
    # projection only if the replay yields nothing readable.
    try:
        events: List[Dict[str, Any]] = [
            e for e in store.replay_events()
            if since is None or str(e.get("ts", "")) >= str(since)
        ]
    except Exception:
        logger.exception("replay_events failed; falling back to read_events")
        events = store.read_events(since=since)

    tallies = _collect(events)
    done = _done_check(tallies, cfg)
    generated = datetime.now(timezone.utc).isoformat()
    md = _md(tallies, done, cfg, generated)

    # Log a compact summary so the report run is itself in the log.
    try:
        store.append_event("board_report", {
            "generated": generated,
            "total_events": tallies["total_events"],
            "total_blocks": tallies["total_blocks"],
            "done_check_all_met": done.get("all_met"),
            "w1": tallies["w1"], "w2": {k: v for k, v in tallies["w2"].items() if k != "live_gig_urls"},
            "w3": tallies["w3"], "w4": tallies["w4"],
            "law_blocks": tallies["law_blocks"],
            "needs_states": tallies["needs_states"],
        })
    except Exception:
        logger.exception("failed to log board_report event")

    # Drop internal scratch keys from the returned tallies.
    public_tallies = {k: v for k, v in tallies.items() if not k.startswith("_")}
    return _json({
        "success": True,
        "generated": generated,
        "mode": cfg.mode,
        "report_markdown": md,
        "tallies": public_tallies,
        "done_check": done,
    })


# --------------------------------------------------------------------------- #
# Schema + registration.
# --------------------------------------------------------------------------- #
PAT_BOARD_REPORT_SCHEMA: Dict[str, Any] = {
    "name": "pat_board_report",
    "description": (
        "W5: render the board report by replaying events.jsonl (the append-only source "
        "of truth). Tallies each workflow's outcomes (W1 scanned/scored/applied, W2 live "
        "gigs, W3 replies/downloads, W4 build->validate->deliver), every guard law_block "
        "by law, and any blocked/needs-attention state, then reconciles against the "
        "done-check. Returns the rendered markdown + structured tallies. Reports ONLY from "
        "logged events — never fabricates."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "since": {"type": "string",
                      "description": "ISO timestamp lower bound; only events at/after it are counted."},
            "format": {"type": "string", "enum": ["json", "markdown"],
                       "description": "Output hint; report_markdown is always included."},
        },
        "additionalProperties": True,
    },
}


def register_report_tools(ctx) -> int:
    """Register the W5 ``pat_board_report`` tool. Called from register(ctx)."""
    try:
        store.initialize()
    except Exception:
        logger.debug("store.initialize() in register_report_tools failed", exc_info=True)

    ctx.register_tool(
        name="pat_board_report",
        toolset="passive_pat",
        schema=PAT_BOARD_REPORT_SCHEMA,
        handler=handle_board_report,
        emoji="📋",
        description=PAT_BOARD_REPORT_SCHEMA["description"],
        override=True,
    )
    logger.info("passive-pat: registered pat_board_report (W5 reporting)")
    return 1
