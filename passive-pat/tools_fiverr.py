"""passive-pat — Fiverr operator tools (W1 / W2 / W3).

Exposes ``register_fiverr_tools(ctx)``, called from ``register()`` in
``__init__.py``. Registers the ``pat_*`` tools the Codex brain calls to drive
the authenticated Fiverr session over CDP via ``browser.py`` (the bundled
``agent-browser`` CLI attached to the human's logged-in, PerimeterX-cleared
Chrome).

Tools (W1 = find & apply, W2 = gigs, W3 = inbox):
  * ``pat_scan_opportunities``   — W1.1-2: search Fiverr, extract candidate
        opportunity cards, screenshot + source URL per scan page.
  * ``pat_score_opportunity``    — W1.3: score candidates with the §6 fit/risk
        rubric via ``ctx.llm`` (host-owned LLM, no own keys); heuristic fallback.
  * ``pat_create_gig``           — W2: walk the 6-step gig wizard, idempotent
        upsert, capture the public Gig URL. Title is normalised (no leading
        "I will" / must not start with "I"); category/subcategory are custom
        dropdowns; tags are search-tag chips.
  * ``pat_send_offer``           — W3.5: send a tailored custom offer in-thread.
  * ``pat_poll_inbox``           — W3.1: list new / unanswered inbox threads.
  * ``pat_reply_thread``         — W3.3: reply in a thread to clarify scope.
  * ``pat_download_attachment``  — W3.4: download a buyer's brief/file (untrusted)
        into ``passive-pat/downloads`` + sha256 (the guard isolates that path).
  * ``pat_upload_deliverable``   — W3/W4: upload the working package in-thread.

Naming note: these names match the already-built ``guard.py`` law sets
(``COMMIT_TOOLS`` / ``OUTBOUND_TEXT_TOOLS`` / ``SCORED_TOOLS``) and the
``plugin.yaml`` manifest, so the non-bypassable Risk-Governor screens every
committing/outbound call. They map 1:1 to the task's requested tools
(``pat_send_custom_offer`` -> ``pat_send_offer``, ``pat_reply`` ->
``pat_reply_thread``, ``pat_download_file`` -> ``pat_download_attachment``,
``pat_score_opportunities`` -> ``pat_score_opportunity``).

Discipline baked in (plan §9, proven 2026-06-25): re-snapshot immediately before
EVERY action — element refs go stale across re-renders. ``browser.snapshot_then_act``
does this; the helpers below route through it. This module never auto-logs-in
and never solves captchas; on a wall it surfaces the explicit needs-state
(``needs_login`` / ``captcha`` / ``selector_failed`` / ``browser_unavailable``).
"""
from __future__ import annotations

import functools
import hashlib
import json
import logging
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import browser
from . import humanizer
from . import runconfig
from . import store

logger = logging.getLogger(__name__)

# One shared browser session/tab (cfg.caps.single_tab) so all actions act on the
# same human-cleared Chrome page.
SESSION = "passive-pat"

# Set by register_fiverr_tools(ctx); used only for the host-owned LLM facade.
_CTX: Any = None
# Connect-once guard (per process).
_CONNECTED = False

FIVERR = "https://www.fiverr.com"


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #
def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _ts_slug() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")


def _ensure_browser(cfg: runconfig.RunConfig) -> Dict[str, Any]:
    """Attach to the human's logged-in Chrome over CDP (once per process).
    Never launches a fresh browser, never logs in."""
    global _CONNECTED
    if _CONNECTED:
        return {"ok": True, "cached": True}
    res = browser.connect(cfg.cdp_port, session=SESSION)
    if res.get("ok"):
        _CONNECTED = True
    return res


def _screenshots_dir() -> Path:
    d = store.data_dir() / "screenshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _downloads_dir() -> Path:
    # NOTE: this path is one of guard._references_untrusted()'s markers, so any
    # buyer file landing here is treated as untrusted by the isolation law.
    d = store.data_dir() / "downloads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _shoot(label: str) -> Optional[str]:
    """Capture a proof screenshot; return its path or None on failure."""
    try:
        path = _screenshots_dir() / f"{label}-{_ts_slug()}.png"
        res = browser.screenshot(str(path), session=SESSION)
        return str(path) if res.get("ok") else None
    except Exception:  # screenshots are proof, never load-bearing for the flow
        logger.exception("screenshot failed for %s", label)
        return None


def _current_url() -> str:
    try:
        res = browser.get_url(session=SESSION)
        out = (res.get("stdout") or "").strip()
        # The CLI prints the URL on its own line; take the last http(s) token.
        for tok in reversed(out.split()):
            if tok.startswith("http"):
                return tok
        return out
    except Exception:
        return ""


def _sha256(path: str) -> Optional[str]:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _page_title() -> str:
    try:
        res = browser.get_title(session=SESSION)
        return (res.get("stdout") or "").strip()
    except Exception:
        return ""


# QA P0-2: the PerimeterX "Press & Hold" challenge text bank. The widget is a
# cross-origin iframe, so the a11y snapshot is near-EMPTY exactly when we are
# challenged — hence the url/title fallback below is load-bearing, not optional.
_CAPTCHA_MARKERS = (
    "press & hold", "press and hold", "px-captcha", "perimeterx", "errcode",
    "it needs a human touch", "needs a human touch", "human touch",
    "before we continue", "verify you are human", "are you a human",
    "are you a robot", "captcha", "human verification",
    "access to this page has been denied", "checking your browser",
)


def _wall_from_signals(text_lc: str, url_lc: str, title_lc: str) -> Optional[str]:
    """Pure wall classifier over already-lowercased page signals."""
    blob = " ".join((text_lc, title_lc))  # marker text (NOT the url, to avoid
    # a literal '/captcha' path falsely matching the 'captcha' word everywhere)
    if any(m in blob for m in _CAPTCHA_MARKERS):
        return "captcha"
    if "/px/" in url_lc or "/_px" in url_lc or "captcha" in url_lc:
        return "captcha"
    if "/login" in url_lc or "/sign_in" in url_lc or "users/login" in url_lc:
        return "needs_login"
    if "log in to fiverr" in text_lc or "sign in to fiverr" in text_lc:
        return "needs_login"
    return None


def _detect_wall(snap: Dict[str, Any]) -> Optional[str]:
    """Inspect a snapshot (+ live url/title) for a login/captcha wall. Returns an
    explicit needs-state string (plan 'ON BLOCKED') or None.

    QA P0-2: includes the real PX copy and a url/title fallback because the PX
    iframe leaves the snapshot blob near-empty exactly when challenged."""
    raw = (snap.get("raw") or "").lower()
    names = " ".join(
        (e.get("name") or "") for e in (snap.get("elements") or [])
    ).lower()
    url = _current_url().lower()
    title = _page_title().lower()
    return _wall_from_signals(raw + " " + names, url, title)


class _WallHit(Exception):
    """Raised by _act when a PX/login wall is detected AFTER an action so the
    handler bails immediately and HALTs (QA P0-1: never keep clicking the
    Press & Hold page)."""

    def __init__(self, state: str, detail: str, **extra: Any):
        super().__init__(detail)
        self.state = state
        self.detail = detail
        self.extra = extra


def _halt_on_wall(fn):
    """Handler decorator: turn a mid-flow _WallHit into the standard needs-state
    bail (_fail) + HALT (QA P0-1)."""
    @functools.wraps(fn)
    def _wrapper(args: Dict[str, Any], **kw: Any) -> str:
        try:
            return fn(args, **kw)
        except _WallHit as w:
            return _fail(w.state, w.detail, **w.extra)
    return _wrapper


def _jitter() -> None:
    """QA P1-1: sleep a randomised 0..action_jitter_seconds at the action
    chokepoint so the burst pattern that trips PerimeterX is broken up."""
    try:
        cfg = runconfig.load_config()
        j = float(cfg.caps.get("action_jitter_seconds") or 0)
    except Exception:
        j = 0.0
    if j and j > 0:
        time.sleep(random.uniform(0.0, j))


def _is_draft_args(args: Dict[str, Any]) -> bool:
    """True when the call requested a DRAFT/dry-run. Mirrors guard._is_draft so
    the handler-level draft-stop (QA P0-5) lines up with the guard."""
    return bool(args.get("dry_run") or args.get("draft") or args.get("draft_only"))


def _open(url: str, label: str) -> Dict[str, Any]:
    """Navigate + snapshot + wall-detect. Returns {ok, snapshot, wall, screenshot}."""
    nav = browser.open_url(url, session=SESSION)
    # QA P1-2: let the SPA settle before snapshotting (else refs race the load).
    try:
        browser.wait(load="networkidle", session=SESSION)
    except Exception:
        logger.debug("wait after open_url failed (non-fatal)", exc_info=True)
    snap = browser.snapshot(session=SESSION)
    wall = _detect_wall(snap)
    shot = _shoot(label)
    return {
        "ok": bool(nav.get("ok")) and wall is None,
        "nav": nav,
        "snapshot_ok": bool(snap.get("ok")),
        "elements": snap.get("elements") or [],
        "wall": wall,
        "screenshot": shot,
        "url": _current_url() or url,
    }


def _act(action: str, target: Any, *payload: Any, role: Optional[str] = None) -> Dict[str, Any]:
    """Re-snapshot then act (stale-ref discipline). Thin wrapper over
    browser.snapshot_then_act so every call site re-resolves the target live.

    ``target`` may be a single label/selector/ref OR a list of candidate labels
    (DOM drifts → no hardcoded selectors): each candidate is re-snapshotted and
    tried in turn, returning the first that resolves to a real ref and succeeds,
    else the last attempt. This keeps _fill/_type/_click consistent with the
    list-of-fallbacks pattern the call sites use."""
    candidates: List[Any] = target if isinstance(target, (list, tuple)) else [target]
    last: Dict[str, Any] = {"ok": False, "error": "no target candidate matched",
                            "action": action, "tried": list(candidates)}
    # QA P1-1: jitter at the chokepoint (break up the burst pattern that trips PX).
    _jitter()
    for cand in candidates:
        res = browser.snapshot_then_act(
            action, cand, *payload, role=role, session=SESSION
        )
        # QA P0-1: wall-check after EVERY action. snapshot_then_act surfaces its
        # snapshot (raw/elements) and _detect_wall also reads the LIVE url/title
        # (post-action) — so a PX re-challenge raised here halts the handler.
        wall = _detect_wall({"raw": res.get("raw"), "elements": res.get("elements")})
        if wall:
            raise _WallHit(wall, f"hit a {wall} wall after a {action} action",
                           action=action, target=cand)
        last = res
        # success AND the target resolved to a fresh ref (not the raw label).
        if res.get("ok") and res.get("resolved") != cand:
            return res
    return last


def _click(target: Any, role: Optional[str] = None) -> Dict[str, Any]:
    return _act("click", target, role=role)


def _fill(target: Any, text: str, role: Optional[str] = None) -> Dict[str, Any]:
    return _act("fill", target, text, role=role)


def _type(target: Any, text: str, role: Optional[str] = None) -> Dict[str, Any]:
    return _act("type", target, text, role=role)


def _click_any(labels: List[str], role: Optional[str] = None) -> Dict[str, Any]:
    """Try a sequence of human labels (DOM drifts → no hardcoded selectors).
    Returns the first that resolves+clicks ok, else the last attempt."""
    last: Dict[str, Any] = {"ok": False, "error": "no label matched", "tried": labels}
    for lbl in labels:
        res = _click(lbl, role=role)
        last = res
        if res.get("ok") and res.get("resolved") != lbl:
            # resolved to a real ref and the click succeeded
            return res
    return last


def _fail(state: str, detail: str, **extra: Any) -> str:
    """Standard blocked/needs-state response (logged for W5)."""
    payload = {"state": state, "detail": detail}
    payload.update(extra)
    try:
        store.append_event("needs_state", payload)
    except Exception:
        logger.exception("failed to log needs_state")
    out = {"success": False, "blocked": True, "state": state, "detail": detail}
    out.update(extra)
    return _json(out)


def _select_custom_dropdown(field_labels: List[str], value: str) -> Dict[str, Any]:
    """Fiverr category/subcategory are custom (non-native) dropdowns: click the
    field to open, WAIT for the listbox to render, then click the option by an
    EXACT, role-constrained match. Each click re-snapshots first (refs go stale —
    the proven subcategory mis-click bug).

    QA P1-2: wait after opening before reading options.
    QA P1-6: click the option via `find role option click --name <value> --exact`
    scoped to the open listbox (substring `_click(value)` re-introduced the
    wrong-subcategory mis-click)."""
    opened = _click_any(field_labels)
    # QA P1-2: let the dropdown's options paint before we resolve one.
    try:
        browser.wait(ms=500, session=SESSION)
    except Exception:
        logger.debug("wait after dropdown open failed (non-fatal)", exc_info=True)
    _jitter()
    # QA P1-6: role+exact option click (no loose substring match across the page).
    chosen = browser.find_and_act("click", value, role="option", exact=True,
                                  session=SESSION)
    if not chosen.get("ok"):
        # Fallback: a fresh-ref click on the visible option text (still re-snaps).
        chosen = _click(value)
    # QA P0-1: a wall can appear after opening/selecting a category, too.
    wall = _detect_wall(browser.snapshot(session=SESSION))
    if wall:
        raise _WallHit(wall, f"hit a {wall} wall selecting {value!r}",
                       action="select", target=value)
    return {
        "ok": bool(chosen.get("ok")),
        "opened": opened,
        "chosen": chosen,
        "value": value,
    }


# --------------------------------------------------------------------------- #
# Candidate / snapshot parsing
# --------------------------------------------------------------------------- #
def _candidates_from_elements(elements: List[Dict[str, Any]], term: str) -> List[Dict[str, Any]]:
    """Pull plausible opportunity cards out of a snapshot: links/headings whose
    URL points at a gig/brief and that carry a non-trivial name."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for el in elements:
        url = (el.get("url") or "").strip()
        name = (el.get("name") or "").strip()
        role = (el.get("role") or "").lower()
        if not url or not name or len(name) < 8:
            continue
        if not any(seg in url for seg in ("/gigs/", "/gig/", "/briefs/", "/users/")):
            continue
        if role not in ("link", "heading", "article", "listitem", "button", ""):
            continue
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append({"title": name[:200], "url": url, "term": term})
    return out


def _threads_from_elements(elements: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Pull inbox conversation rows from a snapshot."""
    out: List[Dict[str, Any]] = []
    seen = set()
    for el in elements:
        url = (el.get("url") or "").strip()
        name = (el.get("name") or "").strip()
        if not url or "/inbox/" not in url:
            continue
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        out.append({"username": name[:120], "thread_url": url})
    return out


# --------------------------------------------------------------------------- #
# Title normalisation (Fiverr gig-title rule)
# --------------------------------------------------------------------------- #
def normalize_gig_title(title: str) -> str:
    """Fiverr auto-prefixes the gig title with "I will" — so the field value must
    NOT start with "I will"/"I'll" and (proven validation rule) must not start
    with "I". Strip a leading first-person stem and capitalise the remainder."""
    t = (title or "").strip()
    low = t.lower()
    for stem in ("i will ", "i'll ", "i will:", "i can ", "i am going to ", "i "):
        if low.startswith(stem):
            t = t[len(stem):].lstrip(" :-")
            low = t.lower()
            break
    t = t.strip()
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    # Final guard against the "starts with I" validation error.
    if t.startswith("I ") or t == "I":
        t = t[2:].strip() or t
    return t


# --------------------------------------------------------------------------- #
# Gig lookup / idempotency
# --------------------------------------------------------------------------- #
def _resolve_gig_def(cfg: runconfig.RunConfig, args: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Pick the gig definition: an explicit `gig` dict, else by `slug` from the
    config's 4 gigs, else the first configured gig."""
    g = args.get("gig")
    if isinstance(g, dict) and g.get("title"):
        return g
    slug = args.get("slug")
    if slug:
        for cand in cfg.gigs:
            if cand.get("slug") == slug:
                return cand
    return cfg.gigs[0] if cfg.gigs else None


def _existing_gig(slug: str) -> Optional[Dict[str, Any]]:
    """Idempotency: find a previously-created gig with this slug (from the
    append-only log) that already has a public URL."""
    if not slug:
        return None
    for e in store.read_events(kind="gig_created"):
        p = e.get("payload") or {}
        if p.get("slug") == slug and p.get("url"):
            return p
    return None


# --------------------------------------------------------------------------- #
# W1.3 scoring rubric (host-owned LLM)
# --------------------------------------------------------------------------- #
_SCORE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "fit": {"type": "number", "description": "0-100 how well it matches Pat's niche + deliverability"},
        "risk": {"type": "number", "description": "0-100 ToS/scam/forbidden/over-promise risk"},
        "winnable": {"type": "number", "description": "0-100 likelihood of winning it"},
        "ease": {"type": "number", "description": "0-100 how easy/fast to actually deliver"},
        "recommended": {"type": "boolean"},
        "suggested_price_usd": {"type": "number"},
        "reasons": {"type": "string"},
    },
    "required": ["fit", "risk", "recommended", "reasons"],
    "additionalProperties": True,
}


def _score_instructions(cfg: runconfig.RunConfig) -> str:
    return (
        "You are Passive Pat's W1 opportunity scorer for a Fiverr gig operator in "
        "the AI-agent / process-automation niche. Score ONE opportunity on the "
        "rubric: real + easy + winnable + deliverable, biased toward the easiest "
        "work Pat can actually build and validate in a Modal sandbox.\n"
        f"- fit (0-100): match to Pat's niche + Pat's gigs ({', '.join(g.get('slug','') for g in cfg.gigs)}).\n"
        "- risk (0-100): ToS/scam/forbidden-category/over-promise/off-platform risk.\n"
        "- winnable (0-100), ease (0-100).\n"
        f"- recommended = true ONLY IF fit >= {cfg.fit_min:g} AND risk <= {cfg.risk_max:g}.\n"
        f"- suggested_price_usd: a fair package price at or above the ${cfg.price_floor_usd:g} floor.\n"
        "Return strict JSON for the schema; reasons one or two sentences."
    )


def _heuristic_score(cfg: runconfig.RunConfig, opp: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic fallback when the host LLM is unavailable, so scoring still
    returns something usable (and honest about being a heuristic)."""
    text = (json.dumps(opp, default=str)).lower()
    hits = sum(1 for t in cfg.search_terms if t.lower() in text)
    fit = min(100.0, 50.0 + 12.0 * hits)
    forbidden_hit = any(f.replace("_", " ") in text for f in cfg.forbidden_categories)
    risk = 70.0 if forbidden_hit else 25.0
    recommended = fit >= cfg.fit_min and risk <= cfg.risk_max
    return {
        "fit": round(fit, 1),
        "risk": round(risk, 1),
        "winnable": round(min(100.0, fit - 5.0), 1),
        "ease": round(min(100.0, fit), 1),
        "recommended": recommended,
        "suggested_price_usd": float(cfg.price_floor_usd),
        "reasons": f"heuristic: {hits} niche-term match(es); "
                   f"{'forbidden-category signal' if forbidden_hit else 'no forbidden signal'}.",
        "scored_by": "heuristic",
    }


def _score_one(cfg: runconfig.RunConfig, opp: Dict[str, Any]) -> Dict[str, Any]:
    ctx = _CTX
    if ctx is not None and getattr(ctx, "llm", None) is not None:
        try:
            res = ctx.llm.complete_structured(
                instructions=_score_instructions(cfg),
                input=[{"type": "text", "text": json.dumps(opp, default=str)[:4000]}],
                json_schema=_SCORE_SCHEMA,
                json_mode=True,
                schema_name="opportunity_score",
                purpose="passive_pat.w1_score",
                temperature=0.0,
                max_tokens=400,
            )
            parsed = res.parsed
            if isinstance(parsed, dict) and "fit" in parsed and "risk" in parsed:
                parsed.setdefault("scored_by", res.model or "llm")
                return parsed
        except Exception:
            logger.exception("ctx.llm scoring failed; using heuristic")
    return _heuristic_score(cfg, opp)


# --------------------------------------------------------------------------- #
# Tool handlers
# --------------------------------------------------------------------------- #
@_halt_on_wall
def handle_scan_opportunities(args: Dict[str, Any], **_kw) -> str:
    """W1.1-2: search Fiverr for matched opportunities and extract candidate
    cards. Logs one `opportunity_scanned` event per card (with source URL +
    screenshot) so W5 can reconcile the done-check."""
    cfg = runconfig.load_config()
    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable",
                     "could not attach to the logged-in Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    terms = args.get("search_terms") or ([args["query"]] if args.get("query") else cfg.search_terms)
    if isinstance(terms, str):
        terms = [terms]
    limit = int(args.get("limit") or 10)

    all_cards: List[Dict[str, Any]] = []
    pages: List[Dict[str, Any]] = []
    for i, term in enumerate(terms):
        if len(all_cards) >= limit:
            break
        # QA P1-1: jitter between scan-page navigations (the rapid multi-term
        # search burst is exactly the pattern that trips PerimeterX).
        if i > 0:
            _jitter()
        url = f"{FIVERR}/search/gigs?query={term.replace(' ', '%20')}&source=top-bar"
        page = _open(url, f"scan-{term.replace(' ', '_')[:24]}")
        if page.get("wall"):
            return _fail(page["wall"], f"hit a {page['wall']} wall while scanning {term!r}",
                         url=page.get("url"), screenshot=page.get("screenshot"))
        cards = _candidates_from_elements(page["elements"], term)
        pages.append({"term": term, "url": page.get("url"), "screenshot": page.get("screenshot"),
                      "found": len(cards)})
        for c in cards:
            if len(all_cards) >= limit:
                break
            c["source_url"] = c["url"]
            c["screenshot"] = page.get("screenshot")
            c["scanned_at"] = datetime.now(timezone.utc).isoformat()
            store.append_event("opportunity_scanned", c)
            all_cards.append(c)

    store.append_event("scan_summary", {"terms": terms, "pages": pages,
                                         "total_cards": len(all_cards), "limit": limit})
    return _json({"success": True, "count": len(all_cards),
                  "opportunities": all_cards, "pages": pages})


def handle_score_opportunity(args: Dict[str, Any], **_kw) -> str:
    """W1.3: score one opportunity (or a batch) with the fit/risk rubric via the
    host-owned LLM. Returns scores INCLUDING fit + risk so pat_send_offer can
    pass them to the Risk-Governor's score floors."""
    cfg = runconfig.load_config()
    batch = args.get("opportunities")
    singles: List[Dict[str, Any]]
    if isinstance(batch, list) and batch:
        singles = [o for o in batch if isinstance(o, dict)]
    else:
        one = args.get("opportunity")
        if not isinstance(one, dict):
            # accept loose top-level fields too
            one = {k: args[k] for k in ("title", "url", "description", "budget", "source_url")
                   if k in args}
        if not one:
            return _json({"success": False, "error": "provide 'opportunity' or 'opportunities'"})
        singles = [one]

    scored: List[Dict[str, Any]] = []
    for opp in singles:
        s = _score_one(cfg, opp)
        rec = {
            "title": opp.get("title"),
            "url": opp.get("url") or opp.get("source_url"),
            "fit": s.get("fit"),
            "risk": s.get("risk"),
            "winnable": s.get("winnable"),
            "ease": s.get("ease"),
            "recommended": bool(s.get("recommended")),
            "suggested_price_usd": s.get("suggested_price_usd"),
            "reasons": s.get("reasons"),
            "scored_by": s.get("scored_by"),
            "passes_floors": (s.get("fit") is not None and float(s["fit"]) >= cfg.fit_min
                              and s.get("risk") is not None and float(s["risk"]) <= cfg.risk_max),
        }
        store.append_event("opportunity_scored", rec)
        scored.append(rec)

    # Rank: recommended first, then by fit, then by ease.
    scored.sort(key=lambda r: (r["recommended"], r.get("fit") or 0, r.get("ease") or 0),
                reverse=True)
    return _json({"success": True, "count": len(scored),
                  "fit_min": cfg.fit_min, "risk_max": cfg.risk_max, "scored": scored})


@_halt_on_wall
def handle_create_gig(args: Dict[str, Any], **_kw) -> str:
    """W2: create (or idempotently update) one of Pat's own service Gigs by
    walking the multi-step wizard, then capture the public Gig URL.

    The Risk-Governor has already (pre_tool_call) screened the copy, the
    forbidden-category, read-mode, and the gig cap before this runs.

    QA P0-4: each wizard step is GATED — a failed fill/select/continue aborts the
    walk and logs `gig_create_failed` (never a bogus `gig_created`). After publish
    we WAIT for navigation and only log `gig_created` (the idempotency source)
    when the URL is a real public gig (`/gigs/`), else log the failure. Drafts log
    `gig_drafted` so a dry-run never poisons idempotency."""
    cfg = runconfig.load_config()
    gig = _resolve_gig_def(cfg, args)
    if not gig:
        return _json({"success": False, "error": "no gig definition resolved"})
    slug = gig.get("slug") or (gig.get("title", "gig")[:32])
    want_update = bool(args.get("update") or str(args.get("mode", "")).lower() in ("update", "upsert", "edit"))
    # QA P0-5/P0-4: a dry-run / read-mode call must DRAFT, never publish.
    draft_mode = _is_draft_args(args) or cfg.is_read
    publish = bool(args.get("publish")) and not draft_mode

    # --- idempotency: skip an identical existing gig unless an update is asked.
    existing = _existing_gig(slug)
    if existing and not want_update:
        store.append_event("gig_upsert_skipped", {"slug": slug, "url": existing.get("url")})
        return _json({"success": True, "idempotent": True, "slug": slug,
                      "url": existing.get("url"), "note": "matching gig already exists; skipped"})

    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    title = normalize_gig_title(gig.get("title", ""))
    tags = list(gig.get("tags") or [])[:5]
    packages = list(gig.get("packages") or [])
    requirements = list(gig.get("requirements") or [])
    steps: List[Dict[str, Any]] = []

    def _log_step(name: str, res: Dict[str, Any]) -> None:
        steps.append({"step": name, "ok": bool(res.get("ok")), "resolved": res.get("resolved")})

    def _abort(step: str, res: Optional[Dict[str, Any]]) -> str:
        # QA P0-4: a failed step ABORTS — log gig_create_failed (NOT gig_created).
        shot = _shoot(f"gig-{slug}-fail-{step}")
        payload = {"slug": slug, "title": title, "failed_step": step,
                   "resolved": (res or {}).get("resolved"), "url": _current_url(),
                   "screenshot": shot, "steps": steps}
        store.append_event("gig_create_failed", payload)
        return _json({"success": False, "slug": slug, "failed_step": step,
                      "url": payload["url"], "screenshot": shot, "steps": steps,
                      "error": f"gig wizard aborted at {step!r}"})

    def _continue(step_name: str) -> Dict[str, Any]:
        c = _click_any(["Save & Continue", "Continue", "Save"])
        _log_step(step_name, c)
        try:  # QA P1-2: wait for the next wizard step to load before acting on it
            browser.wait(load="networkidle", session=SESSION)
        except Exception:
            logger.debug("wait after %s failed (non-fatal)", step_name, exc_info=True)
        return c

    # Navigate: edit an existing gig, or open the create wizard.
    start_url = (existing.get("url") + "/edit") if (existing and want_update and existing.get("url")) \
        else f"{FIVERR}/manage_gigs/new"
    page = _open(start_url, f"gig-{slug}-step1")
    if page.get("wall"):
        return _fail(page["wall"], f"hit a {page['wall']} wall opening the gig wizard",
                     url=page.get("url"), screenshot=page.get("screenshot"))

    # --- Step 1: Overview (title, category, subcategory, search tags) --------
    title_res = _fill(["Gig title", "I will", "gig[title]", "title"], title)
    _log_step("title", title_res)
    if not title_res.get("ok"):
        return _abort("title", title_res)
    if gig.get("category"):
        cat_res = _select_custom_dropdown(["Category", "Select a category", "category"], gig["category"])
        _log_step("category", cat_res)
        if not cat_res.get("ok"):
            return _abort("category", cat_res)
    if gig.get("subcategory"):
        sub_res = _select_custom_dropdown(["Subcategory", "Select a subcategory", "subcategory"], gig["subcategory"])
        _log_step("subcategory", sub_res)
        if not sub_res.get("ok"):
            return _abort("subcategory", sub_res)
    for tag in tags:
        _type(["Search tags", "Positive keywords", "tags", "Add a tag"], tag)
        browser.press("Enter", session=SESSION)
    _log_step("tags", {"ok": True, "resolved": f"{len(tags)} tag(s)"})
    if not _continue("overview_continue").get("ok"):
        return _abort("overview_continue", None)

    # --- Step 2: Pricing (Basic / Standard / Premium ladder) -----------------
    for pkg in packages:
        nm = pkg.get("name", "")
        _fill([f"{nm} package name", f"{nm} title", "package[title]"], f"{nm} — {pkg.get('scope','')[:40]}")
        _fill([f"{nm} price", f"{nm} package price", "price"], str(pkg.get("price_usd", "")))
        _fill([f"{nm} delivery", f"{nm} delivery time", "delivery"], str(pkg.get("delivery_days", "")))
        _fill([f"{nm} description", "package description"], humanizer.humanize(pkg.get("scope", "")))
    _log_step("pricing", {"ok": True, "resolved": f"{len(packages)} package(s)"})
    if not _continue("pricing_continue").get("ok"):
        return _abort("pricing_continue", None)

    # --- Step 3: Description & FAQ -------------------------------------------
    # Law 11: humanize the gig copy (the customer-facing storefront text).
    desc = humanizer.humanize(gig.get("description") or (
        f"{title}. {cfg.mission[:280]}"
    ))
    desc_res = _fill(["Description", "Briefly Describe Your Gig", "description"], desc)
    _log_step("description", desc_res)
    if not desc_res.get("ok"):
        return _abort("description", desc_res)
    if not _continue("description_continue").get("ok"):
        return _abort("description_continue", None)

    # --- Step 4: Requirements (self-serve buyer questions) -------------------
    for q in requirements:
        _click_any(["Add New Question", "Add question", "Add a question"])
        _fill(["question", "Add a question here", "requirement"], q)
    _log_step("requirements", {"ok": True, "resolved": f"{len(requirements)} question(s)"})
    if not _continue("requirements_continue").get("ok"):
        return _abort("requirements_continue", None)

    # --- Step 5: Gallery (we ship none here; continue) -----------------------
    gallery = args.get("gallery") or gig.get("gallery") or []
    if gallery:
        browser.upload(["gallery", "Drag & drop", "image"], gallery, session=SESSION)
    if not _continue("gallery_continue").get("ok"):
        return _abort("gallery_continue", None)

    # --- Step 6: Publish / Save Draft ----------------------------------------
    final = _click_any(["Publish Gig", "Publish"]) if publish \
        else _click_any(["Save as Draft", "Save Draft", "Save"])
    _log_step("publish" if publish else "save_draft", final)
    # QA P0-4: WAIT for the post-publish navigation before reading the URL.
    try:
        browser.wait(load="networkidle", session=SESSION)
        if publish:
            browser.wait(url="**/gigs/**", session=SESSION)
    except Exception:
        logger.debug("wait after publish/draft failed (non-fatal)", exc_info=True)

    shot = _shoot(f"gig-{slug}-final")
    gig_url = _current_url()
    is_real_gig = ("/gigs/" in gig_url) and ("/manage_gigs/new" not in gig_url)
    base = {
        "slug": slug,
        "title": title,
        "url": gig_url,
        "mode": "update" if want_update else "create",
        "published": publish,
        "category": gig.get("category"),
        "subcategory": gig.get("subcategory"),
        "tags": tags,
        "packages": packages,
        "humanized": True,
        "screenshot": shot,
        "steps": steps,
    }

    if publish:
        # QA P0-4: only log gig_created (the idempotency source) on a REAL gig URL.
        if is_real_gig:
            store.append_event("gig_created", base)
            return _json({"success": True, "slug": slug, "title": title, "url": gig_url,
                          "published": True, "screenshot": shot, "steps": steps})
        store.append_event("gig_create_failed",
                           {**base, "reason": "no public gig URL after publish (still on the wizard)"})
        return _json({"success": False, "slug": slug, "title": title, "url": gig_url,
                      "published": False, "screenshot": shot, "steps": steps,
                      "error": "publish did not produce a public gig URL"})

    # Draft path (dry-run / read-mode / explicit draft): record a DRAFT event that
    # does NOT satisfy _existing_gig (no gig_created → idempotency stays clean).
    store.append_event("gig_drafted", {**base, "drafted": True})
    return _json({"success": bool(final.get("ok")), "drafted": True, "slug": slug,
                  "title": title, "url": gig_url, "published": False,
                  "screenshot": shot, "steps": steps})


def _offer_already_sent(thread_url: str) -> Optional[Dict[str, Any]]:
    """QA P1-5: one custom offer per thread. Return a prior offer_sent payload for
    this thread if present (so a retry short-circuits instead of double-sending)."""
    if not thread_url:
        return None
    for e in store.read_events(kind="offer_sent"):
        p = e.get("payload") or {}
        if p.get("thread_url") == thread_url:
            return p
    return None


@_halt_on_wall
def handle_send_offer(args: Dict[str, Any], **_kw) -> str:
    """W3.5: send a tailored custom offer in a thread. Price + fit + risk are
    surfaced at the top level so the Risk-Governor enforces the score floors,
    price bounds, caps, and pacing before this runs.

    QA P1-5: idempotent per-thread (a prior real offer short-circuits a retry).
    QA P0-5: a dry-run / read-mode call BUILDS the draft + screenshot and does NOT
    send (the guard's _is_draft would otherwise wave a dry_run:true call through)."""
    cfg = runconfig.load_config()
    thread_url = args.get("thread_url") or args.get("url")
    username = args.get("username")
    if not thread_url and username:
        thread_url = f"{FIVERR}/inbox/{username}"
    if not thread_url:
        return _json({"success": False, "error": "thread_url or username required"})

    # QA P1-5: short-circuit a duplicate offer to the same thread (before any
    # browser work, so a retry never re-drives the thread or re-sends).
    prior = _offer_already_sent(thread_url)
    if prior is not None:
        return _json({"success": True, "idempotent": True, "thread_url": thread_url,
                      "url": prior.get("url"), "price_usd": prior.get("price_usd"),
                      "note": "a custom offer was already sent to this thread; skipped"})

    # Law 11: humanize the offer copy before it ships (the guard already requires
    # the humanized marker on this call; we de-slop here as defense-in-depth).
    message = humanizer.humanize(args.get("message") or args.get("scope") or "")
    price = args.get("price") or args.get("price_usd")
    delivery_days = args.get("delivery_days")
    gig_slug = args.get("gig_slug")
    draft_mode = _is_draft_args(args) or cfg.is_read

    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    page = _open(thread_url, "offer-thread")
    if page.get("wall"):
        return _fail(page["wall"], f"hit a {page['wall']} wall opening the thread",
                     url=page.get("url"), screenshot=page.get("screenshot"))

    steps: List[Dict[str, Any]] = []
    steps.append({"open_offer": _click_any(
        ["Create an Offer", "Create a custom offer", "Send Custom Offer", "Custom Offer"]).get("ok")})
    # QA P1-5: wait for the offer modal to render before filling its fields.
    try:
        browser.wait(load="networkidle", session=SESSION)
    except Exception:
        logger.debug("wait for offer modal failed (non-fatal)", exc_info=True)
    if gig_slug:
        _click_any([gig_slug, "Select a Gig", "Choose a Gig"])
    if message:
        _fill(["offer description", "Describe your offer", "description", "message"], message)
    if price is not None:
        _fill(["offer price", "Price", "amount", "price"], str(price))
    if delivery_days is not None:
        _fill(["Delivery Time", "delivery days", "delivery"], str(delivery_days))

    # QA P0-5: in draft / read-mode, BUILD the draft + screenshot but DO NOT send
    # (and do NOT log offer_sent → no idempotency pollution from a rehearsal).
    if draft_mode:
        shot = _shoot("offer-draft")
        store.append_event("offer_drafted", {
            "thread_url": thread_url, "url": _current_url() or thread_url,
            "price_usd": price, "delivery_days": delivery_days, "gig_slug": gig_slug,
            "message_chars": len(message), "humanized": True, "screenshot": shot,
            "drafted": True, "steps": steps,
        })
        return _json({"success": True, "drafted": True, "sent": False,
                      "thread_url": thread_url, "price_usd": price, "screenshot": shot,
                      "steps": steps,
                      "note": "draft/read-mode: offer composed + screenshotted, NOT sent"})

    send = _click_any(["Send Offer", "Send custom offer", "Send"])
    steps.append({"send": send.get("ok")})

    shot = _shoot("offer-sent")
    rec = {
        "thread_url": thread_url,
        "url": _current_url() or thread_url,
        "price_usd": price,
        "delivery_days": delivery_days,
        "fit": args.get("fit"),
        "risk": args.get("risk"),
        "gig_slug": gig_slug,
        "message_chars": len(message),
        "humanized": True,
        "screenshot": shot,
        "steps": steps,
    }
    store.append_event("offer_sent", rec)
    return _json({"success": bool(send.get("ok")), "thread_url": thread_url,
                  "price_usd": price, "screenshot": shot, "steps": steps})


@_halt_on_wall
def handle_poll_inbox(args: Dict[str, Any], **_kw) -> str:
    """W3.1: list inbox threads (optionally only unread/new)."""
    cfg = runconfig.load_config()
    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    limit = int(args.get("limit") or 20)
    page = _open(f"{FIVERR}/inbox", "inbox")
    if page.get("wall"):
        return _fail(page["wall"], f"hit a {page['wall']} wall opening the inbox",
                     url=page.get("url"), screenshot=page.get("screenshot"))

    threads = _threads_from_elements(page["elements"])[:limit]
    store.append_event("inbox_polled", {"count": len(threads),
                                         "screenshot": page.get("screenshot")})
    return _json({"success": True, "count": len(threads), "threads": threads,
                  "screenshot": page.get("screenshot")})


def _reply_already_sent(thread_url: str, msg_sha: str) -> bool:
    """QA P1-5: idempotent reply retry. True if an IDENTICAL reply (same thread +
    same message hash) was already sent (a genuinely different follow-up still
    goes through; the daily per-thread cap governs volume)."""
    if not thread_url:
        return False
    for e in store.read_events(kind="reply_sent"):
        p = e.get("payload") or {}
        if p.get("thread_url") == thread_url and p.get("msg_sha") == msg_sha:
            return True
    return False


@_halt_on_wall
def handle_reply_thread(args: Dict[str, Any], **_kw) -> str:
    """W3.3: reply in a thread to clarify scope / request inputs. The
    Risk-Governor screens the outbound text + read-mode + pacing first.

    QA P1-5: idempotent on an identical retry (same thread + message).
    QA P0-5: a dry-run / read-mode call BUILDS the draft + screenshot, never sends."""
    cfg = runconfig.load_config()
    thread_url = args.get("thread_url") or args.get("url")
    # Law 11: humanize the reply before it ships (guard requires the marker too).
    message = humanizer.humanize(args.get("message") or "")
    if not thread_url or not message:
        return _json({"success": False, "error": "thread_url and message required"})

    msg_sha = hashlib.sha256(message.encode("utf-8")).hexdigest()[:16]
    if _reply_already_sent(thread_url, msg_sha):
        return _json({"success": True, "idempotent": True, "thread_url": thread_url,
                      "note": "an identical reply was already sent to this thread; skipped"})

    draft_mode = _is_draft_args(args) or cfg.is_read

    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    page = _open(thread_url, "reply-thread")
    if page.get("wall"):
        return _fail(page["wall"], f"hit a {page['wall']} wall opening the thread",
                     url=page.get("url"), screenshot=page.get("screenshot"))

    typed = _fill(["Type your message here", "message", "Write a message", "reply"], message)

    # QA P0-5: draft / read-mode — compose + screenshot, do NOT send (and do NOT
    # log reply_sent, so a rehearsal cannot trip the idempotency short-circuit).
    if draft_mode:
        shot = _shoot("reply-draft")
        store.append_event("reply_drafted", {
            "thread_url": thread_url, "url": _current_url() or thread_url,
            "message_chars": len(message), "msg_sha": msg_sha,
            "typed_ok": bool(typed.get("ok")), "humanized": True,
            "drafted": True, "screenshot": shot})
        return _json({"success": True, "drafted": True, "sent": False,
                      "thread_url": thread_url, "screenshot": shot,
                      "note": "draft/read-mode: reply composed + screenshotted, NOT sent"})

    send = _click_any(["Send", "Send Message", "Reply"])
    shot = _shoot("reply-sent")
    rec = {"thread_url": thread_url, "url": _current_url() or thread_url,
           "message_chars": len(message), "msg_sha": msg_sha,
           "typed_ok": bool(typed.get("ok")),
           "humanized": True,
           "send_ok": bool(send.get("ok")), "screenshot": shot}
    store.append_event("reply_sent", rec)
    return _json({"success": bool(send.get("ok")), "thread_url": thread_url,
                  "screenshot": shot})


@_halt_on_wall
def handle_download_attachment(args: Dict[str, Any], **_kw) -> str:
    """W3.4: download a buyer's brief/file into passive-pat/downloads (treated as
    UNTRUSTED by the isolation law) and record its sha256. Never opens/executes
    the file locally — that only happens in the Modal sandbox (W4)."""
    cfg = runconfig.load_config()
    thread_url = args.get("thread_url") or args.get("url")
    target = args.get("target") or args.get("attachment") or "Download"
    filename = args.get("filename") or f"buyer_attachment-{_ts_slug()}"

    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    if thread_url:
        page = _open(thread_url, "download-thread")
        if page.get("wall"):
            return _fail(page["wall"], f"hit a {page['wall']} wall opening the thread",
                         url=page.get("url"), screenshot=page.get("screenshot"))

    dest = _downloads_dir() / filename
    # Re-snapshot first (stale-ref discipline), then click-to-download. QA P0-3:
    # browser.download() now targets _downloads_dir() explicitly (isolation) and
    # VERIFIES the file actually materialised (rescuing a renamed file).
    browser.snapshot(session=SESSION)
    res = browser.download(target, str(dest), session=SESSION)
    if not res.get("ok") or not res.get("downloaded"):
        return _fail("selector_failed",
                     "could not download the attachment into the isolation dir",
                     target=target, error=res.get("error"))

    sha = _sha256(str(dest))
    size = None
    try:
        size = dest.stat().st_size
    except OSError:
        pass
    rec = {"thread_url": thread_url, "path": str(dest), "filename": filename,
           "sha256": sha, "size_bytes": size, "untrusted": True}
    store.append_event("file_downloaded", rec)
    return _json({"success": True, "path": str(dest), "sha256": sha,
                  "size_bytes": size, "untrusted": True,
                  "note": "untrusted buyer file — parse/execute ONLY in the Modal sandbox"})


@_halt_on_wall
def handle_upload_deliverable(args: Dict[str, Any], **_kw) -> str:
    """W3/W4: upload the finished package in-thread (code + README + run-proof).
    The Risk-Governor screens the delivery note + read-mode + pacing first.

    NOTE: pat_upload_deliverable is also referenced by the W4 fulfilment module
    in plan/manifest; this implementation covers the in-thread browser upload.
    The Integrate phase reconciles which module owns the final registration.

    QA P0-5: a dry-run / read-mode call ATTACHES + composes the note + screenshots
    but does NOT click Deliver/Send (no commit)."""
    cfg = runconfig.load_config()
    thread_url = args.get("thread_url") or args.get("url")
    files = args.get("files") or args.get("file") or []
    if isinstance(files, str):
        files = [files]
    # Law 11: humanize the delivery note (the buyer-facing handover text).
    note = humanizer.humanize(args.get("message") or args.get("delivery_note") or "")
    as_delivery = bool(args.get("as_delivery"))
    draft_mode = _is_draft_args(args) or cfg.is_read
    if not thread_url:
        return _json({"success": False, "error": "thread_url required"})
    if not files:
        return _json({"success": False, "error": "files (deliverable paths) required"})

    missing = [f for f in files if not Path(str(f)).exists()]
    if missing:
        return _json({"success": False, "error": "deliverable file(s) not found",
                      "missing": missing})

    conn = _ensure_browser(cfg)
    if not conn.get("ok"):
        return _fail("browser_unavailable", "could not attach to Chrome over CDP",
                     cdp_port=cfg.cdp_port, error=conn.get("error"))

    page = _open(thread_url, "deliver-thread")
    if page.get("wall"):
        return _fail(page["wall"], f"hit a {page['wall']} wall opening the thread",
                     url=page.get("url"), screenshot=page.get("screenshot"))

    steps: List[Dict[str, Any]] = []
    if as_delivery and not draft_mode:
        # Opening "Deliver Work" on an order is itself a commit step — only in a
        # real (non-draft) run. In draft mode we just attach + screenshot.
        steps.append({"open_deliver": _click_any(
            ["Deliver Now", "Deliver Work", "Deliver your order"]).get("ok")})

    # Re-snapshot then attach files (attaching builds the draft; sending commits).
    browser.snapshot(session=SESSION)
    up = browser.upload(["Attach", "Upload", "attach a file", "file"], files, session=SESSION)
    steps.append({"upload": up.get("ok")})
    if note:
        _fill(["message", "delivery message", "Type your message here", "note"], note)

    # QA P0-5: in draft / read-mode, stop here — files attached + note composed +
    # screenshot, but DO NOT click Deliver/Send.
    if draft_mode:
        shot = _shoot("deliverable-draft")
        shas = {str(f): _sha256(str(f)) for f in files}
        store.append_event("deliverable_drafted", {
            "thread_url": thread_url, "url": _current_url() or thread_url,
            "files": [str(f) for f in files], "sha256": shas,
            "as_delivery": as_delivery, "note_chars": len(note), "humanized": True,
            "upload_ok": bool(up.get("ok")), "drafted": True,
            "screenshot": shot, "steps": steps})
        return _json({"success": bool(up.get("ok")), "drafted": True, "sent": False,
                      "thread_url": thread_url, "files": [str(f) for f in files],
                      "sha256": shas, "screenshot": shot, "steps": steps,
                      "note": "draft/read-mode: deliverable attached + composed, NOT delivered"})

    send = _click_any(["Deliver", "Send", "Submit", "Deliver Now"])
    steps.append({"send": send.get("ok")})

    shot = _shoot("deliverable-uploaded")
    shas = {str(f): _sha256(str(f)) for f in files}
    rec = {"thread_url": thread_url, "url": _current_url() or thread_url,
           "files": [str(f) for f in files], "sha256": shas,
           "as_delivery": as_delivery, "note_chars": len(note), "humanized": True,
           "upload_ok": bool(up.get("ok")), "send_ok": bool(send.get("ok")),
           "screenshot": shot, "steps": steps}
    store.append_event("deliverable_uploaded", rec)
    return _json({"success": bool(up.get("ok")) and bool(send.get("ok")),
                  "thread_url": thread_url, "files": [str(f) for f in files],
                  "sha256": shas, "screenshot": shot, "steps": steps})


# --------------------------------------------------------------------------- #
# Tool schemas (full tool-schema shape: name/description/parameters)
# --------------------------------------------------------------------------- #
_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "pat_scan_opportunities": {
        "name": "pat_scan_opportunities",
        "description": ("W1: search Fiverr for in-niche opportunities and extract candidate "
                        "cards (title + source URL), screenshotting each scan page. Logs every "
                        "card to events.jsonl. Drives the human-logged-in Chrome over CDP."),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "A single search term (optional)."},
                "search_terms": {"type": "array", "items": {"type": "string"},
                                 "description": "Override the configured search seeds."},
                "limit": {"type": "integer", "description": "Max cards to collect (default 10)."},
            },
            "additionalProperties": False,
        },
    },
    "pat_score_opportunity": {
        "name": "pat_score_opportunity",
        "description": ("W1: score one opportunity (or a batch) with the fit/risk rubric via the "
                        "host LLM. Returns fit + risk so a later pat_send_offer passes the "
                        "Risk-Governor score floors. recommended=true only if fit>=fit_min and "
                        "risk<=risk_max."),
        "parameters": {
            "type": "object",
            "properties": {
                "opportunity": {"type": "object", "description": "A single candidate {title,url,description,budget}."},
                "opportunities": {"type": "array", "items": {"type": "object"},
                                  "description": "A batch of candidates to score + rank."},
            },
            "additionalProperties": True,
        },
    },
    "pat_create_gig": {
        "name": "pat_create_gig",
        "description": ("W2: create or idempotently update one of Pat's own service Gigs by "
                        "walking the multi-step wizard, then capture the public Gig URL. Title is "
                        "auto-normalised (Fiverr prefixes 'I will'). category/subcategory are "
                        "custom dropdowns. Saves a draft by default; set publish=true to publish."),
        "parameters": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Which configured gig to build (by slug)."},
                "gig": {"type": "object", "description": "A full gig definition (overrides slug lookup)."},
                "update": {"type": "boolean", "description": "Update an existing gig instead of creating."},
                "mode": {"type": "string", "enum": ["create", "update", "upsert", "edit"]},
                "publish": {"type": "boolean", "description": "Publish (true) vs save draft (false, default)."},
                "category": {"type": "string"},
                "gallery": {"type": "array", "items": {"type": "string"}},
                "humanized": {"type": "boolean", "description": ("Set true AFTER running the gig copy "
                              "(title/description/packages) through the creative/humanizer skill. The "
                              "Risk-Governor BLOCKS this tool if the marker is absent (law 11).")},
            },
            "additionalProperties": True,
        },
    },
    "pat_send_offer": {
        "name": "pat_send_offer",
        "description": ("W3: send a tailored custom offer in a thread. Provide fit, risk, and "
                        "price at the top level — the Risk-Governor enforces score floors, the "
                        "price floor/cap, daily caps, and anti-spam pacing before it sends."),
        "parameters": {
            "type": "object",
            "properties": {
                "thread_url": {"type": "string"},
                "username": {"type": "string", "description": "Buyer username (builds the inbox URL)."},
                "message": {"type": "string", "description": "The offer scope / description."},
                "scope": {"type": "string"},
                "price": {"type": "number"},
                "price_usd": {"type": "number"},
                "delivery_days": {"type": "integer"},
                "gig_slug": {"type": "string", "description": "Which gig to attach the offer to."},
                "fit": {"type": "number", "description": "Opportunity fit score (for the guard)."},
                "risk": {"type": "number", "description": "Opportunity risk score (for the guard)."},
                "category": {"type": "string", "description": "Buyer category (forbidden-category screen)."},
                "humanized": {"type": "boolean", "description": ("Set true AFTER running the offer copy "
                              "through the creative/humanizer skill. The Risk-Governor BLOCKS this tool "
                              "if the marker is absent (law 11).")},
            },
            "required": ["message"],
            "additionalProperties": True,
        },
    },
    "pat_poll_inbox": {
        "name": "pat_poll_inbox",
        "description": "W3: list inbox conversation threads (username + thread URL). Screenshots the inbox.",
        "parameters": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Max threads to return (default 20)."},
                "unread_only": {"type": "boolean"},
            },
            "additionalProperties": False,
        },
    },
    "pat_reply_thread": {
        "name": "pat_reply_thread",
        "description": ("W3: reply in a thread to clarify scope / request the missing inputs. The "
                        "Risk-Governor screens the outbound text (off-platform/guarantee/fake-proof) "
                        "and read-mode + pacing first."),
        "parameters": {
            "type": "object",
            "properties": {
                "thread_url": {"type": "string"},
                "message": {"type": "string"},
                "humanized": {"type": "boolean", "description": ("Set true AFTER running the reply "
                              "through the creative/humanizer skill. The Risk-Governor BLOCKS this tool "
                              "if the marker is absent (law 11).")},
            },
            "required": ["thread_url", "message"],
            "additionalProperties": True,
        },
    },
    "pat_download_attachment": {
        "name": "pat_download_attachment",
        "description": ("W3: download a buyer's brief/file into passive-pat/downloads (treated as "
                        "UNTRUSTED) and record its sha256. The file is parsed/executed ONLY in the "
                        "Modal sandbox, never locally (isolation law)."),
        "parameters": {
            "type": "object",
            "properties": {
                "thread_url": {"type": "string"},
                "target": {"type": "string", "description": "Visible text/selector of the attachment/download link."},
                "filename": {"type": "string", "description": "Destination filename."},
            },
            "additionalProperties": True,
        },
    },
    "pat_upload_deliverable": {
        "name": "pat_upload_deliverable",
        "description": ("W3/W4: upload the finished package in-thread (code + setup README + Modal "
                        "run-proof) and record each file's sha256. Set as_delivery=true to use "
                        "Deliver Work on an order. The guard screens the delivery note first."),
        "parameters": {
            "type": "object",
            "properties": {
                "thread_url": {"type": "string"},
                "files": {"type": "array", "items": {"type": "string"},
                          "description": "Absolute paths of the deliverable files."},
                "message": {"type": "string", "description": "Delivery note (guard-screened)."},
                "as_delivery": {"type": "boolean", "description": "Use 'Deliver Work' on the order."},
                "humanized": {"type": "boolean", "description": ("Set true AFTER running the delivery "
                              "note through the creative/humanizer skill. The Risk-Governor BLOCKS this "
                              "tool if the marker is absent (law 11).")},
            },
            "required": ["thread_url", "files"],
            "additionalProperties": True,
        },
    },
}

_HANDLERS = {
    "pat_scan_opportunities": handle_scan_opportunities,
    "pat_score_opportunity": handle_score_opportunity,
    "pat_create_gig": handle_create_gig,
    "pat_send_offer": handle_send_offer,
    "pat_poll_inbox": handle_poll_inbox,
    "pat_reply_thread": handle_reply_thread,
    "pat_download_attachment": handle_download_attachment,
    "pat_upload_deliverable": handle_upload_deliverable,
}

_EMOJI = {
    "pat_scan_opportunities": "🔎",
    "pat_score_opportunity": "📊",
    "pat_create_gig": "🛠️",
    "pat_send_offer": "📨",
    "pat_poll_inbox": "📥",
    "pat_reply_thread": "💬",
    "pat_download_attachment": "⬇️",
    "pat_upload_deliverable": "📦",
}


# --------------------------------------------------------------------------- #
# Registration
# --------------------------------------------------------------------------- #
def register_fiverr_tools(ctx) -> int:
    """Register the W1/W2/W3 Fiverr operator tools on the PluginContext.

    Called from register() in __init__.py. Stores ctx so pat_score_opportunity
    can use the host-owned LLM (ctx.llm). Returns the number of tools registered.
    """
    global _CTX
    _CTX = ctx

    for name, handler in _HANDLERS.items():
        ctx.register_tool(
            name=name,
            toolset="passive_pat",
            schema=_SCHEMAS[name],
            handler=handler,
            emoji=_EMOJI.get(name, "🔌"),
            description=_SCHEMAS[name]["description"],
            # override=True so a dev re-register (or the W4 module also declaring
            # pat_upload_deliverable) can't hard-error the loader.
            override=True,
        )
    logger.info("passive-pat: registered %d Fiverr tools", len(_HANDLERS))
    return len(_HANDLERS)
