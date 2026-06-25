"""passive-pat — autonomous Fiverr gig operator plugin for Hermes.

Hermes imports this package as ``hermes_plugins.passive_pat`` and calls
``register(ctx)`` once when the plugin is enabled. Use RELATIVE imports for
sibling modules (``from . import store``), never bare ``import store``.

Architecture (plan §5): Codex is the reasoning brain (selected by config via the
openai-codex provider — NOT by this code). Hermes owns the agentic loop. This
plugin contributes:

  * state            — store.initialize() (events.jsonl + SQLite projection)
  * the law guard    — guard.risk_governor on pre_tool_call (non-bypassable)
  * the event mirror — guard.mirror on post_tool_call (logs every call)
  * Fiverr tools     — register_fiverr_tools(ctx)   (W1-W3 operator tools)
  * fulfilment tools — register_fulfil_tools(ctx)    (W4: Modal build/validate)
  * reporting tool   — register_report_tools(ctx)    (W5: pat_board_report)
  * workflow skills  — register_workflow_skills(ctx) (W1-W5 SKILL.md guidance)

Each component import is wrapped in try/except so a not-yet-built (or broken)
module can never crash register() — the guard + state + whatever components DO
import will still come up. (Hermes also wraps register() in its own try/except,
but we degrade gracefully rather than disappear entirely.)
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def register(ctx) -> None:
    """Called once by the Hermes plugin loader when passive-pat is enabled."""
    registered = {"tools": 0, "hooks": 0, "skills": 0, "components": []}

    # --- state: must come up before any tool/hook can run -------------------
    try:
        from . import store
        store.initialize()
    except Exception:
        logger.exception("passive-pat: store.initialize() failed")

    # --- the non-bypassable Risk-Governor + the event mirror ----------------
    try:
        from .guard import risk_governor, mirror
        ctx.register_hook("pre_tool_call", risk_governor)
        ctx.register_hook("post_tool_call", mirror)
        registered["hooks"] += 2
    except Exception:
        logger.exception("passive-pat: failed to register guard hooks")

    # --- components (each optional / independently fail-safe) ---------------
    # Fiverr operator tools (W1-W3 — module file: tools_fiverr.py).
    try:
        from .tools_fiverr import register_fiverr_tools
        n = register_fiverr_tools(ctx)
        registered["tools"] += int(n) if isinstance(n, int) else 0
        registered["components"].append("tools_fiverr")
    except Exception:
        logger.exception("passive-pat: register_fiverr_tools unavailable")

    # Fulfilment tools (W4 — build + validate in a Modal sandbox; module file:
    # modal_fulfil.py).
    try:
        from .modal_fulfil import register_fulfil_tools
        n = register_fulfil_tools(ctx)
        registered["tools"] += int(n) if isinstance(n, int) else 0
        registered["components"].append("modal_fulfil")
    except Exception:
        logger.exception("passive-pat: register_fulfil_tools unavailable")

    # Reporting tool (W5 — pat_board_report; module file: report.py).
    try:
        from .report import register_report_tools
        n = register_report_tools(ctx)
        registered["tools"] += int(n) if isinstance(n, int) else 0
        registered["components"].append("report")
    except Exception:
        logger.exception("passive-pat: register_report_tools unavailable")

    # Workflow skills (W1-W5 SKILL.md guidance; module file: skills_register.py).
    try:
        from .skills_register import register_workflow_skills
        n = register_workflow_skills(ctx)
        registered["skills"] += int(n) if isinstance(n, int) else 0
        registered["components"].append("skills_register")
    except Exception:
        logger.exception("passive-pat: register_workflow_skills unavailable")

    logger.info(
        "passive-pat registered: %d tool(s), %d hook(s), %d skill(s); components=%s",
        registered["tools"],
        registered["hooks"],
        registered["skills"],
        ",".join(registered["components"]) or "(none yet)",
    )
