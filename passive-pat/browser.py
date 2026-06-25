"""Thin CDP browser helpers for passive-pat.

Shells out to the bundled ``agent-browser`` CLI (a self-contained Rust binary
delivered via npm) to drive the human's already-logged-in, PerimeterX-cleared
Chrome over CDP. This is the LOCKED + PROVEN anti-ban path: a fresh/automated
browser gets blocked, so Pat attaches to the cleared human session instead.

    node "<...>/agent-browser/bin/agent-browser.js" <cmd> [args] [--json]

CRITICAL LESSON (plan §9, proven 2026-06-25): element refs (@e1, @e2) go STALE
across re-renders — a stale ref mis-selected a Fiverr subcategory. So:

  * RE-SNAPSHOT immediately before every action, and
  * prefer stable text/role lookups (`find ...`) over numeric refs.

``snapshot_then_act`` bakes this discipline in: it snapshots, resolves the
target by text/role at that instant, then acts.

NOTE: this module never auto-logs-in and never solves captchas. The human owns
the Chrome on the CDP port; Pat only attaches.

Public API (what the fiverr/fulfil tool modules call):
  agent_browser_js()                         -> str    path to the CLI entry
  run(cmd_args, *, timeout=, session=, expect_json=)  -> dict  raw CLI result
  connect(port=9222, session=None)           -> dict
  snapshot(interactive=True, urls=True, compact=True, session=None) -> dict
        # -> {"ok", "elements":[{ref,role,name,...}], "raw", ...}
  find_ref(target, *, role=None, prefer="text", session=None) -> str | None
  open_url(url, session=None)                -> dict
  fill(target, text, *, by="auto", session=None)            -> dict
  type_text(target, text, *, by="auto", session=None)       -> dict
  click(target, *, by="auto", session=None)                 -> dict
  press(key, session=None)                   -> dict
  select(target, *values, by="auto", session=None)          -> dict
  upload(target, files, *, by="auto", session=None)         -> dict
  download(target, dest_path, *, by="auto", session=None)   -> dict
  screenshot(path=None, session=None)        -> dict
  get_url(session=None) / get_text(target=None, session=None) -> dict
  snapshot_then_act(action, target, *args, by="auto", role=None,
                    session=None, **kw)      -> dict   # re-snapshot then act

`target` accepts: an explicit "@e7" ref, a CSS selector, or human text/role
(resolved live via `find`). `by` ∈ {"auto","ref","selector","text","role"}.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

# Default bundled location (verified on the build machine).
_DEFAULT_AGENT_BROWSER_JS = (
    Path.home()
    / ".hermes"
    / "hermes-agent"
    / "node_modules"
    / "agent-browser"
    / "bin"
    / "agent-browser.js"
)

DEFAULT_TIMEOUT = 60  # seconds per CLI call


def agent_browser_js() -> str:
    """Resolve the agent-browser CLI entry point. Honours AGENT_BROWSER_JS."""
    env = os.environ.get("AGENT_BROWSER_JS")
    if env and Path(env).exists():
        return env
    return str(_DEFAULT_AGENT_BROWSER_JS)


def _node_bin() -> str:
    return os.environ.get("NODE_BIN") or shutil.which("node") or "node"


# --------------------------------------------------------------------------- #
# Low-level CLI runner
# --------------------------------------------------------------------------- #
def run(
    cmd_args: Sequence[str],
    *,
    timeout: int = DEFAULT_TIMEOUT,
    session: Optional[str] = None,
    expect_json: bool = False,
) -> Dict[str, Any]:
    """Invoke the agent-browser CLI. Returns a structured result dict:
        {"ok": bool, "cmd": [...], "returncode": int, "stdout": str,
         "stderr": str, "json": <parsed|None>, "error": <str|None>}
    Never raises for CLI/exit errors — surfaces them in the dict so callers (and
    the guard's needs-state surfacing) can react."""
    js = agent_browser_js()
    argv: List[str] = [_node_bin(), js, *[str(a) for a in cmd_args]]
    if session:
        argv += ["--session", str(session)]
    if expect_json and "--json" not in argv:
        argv.append("--json")

    result: Dict[str, Any] = {
        "ok": False,
        "cmd": argv,
        "returncode": None,
        "stdout": "",
        "stderr": "",
        "json": None,
        "error": None,
    }

    if not Path(js).exists():
        result["error"] = f"agent-browser CLI not found at {js}"
        return result

    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        result["error"] = f"node not found: {exc}"
        return result
    except subprocess.TimeoutExpired as exc:
        result["error"] = f"agent-browser timed out after {timeout}s"
        result["stdout"] = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        result["stderr"] = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
        return result

    result["returncode"] = proc.returncode
    result["stdout"] = proc.stdout or ""
    result["stderr"] = proc.stderr or ""
    result["ok"] = proc.returncode == 0
    if expect_json and result["stdout"].strip():
        try:
            result["json"] = json.loads(result["stdout"])
        except json.JSONDecodeError:
            # CLI sometimes prints a banner before JSON; try the last JSON-ish line.
            for line in reversed(result["stdout"].splitlines()):
                line = line.strip()
                if line.startswith("{") or line.startswith("["):
                    try:
                        result["json"] = json.loads(line)
                        break
                    except json.JSONDecodeError:
                        continue
    if not result["ok"] and not result["error"]:
        result["error"] = (result["stderr"] or result["stdout"]).strip()[:500] or "non-zero exit"
    return result


# --------------------------------------------------------------------------- #
# Connection + snapshot
# --------------------------------------------------------------------------- #
def connect(port: int = 9222, session: Optional[str] = None) -> Dict[str, Any]:
    """Attach to the human's logged-in Chrome over CDP. `port` may be a port
    number or a full CDP url."""
    return run(["connect", str(port)], session=session)


# The VERIFIED stable text-snapshot line shape (agent-browser, confirmed
# 2026-06-25 against a throwaway page — QA P1-4):
#     - link "A gig link" [ref=e2, url=https://www.fiverr.com/gigs/abc]
#     - button "Save & Continue" [ref=e3]
#     - textbox "Search tags" [ref=e4]
# i.e.  - <role> "<name>"? [<attrs incl ref=eN, url=...>]?
# Refs are emitted as ``ref=eN`` and addressed as ``@eN`` for actions; URLs ONLY
# appear in this text form (the --json shape OMITS them), so the text parser is
# primary and JSON is the fallback.
_SNAP_LINE_RE = re.compile(
    r'^\s*-?\s*(?P<role>[A-Za-z][\w-]*)'           # role token
    r'(?:\s+"(?P<name>(?:[^"\\]|\\.)*)")?'         # optional "name"
    r'(?:\s+\[(?P<attrs>[^\]]*)\])?\s*$'           # optional [attrs]
)


def _parse_attrs(attrs: str) -> Dict[str, Any]:
    """Parse a snapshot ``[...]`` attribute blob (``key=value`` items, comma+
    space separated; bare flags become True)."""
    out: Dict[str, Any] = {}
    for part in (attrs or "").split(", "):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
        else:
            out[part] = True
    return out


def _parse_snapshot_text(text: str) -> List[Dict[str, Any]]:
    """Parse the STABLE text snapshot into [{ref, role, name, url}] (QA P1-4).
    This is the PRIMARY parser: it is the only form that carries link urls."""
    out: List[Dict[str, Any]] = []
    for line in (text or "").splitlines():
        m = _SNAP_LINE_RE.match(line)
        if not m:
            continue
        attrs = _parse_attrs(m.group("attrs") or "")
        ref = attrs.get("ref")
        out.append({
            "ref": ("@" + str(ref)) if ref else None,
            "role": m.group("role"),
            "name": m.group("name") or "",
            "url": attrs.get("url") if isinstance(attrs.get("url"), str) else None,
        })
    return out


def _parse_snapshot_json(data: Any) -> List[Dict[str, Any]]:
    """Fallback parser for the ``--json`` shape, VERIFIED as:
        {"data": {"refs": {"e1": {"name","role"}, ...}, "snapshot": "<text>"}}.
    Prefer the embedded text snapshot (it has urls); else use the refs map."""
    out: List[Dict[str, Any]] = []
    if not isinstance(data, dict):
        return out
    inner = data.get("data") if isinstance(data.get("data"), dict) else data
    if isinstance(inner, dict):
        snap_text = inner.get("snapshot")
        if isinstance(snap_text, str) and snap_text.strip():
            text_elems = _parse_snapshot_text(snap_text)
            if text_elems:
                return text_elems
        refs = inner.get("refs")
        if isinstance(refs, dict):
            for rid, meta in refs.items():
                if not isinstance(meta, dict):
                    continue
                out.append({
                    "ref": "@" + str(rid),
                    "role": meta.get("role") or meta.get("type"),
                    "name": str(meta.get("name") or ""),
                    "url": meta.get("url") or meta.get("href"),
                })
    return out


def snapshot(
    interactive: bool = True,
    urls: bool = True,
    compact: bool = True,
    session: Optional[str] = None,
) -> Dict[str, Any]:
    """Take an accessibility-tree snapshot and parse it into elements/refs.
    Returns {"ok", "elements":[...], "raw": <stdout>, ...}.

    Uses the text form (the stable, url-bearing format) as the primary parse and
    falls back to JSON if the output is a JSON blob (QA P1-4)."""
    args: List[str] = ["snapshot"]
    if interactive:
        args.append("-i")
    if urls:
        args.append("-u")
    if compact:
        args.append("-c")
    res = run(args, session=session)
    text = res.get("stdout", "") or ""
    elements = _parse_snapshot_text(text)
    if not elements and text.strip().startswith("{"):
        try:
            elements = _parse_snapshot_json(json.loads(text))
        except json.JSONDecodeError:
            elements = []
    res["elements"] = elements
    res["raw"] = text
    return res


def find_ref(
    target: str,
    *,
    role: Optional[str] = None,
    prefer: str = "text",
    session: Optional[str] = None,
) -> Optional[str]:
    """Resolve a human text/role to a fresh element ref using a LIVE snapshot.
    Prefers an exact, then case-insensitive substring, name match (optionally
    constrained by role). Returns the @ref string or None."""
    snap = snapshot(session=session)
    elements = snap.get("elements") or []
    t = (target or "").strip().lower()

    def _match(el: Dict[str, Any], exact: bool) -> bool:
        if role and (el.get("role") or "").lower() != role.lower():
            return False
        name = (el.get("name") or "").strip().lower()
        if not name:
            return False
        return name == t if exact else t in name

    for exact in (True, False):
        for el in elements:
            if _match(el, exact) and el.get("ref"):
                return str(el["ref"])
    return None


# --------------------------------------------------------------------------- #
# Target resolution helper
# --------------------------------------------------------------------------- #
def _is_ref(target: str) -> bool:
    return isinstance(target, str) and target.startswith("@")


def _resolve_selector(
    target: str,
    *,
    by: str,
    role: Optional[str],
    session: Optional[str],
) -> str:
    """Turn a `target` + `by` strategy into the literal selector token the CLI
    accepts. For "text"/"role"/"auto" (non-ref, non-CSS) we re-snapshot and look
    up a FRESH ref so we never act on a stale one."""
    if by == "ref" or (by == "auto" and _is_ref(target)):
        return target
    if by == "selector":
        return target
    # text / role / auto-on-human-text: resolve to a live ref.
    ref = find_ref(target, role=role, session=session)
    if ref:
        return ref
    # Fall back to passing the raw target; agent-browser also accepts text/CSS.
    return target


# --------------------------------------------------------------------------- #
# Actions (each re-resolves its target against a fresh snapshot)
# --------------------------------------------------------------------------- #
def open_url(url: str, session: Optional[str] = None) -> Dict[str, Any]:
    return run(["open", url], session=session)


def fill(target: str, text: str, *, by: str = "auto",
         role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    sel = _resolve_selector(target, by=by, role=role, session=session)
    return run(["fill", sel, text], session=session)


def type_text(target: str, text: str, *, by: str = "auto",
              role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    sel = _resolve_selector(target, by=by, role=role, session=session)
    return run(["type", sel, text], session=session)


def click(target: str, *, by: str = "auto",
          role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    sel = _resolve_selector(target, by=by, role=role, session=session)
    return run(["click", sel], session=session)


def press(key: str, session: Optional[str] = None) -> Dict[str, Any]:
    return run(["press", key], session=session)


def select(target: str, *values: str, by: str = "auto",
           role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    sel = _resolve_selector(target, by=by, role=role, session=session)
    return run(["select", sel, *values], session=session)


def upload(target: str, files, *, by: str = "auto",
           role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    if isinstance(files, (str, Path)):
        files = [files]
    sel = _resolve_selector(target, by=by, role=role, session=session)
    return run(["upload", sel, *[str(f) for f in files]], session=session)


def _newest_file(directory: Path, *, exclude: Optional[Path] = None) -> Optional[Path]:
    try:
        files = [p for p in directory.iterdir() if p.is_file() and p != exclude]
    except OSError:
        return None
    if not files:
        return None
    return max(files, key=lambda p: p.stat().st_mtime)


def download(target: str, dest_path: str, *, by: str = "auto",
             role: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    """QA P0-3: download into an EXPLICIT dest path (the isolation dir), NOT the
    human's Downloads. We set --download-path to the dest dir so a click-triggered
    download also lands there, then VERIFY the file materialised (the CLI can
    report ok on a resolved click even if no download fired). If a file landed in
    the dir under a different name, rescue the newest one into dest."""
    dest = Path(dest_path)
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    sel = _resolve_selector(target, by=by, role=role, session=session)
    res = run(["download", sel, str(dest_path), "--download-path", str(dest.parent)],
              session=session)
    res["dest"] = str(dest)
    try:
        if not dest.exists() or dest.stat().st_size == 0:
            newest = _newest_file(dest.parent, exclude=dest)
            if newest is not None:
                try:
                    newest.replace(dest)
                except OSError:
                    pass
        res["downloaded"] = dest.exists() and dest.stat().st_size > 0
    except OSError:
        res["downloaded"] = False
    if not res.get("downloaded"):
        res["ok"] = False
        if not res.get("error"):
            res["error"] = "download did not produce a file at the destination"
    return res


def wait(*, selector: Optional[str] = None, ms: Optional[int] = None,
         load: Optional[str] = None, text: Optional[str] = None,
         url: Optional[str] = None, fn: Optional[str] = None,
         session: Optional[str] = None) -> Dict[str, Any]:
    """QA P1-2: settle the page before snapshotting (SPA / navigation races).
    Mirrors agent-browser `wait <sel|ms>` + --load/--text/--url/--fn. Best-effort:
    callers ignore failures (a missing wait target is not fatal to the flow)."""
    args: List[str] = ["wait"]
    if selector:
        args.append(str(selector))
    elif ms is not None:
        args.append(str(int(ms)))
    if load:
        args += ["--load", str(load)]
    if text:
        args += ["--text", str(text)]
    if url:
        args += ["--url", str(url)]
    if fn:
        args += ["--fn", str(fn)]
    return run(args, session=session)


def get_title(session: Optional[str] = None) -> Dict[str, Any]:
    """Page <title> — a reliable PerimeterX signal when the challenge widget is a
    cross-origin iframe and the a11y snapshot is near-empty (QA P0-2)."""
    return run(["get", "title"], session=session)


def find_and_act(action: str, target: str, *payload: Any,
                 role: Optional[str] = None, exact: bool = False,
                 session: Optional[str] = None) -> Dict[str, Any]:
    """QA P1-3: native semantic-locator fallback. When a fresh @ref can't be
    resolved, act via agent-browser's `find <locator> <value> <action>` instead
    of passing raw human text as a (broken) CSS selector. Prefers a
    role-constrained find, then text, then label/placeholder for inputs."""
    target = str(target)
    pay = [str(p) for p in payload]
    attempts: List[List[str]] = []
    if role:
        a = ["find", "role", str(role), action, "--name", target]
        if exact:
            a.append("--exact")
        attempts.append(a + pay)
    a = ["find", "text", target, action]
    if exact:
        a.append("--exact")
    attempts.append(a + pay)
    if action in ("fill", "type"):
        attempts.append(["find", "label", target, action] + pay)
        attempts.append(["find", "placeholder", target, action] + pay)
    last: Dict[str, Any] = {"ok": False, "error": "native find matched nothing",
                            "tried": attempts}
    for argv in attempts:
        res = run(argv, session=session)
        if res.get("ok"):
            res["resolved"] = "find:" + target
            return res
        last = res
    last["resolved"] = "find:" + target
    return last


def screenshot(path: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    args = ["screenshot"]
    if path:
        args.append(str(path))
    res = run(args, session=session)
    res["path"] = str(path) if path else None
    return res


def get_url(session: Optional[str] = None) -> Dict[str, Any]:
    return run(["get", "url"], session=session, expect_json=False)


def get_text(target: Optional[str] = None, session: Optional[str] = None) -> Dict[str, Any]:
    args = ["get", "text"]
    if target:
        args.append(target)
    return run(args, session=session)


# --------------------------------------------------------------------------- #
# The discipline helper: re-snapshot, then act on a fresh ref.
# --------------------------------------------------------------------------- #
_ACTIONS = {
    "click": click,
    "fill": fill,
    "type": type_text,
    "select": select,
    "upload": upload,
    "download": download,
}


def snapshot_then_act(
    action: str,
    target: str,
    *args: Any,
    by: str = "auto",
    role: Optional[str] = None,
    session: Optional[str] = None,
) -> Dict[str, Any]:
    """Re-snapshot immediately, resolve `target` to a FRESH ref (text/role
    preferred over stale numeric refs), then perform `action`.

    action ∈ {click, fill, type, select, upload, download}. Extra positional
    args are the action payload (e.g. the text for fill/type, the dest for
    download, file list for upload).

    Returns {"ok", "action", "target", "resolved", "snapshot_ok", "result":{...}}.
    """
    fn = _ACTIONS.get(action)
    if fn is None:
        return {"ok": False, "error": f"unknown action {action!r}",
                "action": action, "target": target}

    snap = snapshot(session=session)
    # Resolve a fresh ref now (unless an explicit ref/selector was forced).
    resolved = target
    native = False
    if by in ("auto", "text", "role") and not _is_ref(target):
        ref = find_ref(target, role=role, session=session)
        if ref:
            resolved = ref
            result = fn(ref, *args, by="ref", role=role, session=session)
        else:
            # QA P1-3: native semantic-locator fallback (never a raw-text CSS).
            result = find_and_act(action, target, *args, role=role, session=session)
            native = True
            resolved = result.get("resolved", "find:" + str(target))
    else:
        result = fn(resolved, *args, by=by, role=role, session=session)

    return {
        "ok": bool(result.get("ok")),
        "action": action,
        "target": target,
        "resolved": resolved,
        "native_find": native,
        "snapshot_ok": bool(snap.get("ok")),
        # QA P0-1: surface the snapshot so callers can wall-check after acting.
        "raw": snap.get("raw", ""),
        "elements": snap.get("elements") or [],
        "result": result,
    }
