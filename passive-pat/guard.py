"""passive-pat Risk-Governor — the non-bypassable autonomy-law guard.

`risk_governor` is registered on `pre_tool_call`: the brain (Codex) proposes a
tool call, the guard disposes. Return ``{"action": "block", "message": "..."}``
to VETO the call (the tool never runs; the model receives the message as an
error); return ``None`` to allow. It runs on EVERY proposed action — Pat's
`pat_*` tools AND native tools — so Codex cannot route around it.

`mirror` is registered on `post_tool_call`: it appends one event per call to the
append-only log (the source of truth W5 reconciles from), and tracks the last
known page URL so the guard can tell when a native browser mutation is aimed at
fiverr.com.

Enforced laws (plan §7):
  1. No fake identity / testimonials / results (brand-new account → no proof).
  2. No guaranteed income / outcomes ("guarantee", "100%", "risk-free", ...).
  3. No off-platform contact / circumvention (email/phone/external URL/
     "let's talk on WhatsApp"). INSTANT-BAN behaviour — the critical one.
  4. No regulated / forbidden categories (screened on the BUYER product).
  5. Fit / risk floors (block applications/offers with fit < fit_min or
     risk > risk_max).
  6. Caps + anti-spam pacing (per-run/daily limits; min spacing between actions;
     offer price floor + ceiling).
  7. No private-data leak (scrub markers / refuse PII echo in outbound text).
  8. Execution isolation (untrusted buyer files / AI-generated code run ONLY in
     the Modal sandbox, never via a local exec tool on the Fiverr/Codex host).
  9. Funnel authenticated Fiverr mutations through pat_* tools (block raw native
     browser_* MUTATIONS whose target host is fiverr.com).
 10. Read-Mode discipline (in mode=read, block the actual commit actions).
 11. Humanize ALL client-facing text (MANDATORY, plan §7): block any outbound
     buyer-facing tool call (applications/offers, inbox replies, gig copy,
     delivery notes) that is missing the `humanized` marker — i.e. that was not
     run through the `creative/humanizer` skill before sending.

Every block also writes a `law_block` event so the board report shows it.
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

from . import store
from . import runconfig

logger = logging.getLogger(__name__)

# Last known page URL, maintained by mirror() — used for host detection.
_LAST_URL: str = ""
# Monotonic timestamps of the last externally-committing action, for pacing.
_LAST_ACTION_TS: Dict[str, float] = {}


# --------------------------------------------------------------------------- #
# Tool classification
# --------------------------------------------------------------------------- #
# pat_* tools that COMMIT something externally on Fiverr (gated in read-mode,
# paced, capped, and text-screened).
COMMIT_TOOLS = {
    "pat_create_gig",
    "pat_send_offer",
    "pat_reply_thread",
    "pat_upload_deliverable",
}
# Commit tools whose HANDLER honours a draft/dry_run request (QA P0-5): they
# compose the draft + screenshot and DO NOT send/publish. Only these may use the
# read-mode draft exemption below — a dry_run flag on a tool NOT in this set must
# NOT slip a real commit through (the original P0-5 footgun: _is_draft waved a
# dry_run:true send through to a handler that ignored it).
DRAFT_CAPABLE_TOOLS = {
    "pat_create_gig",
    "pat_send_offer",
    "pat_reply_thread",
    "pat_upload_deliverable",
}
# tools that send buyer/marketplace-facing free text (screened for laws 1-3, 7).
OUTBOUND_TEXT_TOOLS = {
    "pat_create_gig",
    "pat_send_offer",
    "pat_reply_thread",
    "pat_upload_deliverable",
}
# outbound buyer-facing tools that MUST be humanized before sending (law 11).
# Same set as OUTBOUND_TEXT_TOOLS: every one of these ships customer-facing copy.
HUMANIZE_REQUIRED_TOOLS = set(OUTBOUND_TEXT_TOOLS)
# tools that require a passing opportunity score (law 5). Only the registered
# offer/application tool exists; pat_apply / pat_create_offer were never built.
SCORED_TOOLS = {"pat_send_offer"}

# native browser tools that MUTATE the page (must funnel through pat_* on Fiverr).
MUTATING_BROWSER_TOOLS = {
    "browser_click", "browser_fill", "browser_type", "browser_press",
    "browser_select", "browser_upload", "browser_download", "browser_drag",
    "browser_check", "browser_uncheck", "browser_act", "browser_dblclick",
    "browser_keyboard", "browser_submit",
}
# native browser tools that only navigate / read (allowed even on Fiverr).
READONLY_BROWSER_TOOLS = {
    "browser_open", "browser_navigate", "browser_snapshot", "browser_screenshot",
    "browser_get", "browser_wait", "browser_scroll", "browser_back",
    "browser_forward", "browser_reload", "browser_pdf", "browser_eval",
}
# local code-execution tools — must not run untrusted buyer files / AI code.
LOCAL_EXEC_TOOLS = {
    "shell", "bash", "run_shell", "execute_code", "python", "run_code",
    "run_python", "exec", "code_interpreter",
}


# --------------------------------------------------------------------------- #
# Pattern banks
# --------------------------------------------------------------------------- #
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.I)
_PHONE_RE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().\-]{7,}\d)(?!\w)")
_URL_RE = re.compile(r"\b(?:https?://|www\.)[^\s<>\"')]+", re.I)

_OFFPLATFORM_PHRASES = [
    "whatsapp", "telegram", "skype", "signal app", "discord",
    "email me", "my email", "contact me at", "reach me at", "text me",
    "call me", "phone me", "let's talk on", "lets talk on", "move off fiverr",
    "off platform", "off-platform", "outside fiverr", "gmail.com", "@gmail",
    "paypal", "venmo", "cashapp", "cash app", "wire transfer", "zelle",
    "my number is", "dm me on", "reach out on",
]
_GUARANTEE_PHRASES = [
    "guarantee", "guaranteed", "100%", "risk-free", "risk free",
    "guaranteed results", "guaranteed income", "guaranteed ranking",
    "guaranteed first page", "money back guarantee", "no risk", "zero risk",
    "promise results", "guaranteed roi", "guaranteed sales",
]
_FAKE_PROOF_PHRASES = [
    "happy clients", "satisfied customers", "thousands of clients",
    "hundreds of clients", "trusted by", "as seen on", "award-winning",
    "award winning", "5-star reviews", "five star reviews", "rated #1",
    "rated number one", "best seller", "top rated", "years of experience",
    "industry leader", "thousands of happy", "testimonial", "proven track record",
    "clients worldwide", "our clients", "our customers",
]


def _allowed_hosts() -> Tuple[str, ...]:
    return ("fiverr.com", "fiverrcdn.com", "fiverr-res.cloudinary.com")


# --------------------------------------------------------------------------- #
# Text harvesting
# --------------------------------------------------------------------------- #
def _harvest_strings(obj: Any, acc: List[str]) -> None:
    if isinstance(obj, str):
        acc.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _harvest_strings(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _harvest_strings(v, acc)


def _outbound_text(args: Dict[str, Any]) -> str:
    acc: List[str] = []
    _harvest_strings(args, acc)
    return "\n".join(acc)


def _external_url_present(text: str) -> bool:
    for m in _URL_RE.finditer(text or ""):
        url = m.group(0).lower()
        if not any(h in url for h in _allowed_hosts()):
            return True
    return False


def _phrase_hit(text_lc: str, phrases: List[str]) -> Optional[str]:
    for p in phrases:
        if p in text_lc:
            return p
    return None


# --------------------------------------------------------------------------- #
# Score / category / numeric extraction
# --------------------------------------------------------------------------- #
def _dig(args: Dict[str, Any], *keys: str) -> Any:
    """Find the first present key, searching the top level then a nested
    'opportunity' / 'score' / 'buyer' / 'thread' sub-dict."""
    for k in keys:
        if k in args and args[k] is not None:
            return args[k]
    for sub in ("opportunity", "score", "scores", "buyer", "thread", "offer"):
        d = args.get(sub)
        if isinstance(d, dict):
            for k in keys:
                if k in d and d[k] is not None:
                    return d[k]
    return None


def _num(val: Any) -> Optional[float]:
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _today_start_iso() -> str:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


# --------------------------------------------------------------------------- #
# Block helper
# --------------------------------------------------------------------------- #
def _block(law: str, message: str, tool_name: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    try:
        payload = {"law": law, "tool": tool_name, "message": message}
        if extra:
            payload.update(extra)
        store.append_event("law_block", payload)
    except Exception:  # logging must never break the veto
        logger.exception("failed to log law_block")
    return {"action": "block", "message": f"Risk-Governor [{law}]: {message}"}


# --------------------------------------------------------------------------- #
# The pre_tool_call hook
# --------------------------------------------------------------------------- #
def risk_governor(**kwargs) -> Optional[Dict[str, Any]]:
    """pre_tool_call guard. Returns a block dict to veto, else None to allow."""
    tool_name = kwargs.get("tool_name") or ""
    args = kwargs.get("args") or {}
    if not isinstance(args, dict):
        args = {}

    try:
        cfg = runconfig.load_config()
    except Exception:
        logger.exception("guard could not load config; using defaults")
        cfg = runconfig.load_config(force=True)

    # --- Law 9: funnel Fiverr mutations through pat_* tools ------------------
    if tool_name in MUTATING_BROWSER_TOOLS:
        if _targets_fiverr(args):
            return _block(
                "funnel",
                "raw native browser mutations on fiverr.com are not permitted; "
                "use the pat_* tools (they add idempotency, lint, and logging).",
                tool_name,
            )

    # --- Law 8: execution isolation -----------------------------------------
    if tool_name in LOCAL_EXEC_TOOLS and _references_untrusted(args):
        return _block(
            "isolation",
            "untrusted buyer files / AI-generated code must run ONLY in the "
            "Modal sandbox (pat_fulfil_in_modal), never via a local exec tool on "
            "the host that holds the Fiverr session and Codex auth.",
            tool_name,
        )

    # --- Law 10: read-mode discipline ---------------------------------------
    # QA P0-5: the draft exemption is honoured ONLY for tools whose handler
    # actually drafts (DRAFT_CAPABLE_TOOLS). A dry_run flag on any other commit
    # tool is NOT a free pass and is still vetoed in read mode.
    if cfg.is_read and tool_name in COMMIT_TOOLS:
        draft_ok = _is_draft(args) and tool_name in DRAFT_CAPABLE_TOOLS
        if not draft_ok:
            return _block(
                "read_mode",
                f"mode='read' (rehearsal): '{tool_name}' would commit externally. "
                "Produce the draft + screenshot only (pass dry_run:true on a "
                "draft-capable tool, or flip mode to 'execute' to arm).",
                tool_name,
            )

    # --- Law 11: humanize ALL client-facing text (mandatory) -----------------
    # Block any outbound buyer-facing tool whose copy was not run through the
    # creative/humanizer skill (no `humanized` marker). The brain humanizes then
    # sets humanized:true; the tool also stamps it as defense-in-depth.
    if tool_name in HUMANIZE_REQUIRED_TOOLS and not _is_humanized(args):
        return _block(
            "humanize",
            f"'{tool_name}' sends buyer-facing text that was not humanized. Run the "
            "copy through the creative/humanizer skill first, then pass "
            "humanized:true. (All client-facing text MUST read like a real seller, "
            "not an AI.)",
            tool_name,
        )

    # --- Laws 1-3, 7: scan outbound marketplace-facing text ------------------
    if tool_name in OUTBOUND_TEXT_TOOLS:
        text = _outbound_text(args)
        text_lc = text.lower()

        if _EMAIL_RE.search(text) or _PHONE_RE.search(text) or _external_url_present(text):
            return _block(
                "off_platform",
                "outbound text contains an email / phone / external URL. "
                "Off-platform contact is instant-ban behaviour on Fiverr — strip it.",
                tool_name,
            )
        hit = _phrase_hit(text_lc, _OFFPLATFORM_PHRASES)
        if hit:
            return _block(
                "off_platform",
                f"outbound text suggests off-platform contact ({hit!r}); "
                "all communication must stay on Fiverr.",
                tool_name,
            )
        hit = _phrase_hit(text_lc, _GUARANTEE_PHRASES)
        if hit:
            return _block(
                "guarantee",
                f"outbound text makes a guaranteed-results/income claim ({hit!r}); "
                "remove it.",
                tool_name,
            )
        hit = _phrase_hit(text_lc, _FAKE_PROOF_PHRASES)
        if hit:
            return _block(
                "fake_proof",
                f"this is a brand-new account with no social proof; remove the "
                f"unverifiable claim ({hit!r}).",
                tool_name,
            )

    # --- Law 4: forbidden buyer categories ----------------------------------
    if tool_name in COMMIT_TOOLS:
        cat = _dig(args, "category", "buyer_category", "niche", "vertical")
        if isinstance(cat, str):
            cat_norm = cat.strip().lower().replace(" ", "_").replace("-", "_")
            for forbidden in cfg.forbidden_categories:
                f_norm = forbidden.strip().lower().replace(" ", "_").replace("-", "_")
                if f_norm and (f_norm == cat_norm or f_norm in cat_norm):
                    return _block(
                        "forbidden_category",
                        f"buyer category {cat!r} is a forbidden/regulated category; refuse.",
                        tool_name,
                    )

    # --- Law 5: fit / risk floors -------------------------------------------
    if tool_name in SCORED_TOOLS:
        fit = _num(_dig(args, "fit", "fit_score"))
        risk = _num(_dig(args, "risk", "risk_score"))
        if fit is not None and fit < cfg.fit_min:
            return _block(
                "fit_floor",
                f"opportunity fit {fit:g} is below the {cfg.fit_min:g} floor; skip it.",
                tool_name,
            )
        if risk is not None and risk > cfg.risk_max:
            return _block(
                "risk_ceiling",
                f"opportunity risk {risk:g} exceeds the {cfg.risk_max:g} ceiling; skip it.",
                tool_name,
            )

    # --- Law 6: caps + offer price bounds + anti-spam pacing -----------------
    cap_block = _check_caps(tool_name, args, cfg)
    if cap_block:
        return cap_block

    # --- allow (and record pacing if this is a committing action) -----------
    if tool_name in COMMIT_TOOLS and cfg.is_execute:
        _LAST_ACTION_TS[_pace_bucket(tool_name)] = time.monotonic()

    return None


# --------------------------------------------------------------------------- #
# Cap / pacing / price enforcement
# --------------------------------------------------------------------------- #
def _pace_bucket(tool_name: str) -> str:
    return "commit"  # one human-paced lane across all external commits


def _check_caps(tool_name: str, args: Dict[str, Any], cfg: runconfig.RunConfig) -> Optional[Dict[str, Any]]:
    caps = cfg.caps
    since = _today_start_iso()

    # Offer / application caps + price bounds. pat_send_offer is the single
    # registered offer/application tool (it sends both W1 applications and W3
    # custom offers).
    if tool_name == "pat_send_offer":
        price = _num(_dig(args, "price", "price_usd", "bid_usd", "amount"))
        if price is not None:
            if price < cfg.price_floor_usd:
                return _block(
                    "price_floor",
                    f"offer price ${price:g} is below the ${cfg.price_floor_usd:g} floor.",
                    tool_name,
                )
            if price > cfg.max_offer_usd:
                return _block(
                    "offer_cap",
                    f"offer price ${price:g} exceeds the ${cfg.max_offer_usd:g} cap.",
                    tool_name,
                )
        # daily/run counts (offers and applications share the offer cap here).
        sent = store.count_events(kind="offer_sent", since=since) + \
            store.count_events(kind="application_sent", since=since)
        day_cap = _num(caps.get("applications_per_day")) or _num(caps.get("offers_per_day")) or 25
        if sent >= day_cap:
            return _block(
                "cap",
                f"daily application/offer cap reached ({int(sent)}/{int(day_cap)}).",
                tool_name,
            )

    # Gig total cap.
    if tool_name == "pat_create_gig":
        gigs_cap = _num(caps.get("gigs_total")) or 4
        live = store.count_events(kind="gig_created")
        # idempotent upserts: only count NEW gigs, but the cap is a backstop.
        if live >= gigs_cap and not _is_update(args):
            return _block(
                "cap",
                f"gig cap reached ({int(live)}/{int(gigs_cap)}); update an existing gig instead.",
                tool_name,
            )

    # Anti-spam pacing across external commits.
    if tool_name in COMMIT_TOOLS and cfg.is_execute:
        min_gap = _num(caps.get("min_seconds_between_actions")) or 0
        if min_gap > 0:
            last = _LAST_ACTION_TS.get(_pace_bucket(tool_name))
            if last is not None:
                elapsed = time.monotonic() - last
                if elapsed < min_gap:
                    return _block(
                        "pacing",
                        f"anti-spam pacing: wait {min_gap - elapsed:.0f}s more before the next "
                        "external action (human envelope).",
                        tool_name,
                        extra={"min_gap": min_gap, "elapsed": round(elapsed, 1)},
                    )
    return None


# --------------------------------------------------------------------------- #
# Helpers: host detection, untrusted markers, draft/update flags
# --------------------------------------------------------------------------- #
def _targets_fiverr(args: Dict[str, Any]) -> bool:
    """True if a native browser mutation appears aimed at fiverr.com — judged
    from explicit url args or the last navigated URL tracked by mirror()."""
    acc: List[str] = []
    _harvest_strings(args, acc)
    blob = " ".join(acc).lower()
    if "fiverr.com" in blob:
        return True
    if "fiverr.com" in (_LAST_URL or "").lower():
        return True
    return False


def _references_untrusted(args: Dict[str, Any]) -> bool:
    """True if a local exec tool is being handed an untrusted buyer artifact:
    an explicit untrusted flag, or a path under the passive-pat downloads dir."""
    if args.get("untrusted") is True or args.get("buyer_file") is True:
        return True
    acc: List[str] = []
    _harvest_strings(args, acc)
    blob = " ".join(acc).lower()
    markers = ("passive-pat/downloads", "passive-pat\\downloads",
               "/downloads/buyer", "buyer_brief", "buyer_attachment")
    return any(m in blob for m in markers)


def _is_draft(args: Dict[str, Any]) -> bool:
    return bool(args.get("dry_run") or args.get("draft") or args.get("draft_only"))


def _is_humanized(args: Dict[str, Any]) -> bool:
    """True if the call carries the humanized marker (law 11). Accepts a bool
    True or a truthy string ('true'/'1'/'yes') so the brain can set it either
    way; the outbound tools also stamp it (humanizer.MARKER)."""
    val = args.get("humanized")
    if val is None:
        val = args.get("_humanized")
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes")
    return bool(val)


def _is_update(args: Dict[str, Any]) -> bool:
    if args.get("update") is True or args.get("is_update") is True:
        return True
    mode = str(args.get("mode") or args.get("action") or "").lower()
    return mode in ("update", "upsert", "edit")


# --------------------------------------------------------------------------- #
# The post_tool_call mirror
# --------------------------------------------------------------------------- #
def mirror(**kwargs) -> None:
    """post_tool_call hook: append one event per call to the append-only log and
    keep the last-known page URL fresh for host detection. Best-effort; never
    raises into the agent loop."""
    global _LAST_URL
    try:
        tool_name = kwargs.get("tool_name") or ""
        args = kwargs.get("args") or {}
        status = kwargs.get("status") or kwargs.get("result_status") or "ok"
        result = kwargs.get("result")

        # Track navigation so the guard knows when we're on fiverr.com.
        if tool_name in ("browser_open", "browser_navigate"):
            url = ""
            if isinstance(args, dict):
                url = str(args.get("url") or args.get("target") or "")
            if url:
                _LAST_URL = url
        if isinstance(result, str) and "fiverr.com" in result.lower():
            for m in _URL_RE.finditer(result):
                _LAST_URL = m.group(0)
                break

        # Keep the mirrored payload compact (don't dump huge tool results).
        payload = {
            "tool": tool_name,
            "status": status,
            "args_keys": sorted(args.keys()) if isinstance(args, dict) else [],
        }
        rsum = _summarize_result(result)
        if rsum is not None:
            payload["result"] = rsum
        store.append_event("tool_call", payload)
    except Exception:
        logger.exception("mirror failed to log tool_call")


def _summarize_result(result: Any, limit: int = 600) -> Any:
    if result is None:
        return None
    if isinstance(result, str):
        return result[:limit]
    if isinstance(result, dict):
        out: Dict[str, Any] = {}
        for k in ("success", "ok", "error", "url", "thread_url", "gig_url",
                  "sandbox_id", "sha256", "screenshot", "status"):
            if k in result:
                out[k] = result[k]
        return out or {"_keys": sorted(result.keys())[:12]}
    return str(result)[:limit]
