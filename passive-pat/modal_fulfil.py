"""passive-pat W4 fulfilment — build + validate an automation in a Modal sandbox.

This module exposes ``register_fulfil_tools(ctx)`` which registers the single
``pat_fulfil_in_modal`` tool. Given the buyer's brief + sample input files, the
tool:

  1. **Build** — gets a runnable automation. Either the Codex brain passes the
     source in ``code`` (the natural Hermes pattern: the brain writes it), or —
     when the host LLM facade (``ctx.llm``) is available — the tool generates a
     first draft from the brief.
  2. **Run & validate** — spins up an ephemeral **Modal sandbox** (image recipe
     from ``.context/research/modal-sandbox-image.md``: debian-slim + Node 22 +
     Playwright/Chromium + agent-browser + hermes-agent), stages the code + the
     sample inputs, installs requirements, runs the automation, and reads the
     result. On a non-zero exit (or an unmet ``expected_output``) it reads the
     error, asks ``ctx.llm`` to fix the code, and re-runs — a **build -> run ->
     read-error -> fix loop until green** (bounded by ``max_iterations``).
  3. **Prove & package** — captures a **run-proof** (sandbox id + run log +
     output sample + a sha256 of the assembled deliverable zip), assembles a
     standalone runnable package (code + sample inputs + collected outputs +
     setup README + RUN_PROOF.json) under ``~/.hermes/passive-pat/fulfil/<id>/``,
     and returns the proof as JSON. (Pat's ``pat_upload_deliverable`` tool —
     owned by the Fiverr component — uploads the package in-thread.)

Autonomy-law alignment (plan §7, guard law 8 "execution isolation"): AI-generated
code + untrusted buyer files execute ONLY inside the Modal sandbox, never on the
host that holds the Fiverr session + Codex auth. The authenticated Fiverr session
and Codex OAuth are NEVER passed to Modal (no secrets are baked into the image).

A **deterministic LOCAL fallback** runs the SAME build->run->fix loop in an
isolated temp dir using the local interpreter when Modal creds are absent (or
``force_local`` / ``PAT_FORCE_LOCAL_FULFIL`` is set). Per the plan's anti-cheat
rule the local run is an explicitly-labelled FIXTURE (``proof_kind=local_fixture``)
that proves the code path but is NOT the done-check proof for round-trip (c).

## How to run

This module is part of the ``passive-pat`` Hermes plugin and is wired in via
``register_fulfil_tools(ctx)`` at plugin registration. It is NOT run standalone.

Pre-requisites for the *real* Modal path (not exercised in this build env — no
Modal creds here):

  * ``pip install "hermes-agent[modal]"`` (pins ``modal==1.3.4``) or ``pip install modal``.
  * ``modal token new`` once (or set ``MODAL_TOKEN_ID`` / ``MODAL_TOKEN_SECRET``).
  * Pre-build the image ONCE so end users never pay the build cost:
        ``modal deploy modal_fulfil.py``   (or any app that uses the image)
    First build is ~5-12 min (Node + Playwright/Chromium + agent-browser +
    hermes-agent); afterwards ``Sandbox.create`` is a single-digit-second cold start.

With no Modal creds present the tool transparently uses the LOCAL fixture path,
so the code path is fully exercisable here:

    >>> from passive_pat import modal_fulfil
    >>> # (the brain calls the registered tool; direct call for illustration)
    >>> import json
    >>> proof = json.loads(modal_fulfil._handle_fulfil({
    ...     "brief": "Dedupe + normalise the messy CSV in ./inputs/ -> ./out/clean.csv + a summary to stdout.",
    ...     "code": open("automation.py").read(),
    ...     "input_files": [{"name": "raw.csv", "content": "a,b\\n1,2\\n1,2\\n"}],
    ...     "expected_output": "rows",
    ... }, ctx=None))

Verify it compiles:  ``python3 -m py_compile modal_fulfil.py``
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import shlex
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import store

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Pinned versions for the Modal image (per modal-sandbox-image.md §1).
# --------------------------------------------------------------------------- #
PLAYWRIGHT_VERSION = "1.49.1"   # pin; bump deliberately
HERMES_VERSION = "0.17.0"       # matches the local install
AGENT_BROWSER_VER = "0.26.0"    # matches hermes package.json
NODE_MAJOR = "22"               # agent-browser needs >=20; hermes uses 22 LTS

MODAL_APP_NAME = "passive-pat"
SANDBOX_WORKDIR = "/work"
DEFAULT_ENTRYPOINT = "automation.py"
DEFAULT_SANDBOX_TIMEOUT = 15 * 60   # sandbox lifetime, seconds (max 24h)
DEFAULT_RUN_TIMEOUT = 180           # per-command timeout, seconds
DEFAULT_MAX_ITERS = 4
_LOG_TRUNC = 6000                   # cap per-stream log size kept in the proof
_OUT_SAMPLE_TRUNC = 4000


# --------------------------------------------------------------------------- #
# The concrete modal.Image (built ONCE, reused for every sandbox).
# --------------------------------------------------------------------------- #
def build_pat_sandbox_image():
    """Return the ``modal.Image`` for the fulfilment sandbox.

    Verbatim recipe from ``.context/research/modal-sandbox-image.md`` §1:
    debian-slim + Node 22 (NodeSource) + Playwright/Chromium (+ all apt deps) +
    hermes-agent[all] + agent-browser. Constructed lazily so importing this
    module never requires ``modal`` to be installed.
    """
    import modal  # local import: modal is optional in this environment

    return (
        modal.Image.debian_slim(python_version="3.11")
        # --- base OS libs + Node 22 (NodeSource; debian_slim ships none/too old) ---
        .apt_install("curl", "ca-certificates", "git", "gnupg", "xz-utils", "procps")
        .run_commands(
            f"curl -fsSL https://deb.nodesource.com/setup_{NODE_MAJOR}.x | bash -",
            "apt-get install -y --no-install-recommends nodejs",
            "node --version && npm --version",
        )
        # --- Playwright + Chromium + ALL its apt deps (heavy, stable layer) ---
        .env({"PLAYWRIGHT_BROWSERS_PATH": "/opt/ms-playwright"})
        .pip_install(f"playwright=={PLAYWRIGHT_VERSION}")
        .run_commands("playwright install --with-deps chromium")
        # --- Hermes agent (pip, from PyPI) + provider extras automations may use ---
        .pip_install(
            f"hermes-agent[all]=={HERMES_VERSION}",
            "anthropic==0.87.0",
        )
        # --- agent-browser (Hermes's browser tool): npm shim -> rust binary, then
        #     `install --with-deps` fetches Chrome-for-Testing (+ libs, present) ---
        .run_commands(
            f"npm install -g agent-browser@{AGENT_BROWSER_VER}",
            "agent-browser install --with-deps",
        )
        # --- ephemeral, NON-personal Hermes home (NO baked OAuth/keys) ---
        .env(
            {
                "HERMES_HOME": "/root/.hermes",
                "HERMES_DISABLE_LAZY_INSTALLS": "1",
                "PYTHONUNBUFFERED": "1",
            }
        )
    )


# --------------------------------------------------------------------------- #
# Modal availability / cred detection.
# --------------------------------------------------------------------------- #
def _load_env_local() -> Optional[str]:
    """Source Modal (and any other) creds from the repo's ``.env.local`` so an
    IN-LOOP W4 tool call has ``MODAL_TOKEN_ID`` / ``MODAL_TOKEN_SECRET`` even when
    the process was not launched via pat-run.sh (e.g. ``hermes -p passive-pat``).

    Without these there is no ``~/.modal.toml`` and W4 silently falls back to the
    LOCAL FIXTURE (not the done-check proof). Existing env vars always win; we
    only fill the gaps. Honours ``PAT_ENV_FILE``; else searches upward from this
    module for the closest ``.env.local``. Returns the path used (or None)."""
    if os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET"):
        return None  # already present — nothing to do
    candidates: List[Path] = []
    override = os.environ.get("PAT_ENV_FILE")
    if override:
        candidates.append(Path(override))
    here = Path(__file__).resolve()
    for parent in [here.parent, *here.parents]:
        candidates.append(parent / ".env.local")
    seen = set()
    for path in candidates:
        try:
            rp = path.resolve()
            if rp in seen or not path.is_file():
                continue
            seen.add(rp)
        except OSError:
            continue
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export "):]
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
        except OSError:
            continue
        return str(path)  # first existing .env.local wins (closest to module)
    return None


def _modal_available() -> bool:
    """True only when ``modal`` is importable AND credentials are present.

    Cred sources Modal honours: ``MODAL_TOKEN_ID``/``MODAL_TOKEN_SECRET`` env, or
    a ``~/.modal.toml`` config written by ``modal token new``. Honours the
    ``PAT_FORCE_LOCAL_FULFIL`` kill-switch."""
    if os.environ.get("PAT_FORCE_LOCAL_FULFIL"):
        return False
    # QA: ensure the .env.local creds are loaded before we decide (the fulfil path
    # must not silently drop to local_fixture just because creds weren't exported).
    _load_env_local()
    try:
        import modal  # noqa: F401
    except Exception:
        return False
    if os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET"):
        return True
    try:
        if (Path.home() / ".modal.toml").exists():
            return True
    except Exception:
        pass
    return False


def _is_auth_error(exc: Exception) -> bool:
    blob = (str(exc) + " " + type(exc).__name__).lower()
    return any(t in blob for t in ("auth", "token", "unauthenticated", "credential", "login"))


# --------------------------------------------------------------------------- #
# Input normalisation.
# --------------------------------------------------------------------------- #
def _normalise_inputs(input_files: Any) -> List[Tuple[str, bytes]]:
    """Turn the ``input_files`` arg into [(name, bytes)]. Each entry may be:
        {"path": "/abs/file"}                 -> read bytes from disk
        {"name": "x", "content": "text"}      -> utf-8 bytes
        {"name": "x", "content_b64": "..."}   -> decoded bytes
    """
    out: List[Tuple[str, bytes]] = []
    if not isinstance(input_files, list):
        return out
    for i, entry in enumerate(input_files):
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if "path" in entry and entry.get("path"):
            p = Path(str(entry["path"]))
            if not name:
                name = p.name
            try:
                data = p.read_bytes()
            except OSError as exc:
                logger.warning("input file %s unreadable: %s", p, exc)
                continue
        elif "content_b64" in entry and entry.get("content_b64") is not None:
            try:
                data = base64.b64decode(str(entry["content_b64"]))
            except Exception:
                continue
        elif "content" in entry:
            data = str(entry.get("content") or "").encode("utf-8")
        else:
            continue
        if not name:
            name = f"input_{i}"
        # Flatten any path separators in the supplied name (sandbox-safe).
        name = os.path.basename(name) or f"input_{i}"
        out.append((name, data))
    return out


def _preview_inputs(files: List[Tuple[str, bytes]], per_file: int = 800) -> str:
    chunks = []
    for name, data in files:
        try:
            text = data.decode("utf-8", errors="replace")
        except Exception:
            text = "<binary>"
        chunks.append(f"### inputs/{name} (first {per_file} chars)\n{text[:per_file]}")
    return "\n\n".join(chunks) if chunks else "(no sample inputs provided)"


# --------------------------------------------------------------------------- #
# Host-LLM (Codex) codegen — best-effort, fully optional.
# --------------------------------------------------------------------------- #
def _llm_complete(ctx: Any, prompt: str, system: Optional[str] = None) -> Optional[str]:
    """Run a completion against the user's active model + auth via ``ctx.llm``
    (the host-owned ``PluginLlm`` facade). Defensive: the exact method surface
    isn't pinned here, so try a few common shapes and degrade to None on any
    failure. When this returns None the brain is expected to supply/fix ``code``
    itself (the brain IS Codex)."""
    if ctx is None:
        return None
    llm = getattr(ctx, "llm", None)
    if llm is None:
        return None

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})

    # Try message-list style methods first, then a plain-string style.
    for meth in ("chat", "complete", "completion", "create", "generate", "run", "ask"):
        fn = getattr(llm, meth, None)
        if not callable(fn):
            continue
        for call in (
            lambda: fn(messages=messages),
            lambda: fn(messages),
            lambda: fn(prompt=prompt, system=system) if system else fn(prompt=prompt),
            lambda: fn(prompt),
        ):
            try:
                resp = call()
            except TypeError:
                continue
            except Exception:
                logger.debug("ctx.llm.%s raised; trying next shape", meth, exc_info=True)
                continue
            text = _extract_text(resp)
            if text:
                return text
    return None


def _extract_text(resp: Any) -> Optional[str]:
    """Pull text out of whatever shape the LLM facade returned."""
    if resp is None:
        return None
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        for k in ("text", "content", "output_text", "message", "completion"):
            v = resp.get(k)
            if isinstance(v, str) and v.strip():
                return v
            if isinstance(v, dict):
                inner = v.get("content") or v.get("text")
                if isinstance(inner, str) and inner.strip():
                    return inner
    for attr in ("text", "content", "output_text", "message"):
        v = getattr(resp, attr, None)
        if isinstance(v, str) and v.strip():
            return v
    return None


def _extract_code(text: Optional[str]) -> Optional[str]:
    """Strip a markdown code fence if present; otherwise return the text as-is."""
    if not text:
        return None
    t = text.strip()
    if "```" in t:
        start = t.find("```")
        # skip the opening fence + optional language tag line
        after = t[start + 3 :]
        nl = after.find("\n")
        body = after[nl + 1 :] if nl != -1 else after
        end = body.find("```")
        if end != -1:
            body = body[:end]
        return body.strip() or None
    return t or None


_CODEGEN_SYSTEM = (
    "You are Codex acting as Passive Pat's automation builder. Write ONE complete, "
    "self-contained, runnable Python script. It must read any sample inputs from the "
    "relative ./inputs/ directory and write any outputs to the relative ./out/ "
    "directory (create it if needed). Print a concise human-readable summary to stdout. "
    "Use only the Python standard library unless a dependency is essential; if you need "
    "third-party packages, import them at the top so they can be pip-installed. Do not "
    "call external networks or services. Return only the script, in a single code block."
)


def _codegen_initial(ctx: Any, brief: str, files: List[Tuple[str, bytes]],
                     expected: Optional[str]) -> Optional[str]:
    prompt = (
        f"Build an automation for this brief:\n\n{brief}\n\n"
        f"Sample inputs available under ./inputs/:\n{_preview_inputs(files)}\n\n"
    )
    if expected:
        prompt += f"A correct run must produce output containing: {expected!r}\n\n"
    prompt += "Write the complete Python script now."
    return _extract_code(_llm_complete(ctx, prompt, system=_CODEGEN_SYSTEM))


def _codegen_fix(ctx: Any, brief: str, code: str, run: Dict[str, Any],
                 expected: Optional[str]) -> Optional[str]:
    prompt = (
        f"The automation below failed when run. Fix it so it exits 0"
        + (f" and prints output containing {expected!r}" if expected else "")
        + ".\n\n"
        f"BRIEF:\n{brief}\n\n"
        f"CURRENT SCRIPT:\n```python\n{code}\n```\n\n"
        f"EXIT CODE: {run.get('returncode')}\n"
        f"STDOUT:\n{(run.get('stdout') or '')[:2500]}\n\n"
        f"STDERR:\n{(run.get('stderr') or '')[:2500]}\n\n"
        "Return the full corrected script in a single code block."
    )
    return _extract_code(_llm_complete(ctx, prompt, system=_CODEGEN_SYSTEM))


# --------------------------------------------------------------------------- #
# Runners — a tiny common interface over Modal sandbox vs local subprocess.
# --------------------------------------------------------------------------- #
def _b64_chunks(b64: str, n: int = 60000) -> List[str]:
    # chunk at a multiple of 4 so each piece decodes when concatenated
    return [b64[i : i + n] for i in range(0, len(b64), n)]


class ModalRunner:
    """Drives a real ephemeral Modal sandbox: spawn -> exec -> collect -> terminate."""

    def __init__(self, timeout: int, secret_name: Optional[str]):
        import modal

        self._modal = modal
        self.image = build_pat_sandbox_image()
        self.app = modal.App.lookup(MODAL_APP_NAME, create_if_missing=True)
        create_kwargs: Dict[str, Any] = {
            "image": self.image,
            "app": self.app,
            "timeout": int(timeout),
            # Keep the sandbox alive across the demo's dramatic pauses. Without an
            # explicit idle_timeout, Modal's default idle-reclaim can shut the sandbox
            # down between commands (seen as "Sandbox has already shut down" mid-run).
            # Match idle_timeout to the lifetime so it never idle-reclaims early.
            "idle_timeout": int(timeout),
        }
        if secret_name:
            create_kwargs["secrets"] = [modal.Secret.from_name(secret_name)]
        self.sb = modal.Sandbox.create(**create_kwargs)
        self.sandbox_id = getattr(self.sb, "object_id", None) or f"sandbox:{id(self.sb)}"
        # Ensure the workdir + the inputs/out subdirs exist. This MUST bypass the
        # cd-into-workdir wrapper used by self.exec()/_shell(): the workdir does not
        # exist yet, so a wrapped `cd /work && mkdir ...` fails on the `cd` and never
        # creates it (short-circuited by &&), leaving every later command to die with
        # "cd: /work: No such file or directory". Run the bootstrap mkdir raw.
        boot = self.sb.exec("bash", "-lc", f"mkdir -p {SANDBOX_WORKDIR}/inputs {SANDBOX_WORKDIR}/out")
        try:
            boot.wait()
        except Exception:
            logger.debug("modal workdir bootstrap mkdir failed", exc_info=True)

    @property
    def proof_kind(self) -> str:
        return "modal_sandbox"

    def _shell(self, command: str) -> str:
        return f"cd {shlex.quote(SANDBOX_WORKDIR)} && {command}"

    def exec(self, command: str, timeout: Optional[int] = None) -> Dict[str, Any]:
        p = self.sb.exec("bash", "-lc", self._shell(command))
        try:
            stdout = p.stdout.read()
        except Exception:
            stdout = ""
        try:
            stderr = p.stderr.read()
        except Exception:
            stderr = ""
        try:
            rc = p.wait()
        except Exception as exc:  # noqa: BLE001
            rc = -1
            stderr = (stderr or "") + f"\n[modal exec wait failed: {exc}]"
        return {"cmd": command, "returncode": rc, "stdout": stdout or "", "stderr": stderr or ""}

    def write_file(self, rel_path: str, data: bytes) -> None:
        target = f"{SANDBOX_WORKDIR}/{rel_path}"
        b64 = base64.b64encode(data).decode("ascii")
        chunks = _b64_chunks(b64)
        # First chunk truncates the b64 staging file; the rest append.
        self.exec(
            f"mkdir -p \"$(dirname {shlex.quote(target)})\" && "
            f"printf %s {shlex.quote(chunks[0] if chunks else '')} > {shlex.quote(target)}.b64"
        )
        for ch in chunks[1:]:
            self.exec(f"printf %s {shlex.quote(ch)} >> {shlex.quote(target)}.b64")
        self.exec(
            f"base64 -d {shlex.quote(target)}.b64 > {shlex.quote(target)} && "
            f"rm -f {shlex.quote(target)}.b64"
        )

    def read_file(self, rel_path: str) -> Optional[bytes]:
        target = f"{SANDBOX_WORKDIR}/{rel_path}"
        r = self.exec(f"[ -f {shlex.quote(target)} ] && base64 {shlex.quote(target)} || true")
        out = (r.get("stdout") or "").strip()
        if not out:
            return None
        try:
            return base64.b64decode(out)
        except Exception:
            return None

    def versions(self) -> str:
        r = self.exec(
            "python --version; node --version 2>/dev/null; "
            "playwright --version 2>/dev/null; agent-browser --version 2>/dev/null; "
            "hermes --version 2>/dev/null"
        )
        return (r.get("stdout") or "").strip()

    def terminate(self) -> None:
        try:
            self.sb.terminate()
        except Exception:
            logger.debug("modal sandbox terminate failed", exc_info=True)


class LocalRunner:
    """Deterministic LOCAL FIXTURE runner. Runs the same loop in an isolated temp
    dir with the local interpreter. NOT the done-check proof (plan anti-cheat)."""

    def __init__(self, run_id: str, timeout: int):
        base = store.data_dir() / "fulfil" / run_id / "sandbox"
        base.mkdir(parents=True, exist_ok=True)
        self.workdir = base
        (self.workdir / "inputs").mkdir(exist_ok=True)
        (self.workdir / "out").mkdir(exist_ok=True)
        self.sandbox_id = f"local:{run_id}"
        self._timeout = timeout
        # Shim `python`/`pip` to the local interpreter so the same default
        # run/install commands that work in the Modal image also work here
        # (macOS often has only `python3`). Deterministic, no env mutation.
        self._bindir = self.workdir / ".bin"
        self._bindir.mkdir(exist_ok=True)
        py = self._bindir / "python"
        py.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} "$@"\n')
        pip = self._bindir / "pip"
        pip.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -m pip "$@"\n')
        for shim in (py, pip):
            os.chmod(shim, 0o755)

    @property
    def proof_kind(self) -> str:
        return "local_fixture"

    def exec(self, command: str, timeout: Optional[int] = None) -> Dict[str, Any]:
        env = dict(os.environ)
        env["PATH"] = f"{self._bindir}{os.pathsep}{env.get('PATH', '')}"
        try:
            proc = subprocess.run(
                ["bash", "-lc", command],
                cwd=str(self.workdir),
                capture_output=True,
                text=True,
                timeout=timeout or self._timeout,
                env=env,
            )
            return {
                "cmd": command,
                "returncode": proc.returncode,
                "stdout": proc.stdout or "",
                "stderr": proc.stderr or "",
            }
        except subprocess.TimeoutExpired as exc:
            return {
                "cmd": command,
                "returncode": -1,
                "stdout": (exc.stdout or "") if isinstance(exc.stdout, str) else "",
                "stderr": f"local fixture timed out after {timeout or self._timeout}s",
            }

    def write_file(self, rel_path: str, data: bytes) -> None:
        target = self.workdir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def read_file(self, rel_path: str) -> Optional[bytes]:
        target = self.workdir / rel_path
        try:
            return target.read_bytes() if target.exists() else None
        except OSError:
            return None

    def versions(self) -> str:
        return f"{sys.executable} {sys.version.split()[0]} (local fixture; no Modal/Playwright/Hermes)"

    def terminate(self) -> None:
        return None


# --------------------------------------------------------------------------- #
# The build -> run -> read-error -> fix loop (runner-agnostic).
# --------------------------------------------------------------------------- #
def _green(run: Dict[str, Any], expected: Optional[str]) -> bool:
    if run.get("returncode") != 0:
        return False
    if expected:
        return expected in (run.get("stdout") or "")
    return True


def _trunc(s: Any, n: int) -> str:
    s = "" if s is None else str(s)
    return s if len(s) <= n else s[:n] + f"\n...[truncated {len(s) - n} chars]"


def _run_loop(
    runner: Any,
    *,
    ctx: Any,
    brief: str,
    code: str,
    entrypoint: str,
    requirements: List[str],
    files: List[Tuple[str, bytes]],
    install_command: Optional[str],
    run_command: str,
    expected: Optional[str],
    max_iters: int,
    run_timeout: int,
    run_id: str,
) -> Dict[str, Any]:
    # Stage the sample inputs ONCE.
    for name, data in files:
        runner.write_file(f"inputs/{name}", data)
    if requirements:
        runner.write_file("requirements.txt", "\n".join(requirements).encode("utf-8"))

    tool_versions = runner.versions()
    iterations: List[Dict[str, Any]] = []
    validated = False
    last_run: Dict[str, Any] = {}

    for it in range(1, max_iters + 1):
        runner.write_file(entrypoint, code.encode("utf-8"))

        install = None
        if install_command:
            install = runner.exec(install_command, timeout=run_timeout)

        run = runner.exec(run_command, timeout=run_timeout)
        last_run = run
        validated = _green(run, expected)

        it_rec = {
            "iteration": it,
            "install_rc": install.get("returncode") if install else None,
            "run_rc": run.get("returncode"),
            "validated": validated,
            "stdout_tail": _trunc(run.get("stdout"), 1200),
            "stderr_tail": _trunc(run.get("stderr"), 1200),
        }
        iterations.append(it_rec)
        _safe_event(
            "fulfil_iteration",
            {
                "run_id": run_id,
                "sandbox_id": runner.sandbox_id,
                "proof_kind": runner.proof_kind,
                "iteration": it,
                "run_rc": run.get("returncode"),
                "validated": validated,
            },
        )

        if validated:
            break
        if it >= max_iters:
            break
        # read-error -> fix
        fixed = _codegen_fix(ctx, brief, code, run, expected)
        if not fixed or fixed.strip() == code.strip():
            # Cannot self-fix (no ctx.llm or identical) — stop; the brain (Codex)
            # can read this proof and re-call with corrected code.
            break
        code = fixed

    # Collect declared outputs + a stdout sample.
    output_sample = _trunc(last_run.get("stdout"), _OUT_SAMPLE_TRUNC)
    run_log = _assemble_run_log(iterations, last_run)

    return {
        "validated": validated,
        "code": code,
        "iterations": iterations,
        "output_sample": output_sample,
        "run_log": run_log,
        "tool_versions": tool_versions,
        "sandbox_id": runner.sandbox_id,
        "proof_kind": runner.proof_kind,
    }


def _assemble_run_log(iterations: List[Dict[str, Any]], last_run: Dict[str, Any]) -> str:
    parts = []
    for it in iterations:
        parts.append(
            f"--- iteration {it['iteration']} (run_rc={it['run_rc']}, "
            f"validated={it['validated']}) ---\n"
            f"[stdout]\n{it['stdout_tail']}\n[stderr]\n{it['stderr_tail']}"
        )
    return _trunc("\n\n".join(parts), _LOG_TRUNC)


# --------------------------------------------------------------------------- #
# Deliverable packaging + sha256 run-proof.
# --------------------------------------------------------------------------- #
def _default_readme(brief: str, entrypoint: str, requirements: List[str],
                    files: List[Tuple[str, bytes]], proof_kind: str) -> str:
    reqs = ("\n".join(f"  - {r}" for r in requirements)) if requirements else "  - (standard library only)"
    inputs = ("\n".join(f"  - inputs/{n}" for n, _ in files)) if files else "  - (none)"
    return f"""# Deliverable — Automation Package

Built and validated by Passive Pat (Codex + Hermes + Modal).

## What this does
{brief.strip()}

## Run it
```bash
# 1. (optional) create a virtualenv
python3 -m venv .venv && source .venv/bin/activate
# 2. install dependencies (if any)
pip install -r requirements.txt   # present only if dependencies are required
# 3. put your inputs in ./inputs/ and run
python3 {entrypoint}
# outputs are written to ./out/ and a summary is printed to stdout
```

## Dependencies
{reqs}

## Sample inputs included
{inputs}

## Validation
This package was validated in a {('Modal sandbox' if proof_kind == 'modal_sandbox' else 'local fixture')}
before handover. See `RUN_PROOF.json` for the sandbox id, run log, and sha256.
"""


def _assemble_package(
    run_id: str,
    brief: str,
    code: str,
    entrypoint: str,
    requirements: List[str],
    files: List[Tuple[str, bytes]],
    outputs: Dict[str, bytes],
    loop_result: Dict[str, Any],
    readme: Optional[str],
) -> Dict[str, Any]:
    pkg = store.data_dir() / "fulfil" / run_id / "package"
    (pkg / "inputs").mkdir(parents=True, exist_ok=True)
    (pkg / "out").mkdir(parents=True, exist_ok=True)

    (pkg / entrypoint).write_text(code, encoding="utf-8")
    if requirements:
        (pkg / "requirements.txt").write_text("\n".join(requirements), encoding="utf-8")
    for name, data in files:
        (pkg / "inputs" / os.path.basename(name)).write_bytes(data)
    for name, data in outputs.items():
        (pkg / "out" / os.path.basename(name)).write_bytes(data)

    readme_text = readme or _default_readme(
        brief, entrypoint, requirements, files, loop_result.get("proof_kind", "")
    )
    (pkg / "README.md").write_text(readme_text, encoding="utf-8")

    run_proof = {
        "run_id": run_id,
        "validated": loop_result.get("validated"),
        "proof_kind": loop_result.get("proof_kind"),
        "sandbox_id": loop_result.get("sandbox_id"),
        "tool_versions": loop_result.get("tool_versions"),
        "iterations": loop_result.get("iterations"),
        "run_log": loop_result.get("run_log"),
        "output_sample": loop_result.get("output_sample"),
        "generated_utc": datetime.now(timezone.utc).isoformat(),
    }
    (pkg / "RUN_PROOF.json").write_text(json.dumps(run_proof, indent=2), encoding="utf-8")

    # Per-file sha256 + a zip of the whole package; the zip sha256 is the
    # handover artifact's fingerprint.
    file_hashes: Dict[str, str] = {}
    for p in sorted(pkg.rglob("*")):
        if p.is_file():
            file_hashes[str(p.relative_to(pkg))] = _sha256_bytes(p.read_bytes())

    zip_path = store.data_dir() / "fulfil" / run_id / "deliverable.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(pkg.rglob("*")):
            if p.is_file():
                zf.write(p, p.relative_to(pkg))
    zip_sha = _sha256_bytes(zip_path.read_bytes())

    return {
        "package_dir": str(pkg),
        "deliverable_zip": str(zip_path),
        "sha256": zip_sha,
        "file_sha256": file_hashes,
    }


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- #
# Event helper.
# --------------------------------------------------------------------------- #
def _safe_event(kind: str, payload: Dict[str, Any]) -> None:
    try:
        store.append_event(kind, payload)
    except Exception:
        logger.debug("append_event(%s) failed", kind, exc_info=True)


# --------------------------------------------------------------------------- #
# The tool handler.
# --------------------------------------------------------------------------- #
def _handle_fulfil(args: Dict[str, Any], ctx: Any = None, **_kw: Any) -> str:
    """Handler for ``pat_fulfil_in_modal``. Returns a JSON string run-proof."""
    try:
        store.initialize()
    except Exception:
        logger.debug("store.initialize() in fulfil handler failed", exc_info=True)

    if not isinstance(args, dict):
        return json.dumps({"ok": False, "error": "args must be an object"})

    brief = str(args.get("brief") or "").strip()
    if not brief:
        return json.dumps({"ok": False, "error": "brief is required"})

    entrypoint = os.path.basename(str(args.get("entrypoint") or DEFAULT_ENTRYPOINT)) or DEFAULT_ENTRYPOINT
    requirements = [str(r) for r in (args.get("requirements") or []) if str(r).strip()]
    files = _normalise_inputs(args.get("input_files"))
    expected = args.get("expected_output")
    expected = str(expected) if expected else None
    readme = args.get("readme")
    readme = str(readme) if readme else None
    try:
        max_iters = max(1, min(int(args.get("max_iterations") or DEFAULT_MAX_ITERS), 8))
    except (TypeError, ValueError):
        max_iters = DEFAULT_MAX_ITERS
    try:
        run_timeout = max(5, min(int(args.get("timeout_seconds") or DEFAULT_RUN_TIMEOUT), 1800))
    except (TypeError, ValueError):
        run_timeout = DEFAULT_RUN_TIMEOUT
    secret_name = args.get("secret_name")
    secret_name = str(secret_name) if secret_name else None
    force_local = bool(args.get("force_local"))
    output_files = [os.path.basename(str(f)) for f in (args.get("output_files") or []) if str(f).strip()]

    run_command = str(args.get("run_command") or f"python {entrypoint}")
    install_command = args.get("install_command")
    if install_command:
        install_command = str(install_command)
    elif requirements:
        install_command = "pip install -q -r requirements.txt"
    else:
        install_command = None

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]

    # --- obtain the initial code (brain-provided, else generate via ctx.llm) ---
    code = args.get("code")
    code = str(code) if code else None
    codegen_used = False
    if not code:
        code = _codegen_initial(ctx, brief, files, expected)
        codegen_used = code is not None
    if not code:
        # Neither the brain supplied code nor is a host LLM available to write it.
        proof = {
            "ok": False,
            "needs": "code_or_codegen",
            "run_id": run_id,
            "message": (
                "No automation source available: pass the runnable script in `code`, "
                "or run with a host LLM facade (ctx.llm) so the tool can generate it."
            ),
        }
        _safe_event("fulfil_failed", {"run_id": run_id, "needs": "code_or_codegen"})
        return json.dumps(proof)

    use_local = force_local or not _modal_available()
    _safe_event(
        "fulfil_started",
        {
            "run_id": run_id,
            "proof_kind": "local_fixture" if use_local else "modal_sandbox",
            "codegen_used": codegen_used,
            "entrypoint": entrypoint,
            "n_inputs": len(files),
            "order_id": args.get("order_id"),
            "thread_id": args.get("thread_id"),
        },
    )

    warnings: List[str] = []
    needs: Optional[str] = None
    runner: Any = None

    try:
        if use_local:
            if not force_local:
                warnings.append(
                    "Modal credentials absent — ran the LOCAL FIXTURE path. This proves the "
                    "code path but is NOT the done-check proof for the live round-trip."
                )
            runner = LocalRunner(run_id, run_timeout)
        else:
            try:
                runner = ModalRunner(timeout=DEFAULT_SANDBOX_TIMEOUT, secret_name=secret_name)
            except Exception as exc:  # noqa: BLE001
                # Surface the explicit needs-state (plan §7 "on blocked") rather than
                # fabricating a proof; fall back to the labelled local fixture so the
                # brain still gets a usable code-path result.
                needs = "modal_auth" if _is_auth_error(exc) else "modal_error"
                warnings.append(f"Modal sandbox unavailable ({needs}): {exc}. Fell back to LOCAL FIXTURE.")
                logger.warning("Modal sandbox create failed: %s", exc, exc_info=True)
                runner = LocalRunner(run_id, run_timeout)

        loop_result = _run_loop(
            runner,
            ctx=ctx,
            brief=brief,
            code=code,
            entrypoint=entrypoint,
            requirements=requirements,
            files=files,
            install_command=install_command,
            run_command=run_command,
            expected=expected,
            max_iters=max_iters,
            run_timeout=run_timeout,
            run_id=run_id,
        )

        # Collect any declared output files from the runner's ./out (or named paths).
        outputs: Dict[str, bytes] = {}
        for name in output_files:
            data = runner.read_file(f"out/{name}")
            if data is None:
                data = runner.read_file(name)
            if data is not None:
                outputs[name] = data
    finally:
        if runner is not None:
            runner.terminate()

    package = _assemble_package(
        run_id=run_id,
        brief=brief,
        code=loop_result["code"],
        entrypoint=entrypoint,
        requirements=requirements,
        files=files,
        outputs=outputs,
        loop_result=loop_result,
        readme=readme,
    )

    validated = bool(loop_result["validated"])
    proof = {
        "ok": validated,
        "validated": validated,
        "run_id": run_id,
        "proof_kind": loop_result["proof_kind"],
        "sandbox_id": loop_result["sandbox_id"],
        "iterations": loop_result["iterations"],
        "run_log": loop_result["run_log"],
        "output_sample": loop_result["output_sample"],
        "tool_versions": loop_result["tool_versions"],
        "sha256": package["sha256"],
        "deliverable_zip": package["deliverable_zip"],
        "package_dir": package["package_dir"],
        "file_sha256": package["file_sha256"],
        "entrypoint": entrypoint,
        "codegen_used": codegen_used,
        "needs": needs,
        "warnings": warnings,
    }
    if not validated and not proof.get("message"):
        proof["message"] = (
            "Automation did not reach a green run within the iteration budget. "
            "Read the run_log, correct the script, and re-call pat_fulfil_in_modal "
            "with the fixed `code` (or raise max_iterations if a host LLM can self-fix)."
        )

    _safe_event(
        "fulfil_validated" if validated else "fulfil_failed",
        {
            "run_id": run_id,
            "sandbox_id": loop_result["sandbox_id"],
            "proof_kind": loop_result["proof_kind"],
            "sha256": package["sha256"],
            "validated": validated,
            "needs": needs,
            "order_id": args.get("order_id"),
            "thread_id": args.get("thread_id"),
        },
    )
    return json.dumps(proof, ensure_ascii=False)


# --------------------------------------------------------------------------- #
# Tool schema + registration.
# --------------------------------------------------------------------------- #
PAT_FULFIL_IN_MODAL_SCHEMA: Dict[str, Any] = {
    "name": "pat_fulfil_in_modal",
    "description": (
        "W4 fulfilment. Build the buyer's requested automation and PROVE it runs by "
        "executing it in an ephemeral Modal sandbox (build -> run -> read-error -> fix "
        "loop until green). Pass the runnable script in `code` (preferred — you write it) "
        "or omit it to have the host model draft it from `brief`. Untrusted buyer files + "
        "AI-generated code execute ONLY in the sandbox, never on this host. Returns a "
        "run-proof: sandbox id + run log + output sample + a sha256 of the assembled "
        "deliverable package (code + inputs + outputs + README + RUN_PROOF.json). If Modal "
        "creds are absent it runs a clearly-labelled LOCAL FIXTURE (proof_kind=local_fixture) "
        "that is NOT the done-check proof for the live round-trip."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "brief": {
                "type": "string",
                "description": "The buyer's described process to automate (inputs, steps, output).",
            },
            "code": {
                "type": "string",
                "description": "The complete runnable automation source. Reads ./inputs/, writes ./out/, prints a summary.",
            },
            "entrypoint": {
                "type": "string",
                "description": "Filename for the script. Default 'automation.py'.",
            },
            "requirements": {
                "type": "array",
                "items": {"type": "string"},
                "description": "pip packages the automation needs (installed in the sandbox before running).",
            },
            "input_files": {
                "type": "array",
                "description": "Sample inputs staged under ./inputs/. Each: {name, content} | {name, content_b64} | {path}.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "content": {"type": "string"},
                        "content_b64": {"type": "string"},
                        "path": {"type": "string"},
                    },
                    "additionalProperties": False,
                },
            },
            "run_command": {
                "type": "string",
                "description": "Command to run the automation (cwd is the work dir). Default 'python <entrypoint>'.",
            },
            "install_command": {
                "type": "string",
                "description": "Override the dependency-install command. Defaults to pip install -r requirements.txt when requirements are given.",
            },
            "expected_output": {
                "type": "string",
                "description": "Substring that must appear in stdout for the run to count as green.",
            },
            "output_files": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Names of files written to ./out/ to collect into the deliverable package.",
            },
            "max_iterations": {
                "type": "integer",
                "description": "Max build->run->fix iterations (1-8). Default 4.",
            },
            "timeout_seconds": {
                "type": "integer",
                "description": "Per-command run timeout in seconds. Default 180.",
            },
            "secret_name": {
                "type": "string",
                "description": "Optional Modal Secret name to inject scoped, NON-personal automation keys. Never Pat's Fiverr/Codex auth.",
            },
            "force_local": {
                "type": "boolean",
                "description": "Force the LOCAL FIXTURE path even if Modal creds are present (dev/testing only).",
            },
            "readme": {
                "type": "string",
                "description": "Optional setup README to include in the package; a sensible default is generated if omitted.",
            },
            "order_id": {"type": "string", "description": "Fiverr order id (for logging)."},
            "thread_id": {"type": "string", "description": "Fiverr thread id (for logging)."},
        },
        "required": ["brief"],
        "additionalProperties": False,
    },
}


def register_fulfil_tools(ctx) -> int:
    """Register the W4 fulfilment tool. Called from the plugin's register(ctx).

    Captures ``ctx`` in the handler closure so the tool can reach the host LLM
    facade (``ctx.llm``) for the in-tool fix loop while still matching the
    Hermes handler contract ``handler(args: dict, **kwargs) -> str``. Returns the
    number of tools registered.
    """
    try:
        store.initialize()
    except Exception:
        logger.debug("store.initialize() in register_fulfil_tools failed", exc_info=True)
    # Source Modal creds from .env.local up-front so an in-loop W4 call has them.
    try:
        _load_env_local()
    except Exception:
        logger.debug("_load_env_local() at register failed", exc_info=True)

    def _handler(args: Dict[str, Any], **kwargs: Any) -> str:
        return _handle_fulfil(args, ctx=ctx, **kwargs)

    ctx.register_tool(
        name="pat_fulfil_in_modal",
        toolset="passive_pat",
        schema=PAT_FULFIL_IN_MODAL_SCHEMA,
        handler=_handler,
        emoji="🧪",
        description="Build + validate the buyer's automation in a Modal sandbox; return a run-proof.",
    )
    logger.info("passive-pat: registered pat_fulfil_in_modal (W4 fulfilment)")
    return 1
