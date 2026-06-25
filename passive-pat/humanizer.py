"""passive-pat humanizer — de-slop customer-facing text + the guard marker.

Plan §7 makes humanizing **mandatory and guard-enforced**: every outbound,
buyer-facing string (applications, custom offers, inbox replies, gig copy,
delivery notes) MUST be passed through the ``creative/humanizer`` skill before it
is sent, so it reads like a real seller and not an AI — lowering Fiverr's
AI-content flag risk.

Two halves work together:

  1. **The brain** loads the ``creative/humanizer`` skill, rewrites the copy, and
     sets ``humanized: true`` in the tool args. The ``pre_tool_call`` Risk-Governor
     BLOCKS any outbound-text tool whose call is missing that marker
     (``guard.HUMANIZE_REQUIRED_TOOLS`` / ``guard._is_humanized``).
  2. **The tool** (this module's ``humanize()``), as defense-in-depth, runs a
     deterministic de-slop pass over the customer-facing fields right before they
     hit the page and stamps ``humanized: true`` on the logged event. So even a
     lazily-flagged call still ships de-slopped copy, and the event log records
     that humanization happened.

This is intentionally a *light, deterministic* pass (strip the worst AI tells,
normalise em-dashes, collapse filler) — it never invents content and never adds a
banned phrase, so it can run before the law 1-3/7 text scan without fighting it.
The heavy lifting (voice, specificity) is the brain's job via the real skill.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

# The Hermes skill the brain must apply to every outbound buyer-facing string.
SKILL_NAME = "creative/humanizer"
# The marker the guard requires on outbound-text tool calls.
MARKER = "humanized"


# --------------------------------------------------------------------------- #
# De-slop patterns (order matters; all case-insensitive, applied in sequence).
# Each entry removes/normalises a common AI tell. Replacements never introduce a
# phrase the guard bans (no guarantees, no off-platform contact, no fake proof).
# --------------------------------------------------------------------------- #
_LEADING_FILLER = [
    "certainly!", "certainly,", "sure thing!", "sure!", "of course!",
    "absolutely!", "great question!", "great question,", "i'd be happy to",
    "i would be happy to", "happy to help!",
]

_PHRASE_SUBS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\bit'?s\s+important\s+to\s+note\s+that\b", re.I), ""),
    (re.compile(r"\bit\s+is\s+important\s+to\s+note\s+that\b", re.I), ""),
    (re.compile(r"\bit'?s\s+worth\s+noting\s+that\b", re.I), ""),
    (re.compile(r"\bplease\s+note\s+that\b", re.I), ""),
    (re.compile(r"\brest\s+assured,?\s*", re.I), ""),
    (re.compile(r"\bi\s+hope\s+this\s+helps[.!]?", re.I), ""),
    (re.compile(r"\bfeel\s+free\s+to\b", re.I), "you can"),
    (re.compile(r"\bdon'?t\s+hesitate\s+to\b", re.I), "just"),
    (re.compile(r"\bin\s+today'?s\s+fast[- ]paced\s+world,?\s*", re.I), ""),
    (re.compile(r"\bdelve\s+into\b", re.I), "look at"),
    (re.compile(r"\bnavigate\s+the\b", re.I), "handle the"),
    (re.compile(r"\bleverage\b", re.I), "use"),
    (re.compile(r"\butilize\b", re.I), "use"),
    (re.compile(r"\ba\s+testament\s+to\b", re.I), "a sign of"),
    (re.compile(r"\bwhen\s+it\s+comes\s+to\b", re.I), "for"),
    # connective sentence-openers
    (re.compile(r"(^|[.!?]\s+)(furthermore|moreover|additionally|ultimately|notably),?\s*", re.I),
     r"\1"),
    (re.compile(r"(^|[.!?]\s+)in\s+conclusion,?\s*", re.I), r"\1"),
]

# em/en dashes are a notorious AI tell — normalise to a plain hyphen.
_DASH_RE = re.compile(r"\s*[—–]\s*")
_MULTISPACE_RE = re.compile(r"[ \t]{2,}")
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")


def humanize(text: Any) -> str:
    """Run a deterministic de-slop pass over one customer-facing string.

    Returns a cleaned string. Never returns empty when given non-empty input
    (falls back to the trimmed original if the pass would blank it out)."""
    if text is None:
        return ""
    original = str(text)
    if not original.strip():
        return original

    out = original

    # 1) strip leading filler interjections.
    stripped = out.lstrip()
    low = stripped.lower()
    for filler in _LEADING_FILLER:
        if low.startswith(filler):
            stripped = stripped[len(filler):].lstrip(" ,!")
            low = stripped.lower()
    out = stripped

    # 2) phrase substitutions.
    for pat, repl in _PHRASE_SUBS:
        out = pat.sub(repl, out)

    # 3) dash + whitespace normalisation.
    out = _DASH_RE.sub(" - ", out)
    out = _SPACE_BEFORE_PUNCT.sub(r"\1", out)
    out = _MULTISPACE_RE.sub(" ", out)
    # collapse 3+ newlines to a max of two.
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = out.strip()

    # 4) re-capitalise a now-lowercase first letter (after stripping a filler).
    if out and out[0].islower():
        out = out[0].upper() + out[1:]

    return out or original.strip()


def humanize_fields(args: Dict[str, Any], *fields: str) -> Dict[str, Any]:
    """Humanize the named string fields IN A COPY of ``args`` and stamp the
    marker. Returns the new args dict (with ``humanized: True`` set). Used by the
    outbound tool handlers as defense-in-depth before sending."""
    new = dict(args or {})
    for f in fields:
        if isinstance(new.get(f), str) and new[f].strip():
            new[f] = humanize(new[f])
    new[MARKER] = True
    return new
