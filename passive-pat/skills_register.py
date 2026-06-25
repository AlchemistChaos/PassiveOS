"""passive-pat workflow-skill registration.

Exposes ``register_workflow_skills(ctx)`` — called once from ``register(ctx)``
(the Integrate phase wires it in). It registers every workflow ``SKILL.md`` that
ships under ``skills/<name>/`` so the Codex brain can load them by their
``passive-pat:<name>`` handle (see hermes_cli/plugins.py register_skill).

Skills (plan §6 — each is "a form + a skill"):
  * pat-operator    — the overall operator playbook (loads first; routes to W1-W5)
  * w1-find-apply   — W1 Find & Apply for Work
  * w2-maintain-gigs— W2 Set Up & Maintain Service Gigs
  * w3-inbox-win    — W3 Handle Inbox & Win Clients
  * w4-build-deliver— W4 Build & Deliver the Automation
  * w5-daily-report — W5 Daily Board Report

Each registration is independently fail-safe: a missing dir or a bad
``register_skill`` call for one skill can never stop the others from loading.
``register_skill`` raises if the path does not exist, and the skill ``name`` must
match ``[a-zA-Z0-9_-]+`` and contain no ``:`` (enforced by the host); the names
below satisfy that.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Tuple

logger = logging.getLogger(__name__)

# (skill name, short description shown to the operator/brain). The directory is
# always ``skills/<name>/`` relative to this file, and must contain SKILL.md.
_WORKFLOW_SKILLS: List[Tuple[str, str]] = [
    (
        "pat-operator",
        "Passive Pat operator playbook: the autonomy laws, the run loop, and "
        "how the W1-W5 workflows fit together. Load this first.",
    ),
    (
        "w1-find-apply",
        "W1 — Find & Apply for Work: search Fiverr for matched demand, score it, "
        "and submit >=20 tailored applications biased toward easiest-to-win.",
    ),
    (
        "w2-maintain-gigs",
        "W2 — Set Up & Maintain Service Gigs: publish and keep current Pat's 4 "
        "automation Gigs (idempotent upserts), each with a public URL.",
    ),
    (
        "w3-inbox-win",
        "W3 — Handle Inbox & Win Clients: qualify new threads/briefs, reply, "
        "collect the brief + files, and send tailored custom offers.",
    ),
    (
        "w4-build-deliver",
        "W4 — Build & Deliver the Automation: build the buyer's automation, "
        "validate it in a Modal sandbox, and hand over a runnable package.",
    ),
    (
        "w5-daily-report",
        "W5 — Daily Board Report: reconstruct the day purely from events.jsonl "
        "and render a trustworthy board report + live feed.",
    ),
]


def register_workflow_skills(ctx) -> int:
    """Register all W1-W5 + operator workflow skills on the PluginContext.

    Returns the number of skills successfully registered. Never raises: a single
    skill failing is logged and skipped so the rest still load.
    """
    skills_root = Path(__file__).parent / "skills"
    registered = 0

    for name, description in _WORKFLOW_SKILLS:
        skill_dir = skills_root / name
        if not (skill_dir / "SKILL.md").exists():
            logger.warning(
                "passive-pat: skill %r has no SKILL.md at %s; skipping",
                name,
                skill_dir,
            )
            continue
        try:
            ctx.register_skill(name, skill_dir, description=description)
            registered += 1
        except TypeError:
            # Older hosts may not accept the description kwarg.
            try:
                ctx.register_skill(name, skill_dir)
                registered += 1
            except Exception:
                logger.exception("passive-pat: failed to register skill %r", name)
        except Exception:
            logger.exception("passive-pat: failed to register skill %r", name)

    logger.info("passive-pat: registered %d/%d workflow skill(s)",
                registered, len(_WORKFLOW_SKILLS))
    return registered
