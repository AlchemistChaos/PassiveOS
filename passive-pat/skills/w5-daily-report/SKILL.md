---
name: w5-daily-report
description: W5 — Daily Board Report. Use daily to produce a single trustworthy report of what Pat did, reconstructed PURELY from the append-only event log (events.jsonl) — demand found, gigs live, applications/offers sent, orders built+delivered, and every guard block — plus the live activity feed and any blocked/needs-attention states. Report only from logged events; never fabricate.
version: 0.1.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [fiverr, report, reconcile, events-log, board, w5, passive-pat]
    related_skills: [pat-operator, w1-find-apply, w2-maintain-gigs, w3-inbox-win, w4-build-deliver]
---

# W5 — Daily Board Report

**Cadence:** daily. Load `pat-operator` first for the autonomy laws and the
proof/state discipline.

## Outcome
Once a day, Pat produces a **single, trustworthy report** of what it did —
**reconstructed purely from the append-only event log** — so the operator sees
demand found, gigs live, applications/offers sent, orders built+delivered, and
every guard block, **at a glance**.

## Form (inputs)
- The append-only **`events.jsonl`** under `~/.hermes/passive-pat/` — the **source
  of truth** (replay it; do not invent state). The SQLite `pat.db` is only a
  query convenience.
- The **run config** (caps, mode, floors).
- The day's **run id(s)** / time window.

## Skill (procedure)
1. **Replay `events.jsonl`** for the period (the report must reconcile from this
   file alone — no hidden state).
2. **Tally each workflow's outcomes:** scanned → scored → applied (W1); gigs live
   (W2); replies/downloads/offers sent (W3); orders built+delivered with sandbox
   id + sha256 (W4); and **guard blocks** (`law_block` events, by law).
3. **Reconcile against caps + the done-checks** — flag if a cap was hit or a
   done-check criterion (≥10 scored cards, 4 gig URLs, ≥20 applications, one full
   validated round-trip) is unmet.
4. **Render** the report with `pat_board_report` — it replays `events.jsonl`,
   tallies each workflow (W1-W4), every `law_block` by law, and the done-check,
   and returns a human-readable **markdown report** (`report_markdown`) +
   structured `tallies`. Add the **live activity feed** (Codex deciding each step).
5. **Surface any blocked / needs-attention states**: `needs_login`, `captcha`,
   `selector_failed`, `provider_down`, `modal_auth` — and what unlocks each
   (`pat_board_report` tallies the `needs_state` events for you).
6. **`pat_board_report` logs its own `board_report` event** — so the report run is
   itself reconstructable from the log.

## Outputs / success criteria
- A daily report that **reconciles from `events.jsonl` alone** (no hidden state).
- **Headline tallies per workflow.**
- An **explicit list of blocks + what unlocks them.**
- A **live feed** that showed Codex deciding each step.

## Guards
- **Report only from logged events** — no fabrication, no inferred numbers that
  aren't in the log.
- **Never expose secrets / PII** in the report.
- **Flag, don't hide,** failures + guard blocks.
