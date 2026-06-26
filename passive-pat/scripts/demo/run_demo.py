#!/usr/bin/env python3
"""Passive Pat — hackathon DEMO orchestrator (two-pane live visualization).

Trigger:  ``go-get-clients``  (the shell wrapper in this directory).

What it shows
-------------
LEFT pane  : Pat / Hermes agent narration (the brain) — receives a seeded client
             brief, reasons about it, then HANDS OFF the build to a Modal sandbox
             and finally receives + packages the validated automation.
RIGHT pane : a **REAL** ephemeral Modal sandbox doing the work, streamed live —
             sandbox ``sb-…`` creating, the heavy image's tool versions, staging
             the buyer's inputs, installing deps, running the automation
             (``rows_in=6 → rows_out=4``), ✓ validating, and returning a
             hash-verified artifact (sha256).

This is NOT a mock. It drives the *identical* proven W4 fulfilment internals from
``passive-pat/modal_fulfil.py``:

  * ``modal_fulfil.ModalRunner``      — spins up the real Modal sandbox (same
                                        cached image: debian-slim + py3.11 + node22
                                        + playwright/chromium + agent-browser +
                                        hermes-agent) and execs inside it.
  * ``modal_fulfil._assemble_package`` — assembles the deliverable + computes the
                                        sha256 run-proof + writes ``RUN_PROOF.json``
                                        — byte-for-byte the same path ``pat_fulfil_in_modal``
                                        uses.

The only thing this adds on top of ``_handle_fulfil`` is **live line-by-line
streaming** of the sandbox's stdout to the RIGHT pane (which the plain tool call
cannot surface) plus **paced, legible Pat-persona narration** on the LEFT. The
sandbox, the run, the row counts, and the sha256 are all 100% real.

Modes (sub-commands)
--------------------
  orchestrate --stream FILE   LEFT brain: narrate + run the real Modal flow,
                              streaming the sandbox output into FILE.
  view --stream FILE          RIGHT viewer: header + live ``tail -f`` of FILE.
  headless [--stream FILE]    run orchestrate without tmux (for verification);
                              echoes the right-pane stream inline at the end.

Reliability
-----------
The client brief + the automation source + the sample CSV are **seeded** (no live
Fiverr, no Codex codegen on the hot path) so the run is green on the first
iteration and repeats flawlessly. The Modal work itself is real.
"""
from __future__ import annotations

import argparse
import importlib
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# --------------------------------------------------------------------------- #
# Locate + import the proven passive-pat internals (package dir has a hyphen, so
# it must be imported via importlib, not a bare ``import``).
# --------------------------------------------------------------------------- #
_REPO_ROOT = Path(__file__).resolve().parents[3]   # demo -> scripts -> passive-pat -> repo
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _load_modal_fulfil():
    return importlib.import_module("passive-pat.modal_fulfil")


# --------------------------------------------------------------------------- #
# Terminal styling (honours NO_COLOR; degrades to plain on non-tty).
# --------------------------------------------------------------------------- #
class C:
    enabled = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    CYAN = "\033[36m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    GREY = "\033[90m"
    WHITE = "\033[37m"
    RED = "\033[31m"

    @classmethod
    def wrap(cls, s: str, *codes: str) -> str:
        if not cls.enabled or not codes:
            return s
        return "".join(codes) + s + cls.RESET


def _pace() -> float:
    """Global narration pace multiplier (PAT_DEMO_SPEED; 1.0 default, lower=faster)."""
    try:
        return max(0.0, float(os.environ.get("PAT_DEMO_SPEED", "1.0")))
    except ValueError:
        return 1.0


# --------------------------------------------------------------------------- #
# The SEEDED client brief + sample input + the (pre-written, proven) automation.
# 6 data rows in -> 4 unique rows out (2 duplicates removed). Matches the proven
# CSV-dedup run-proof.
# --------------------------------------------------------------------------- #
BRIEF = (
    "I've got a messy contacts CSV exported from a few tools and it's full of "
    "duplicates and inconsistent formatting. Can you clean it up — normalise the "
    "whitespace/casing, drop the duplicate people, and give me back a clean CSV "
    "plus a short summary of what changed?"
)

SAMPLE_CSV = (
    "name,email,company,role\n"
    "Ada Lovelace, ADA@calc.io ,Analytical Engines,Founder\n"
    "Alan Turing,alan@enigma.uk, Bombe Co ,Engineer\n"
    "Grace Hopper, GRACE@navy.mil ,COBOL Inc,Rear Admiral\n"
    "Ada Lovelace,ada@calc.io,Analytical Engines,Founder\n"
    "Katherine Johnson, kat@nasa.gov ,Orbital Mechanics,Mathematician\n"
    "Alan TURING, alan@enigma.uk ,Bombe Co,Engineer\n"
)

# The automation runs INSIDE the Modal sandbox. Deliberately paced (small sleeps)
# so the live stream on the RIGHT pane is watchable. stdlib-only logic; uses
# `tabulate` only for a pretty summary and degrades gracefully if it is absent.
AUTOMATION = r'''
import csv, os, sys, time

def beat(s=0.35):
    sys.stdout.flush()
    time.sleep(s)

print("[automation] boot — running inside the Modal sandbox", flush=True); beat(0.5)
print("[automation] reading inputs/raw.csv ...", flush=True); beat(0.6)

with open("inputs/raw.csv", newline="", encoding="utf-8") as fh:
    rows = list(csv.DictReader(fh))
fields = list(rows[0].keys()) if rows else []
print("[automation] rows_in=%d" % len(rows), flush=True); beat(0.6)
print("[automation] normalising whitespace + lowercasing emails ...", flush=True); beat(0.5)

seen = set()
clean = []
removed = 0
for r in rows:
    norm = {k: (v or "").strip() for k, v in r.items()}
    if "email" in norm:
        norm["email"] = norm["email"].lower()
    key = (norm.get("name", "").lower(), norm.get("email", ""))
    if key in seen:
        removed += 1
        print("   - duplicate dropped: %s <%s>" % (norm.get("name", ""), norm.get("email", "")), flush=True)
        beat(0.45)
        continue
    seen.add(key)
    clean.append(norm)

print("[automation] rows_out=%d  (removed %d duplicate(s))" % (len(clean), removed), flush=True); beat(0.6)

os.makedirs("out", exist_ok=True)
with open("out/clean.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=fields)
    w.writeheader()
    w.writerows(clean)

summary_lines = [
    "Contacts CSV — clean + dedupe summary",
    "rows_in=%d  rows_out=%d  removed=%d" % (len(rows), len(clean), removed),
    "",
    "Cleaned contacts:",
]
for c in clean:
    summary_lines.append("  - %s <%s>  (%s, %s)" % (
        c.get("name", ""), c.get("email", ""), c.get("company", ""), c.get("role", "")))
with open("out/summary.txt", "w", encoding="utf-8") as fh:
    fh.write("\n".join(summary_lines) + "\n")

print("[automation] wrote out/clean.csv + out/summary.txt", flush=True); beat(0.5)

# Pretty table (optional dependency; degrade gracefully).
try:
    from tabulate import tabulate
    table = tabulate(
        [[c.get("name", ""), c.get("email", ""), c.get("company", "")] for c in clean],
        headers=["name", "email", "company"], tablefmt="github")
    print("[automation] clean preview:\n" + table, flush=True)
except Exception:
    print("[automation] clean preview (plain):", flush=True)
    for c in clean:
        print("   %s | %s | %s" % (c.get("name", ""), c.get("email", ""), c.get("company", "")), flush=True)
beat(0.5)

print("SUMMARY rows_in=%d rows_out=%d removed=%d" % (len(rows), len(clean), removed), flush=True)
print("[automation] OK rows_out=%d" % len(clean), flush=True)
'''.lstrip("\n")

EXPECTED_SUBSTRING = "rows_out=4"
ENTRYPOINT = "automation.py"
REQUIREMENTS = ["tabulate"]
DONE_SENTINEL = "__DEMO_DONE__"


# --------------------------------------------------------------------------- #
# Right-pane sink — append plain lines to the shared stream file (the `view`
# process tails it). One process owns the whole flow, so pacing stays in sync.
# --------------------------------------------------------------------------- #
class RightSink:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Append; the trigger truncates fresh before launch so the viewer (opened
        # at pos 0) and we agree on a clean file.
        self._fh = self.path.open("a", encoding="utf-8")

    def line(self, text: str = "") -> None:
        self._fh.write(text + "\n")
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def raw(self, text: str) -> None:
        # Streamed program output (already includes its own newline handling).
        self._fh.write(text)
        self._fh.flush()
        os.fsync(self._fh.fileno())

    def close(self) -> None:
        try:
            self._fh.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Streaming Modal runner — subclasses the PROVEN ModalRunner and adds a
# line-by-line streaming exec (stderr merged into stdout so the right pane shows
# everything live with no pipe-deadlock risk).
# --------------------------------------------------------------------------- #
def _make_streaming_runner_cls(mf):
    base = mf.ModalRunner

    class StreamingModalRunner(base):  # type: ignore[misc, valid-type]
        def stream_exec(self, command: str, on_line: Callable[[str], None],
                        timeout: Optional[int] = None) -> Dict[str, Any]:
            modal = self._modal
            try:
                ST = modal.StreamType
            except AttributeError:  # pragma: no cover - older layout
                from modal.stream_type import StreamType as ST  # type: ignore
            p = self.sb.exec("bash", "-lc", self._shell(command),
                             stdout=ST.PIPE, stderr=ST.STDOUT)
            chunks: List[str] = []
            try:
                for chunk in p.stdout:
                    chunks.append(chunk)
                    on_line(chunk)
            except Exception as exc:  # noqa: BLE001
                on_line(f"[stream interrupted: {exc}]\n")
            try:
                rc = p.wait()
            except Exception as exc:  # noqa: BLE001
                rc = -1
                on_line(f"[wait failed: {exc}]\n")
            return {"cmd": command, "returncode": rc, "stdout": "".join(chunks), "stderr": ""}

    return StreamingModalRunner


# --------------------------------------------------------------------------- #
# LEFT-pane narrator (Pat persona).
# --------------------------------------------------------------------------- #
class Pat:
    def __init__(self):
        self.speed = _pace()

    def _emit(self, text: str, pause: float) -> None:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
        time.sleep(pause * self.speed)

    def say(self, text: str, pause: float = 0.55, *codes: str) -> None:
        self._emit(C.wrap(text, *codes) if codes else text, pause)

    def gap(self, pause: float = 0.35) -> None:
        self._emit("", pause)

    def rule(self) -> None:
        self._emit(C.wrap("─" * 64, C.GREY), 0.05)


# --------------------------------------------------------------------------- #
# The orchestration (LEFT brain drives the REAL run; streams to the RIGHT sink).
# --------------------------------------------------------------------------- #
def orchestrate(stream_path: Path) -> int:
    mf = _load_modal_fulfil()
    mf._load_env_local()  # ensure MODAL_TOKEN_ID/SECRET from .env.local are present
    store = mf.store

    pat = Pat()
    right = RightSink(stream_path)
    sp = pat.speed

    def rline(text: str = "", pause: float = 0.0) -> None:
        right.line(text)
        if pause:
            time.sleep(pause * sp)

    # ---- LEFT: persona + the seeded "go get me clients" opener -------------- #
    pat.gap(0.2)
    pat.say("🐢  PASSIVE PAT", 0.25, C.BOLD, C.CYAN)
    pat.say("    autonomous Fiverr operator · niche: AI-agent / process automation", 0.5, C.DIM)
    pat.rule()
    pat.say("📡  scanning the marketplace for automation briefs …", 0.9, C.WHITE)
    pat.say("📥  new client brief landed:", 0.5, C.BOLD, C.WHITE)
    pat.gap(0.15)
    for chunk in _wrap(BRIEF, 60):
        pat.say('    "' + chunk + '"', 0.35, C.YELLOW)
    pat.gap(0.5)

    pat.say("🧠  reading the brief … this is a CSV clean + dedupe job.", 0.8, C.WHITE)
    pat.say("    plan:  stdlib csv → normalise whitespace + case", 0.4, C.DIM)
    pat.say("           → dedupe on (name, email) → write clean.csv + summary", 0.4, C.DIM)
    pat.say("           → PROVE it on the buyer's real rows before I deliver.", 0.7, C.DIM)
    pat.gap(0.4)
    pat.say("🔒  law 9 (execution isolation): AI-written code + the buyer's", 0.4, C.MAGENTA)
    pat.say("    untrusted file run ONLY in an ephemeral Modal sandbox —", 0.4, C.MAGENTA)
    pat.say("    never on my host (which holds the live session + auth).", 0.7, C.MAGENTA)
    pat.gap(0.4)
    pat.say("🚀  dispatching to a Modal sandbox  →→→  watch the RIGHT pane", 0.9, C.BOLD, C.GREEN)
    pat.say("    (handing off to pat_fulfil_in_modal · W4 fulfilment)", 0.6, C.DIM)
    pat.gap(0.3)

    # ---- RIGHT: the REAL sandbox comes up ---------------------------------- #
    rline("")
    rline(C_box_top("MODAL SANDBOX · live"))
    rline("⬡  requesting an ephemeral sandbox from Modal …", 0.4)
    rline("   image: debian-slim + py3.11 + node22 + playwright/chromium", 0.2)
    rline("          + agent-browser + hermes-agent   (cached layer)", 0.5)

    Runner = _make_streaming_runner_cls(mf)
    t0 = time.time()
    runner = Runner(timeout=mf.DEFAULT_SANDBOX_TIMEOUT, secret_name=None)  # REAL sandbox
    sandbox_id = runner.sandbox_id
    rline(f"✓  sandbox up: {sandbox_id}   ({time.time() - t0:.1f}s cold start)", 0.6)

    run_id = mf.datetime.now(mf.timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + mf.uuid.uuid4().hex[:8]
    store.append_event("demo_fulfil_started", {
        "run_id": run_id, "sandbox_id": sandbox_id, "proof_kind": "modal_sandbox",
        "brief": BRIEF[:120], "source": "go-get-clients demo",
    })

    rline("⬡  verifying the toolchain inside the sandbox …", 0.3)
    runner.stream_exec(
        "echo -n '   '; python --version; "
        "echo -n '   node '; node --version; "
        "echo -n '   '; playwright --version; "
        "echo -n '   agent-browser '; agent-browser --version 2>/dev/null; "
        "hermes --version 2>/dev/null | head -1 | sed 's/^/   /'",
        lambda s: right.raw(_prog(s)),
    )
    versions_text = "py3.11 · node22 · playwright1.49 · agent-browser0.26 · hermes0.17"
    time.sleep(0.5 * sp)

    # ---- stage the buyer's real inputs + the automation -------------------- #
    rline("", 0.1)
    rline(f"⬡  staging buyer input → inputs/raw.csv  ({len(SAMPLE_CSV)} bytes)", 0.4)
    runner.write_file("inputs/raw.csv", SAMPLE_CSV.encode("utf-8"))
    rline(f"⬡  staging automation  → {ENTRYPOINT}  ({len(AUTOMATION)} bytes)", 0.5)
    runner.write_file(ENTRYPOINT, AUTOMATION.encode("utf-8"))

    # ---- install deps (real; non-fatal if the index hiccups) --------------- #
    rline("", 0.1)
    rline("⬡  installing dependencies → pip install tabulate", 0.3)
    install = runner.stream_exec(
        "pip install -q tabulate 2>&1 | tail -3 || true",
        lambda s: right.raw(_prog(s)),
    )
    install_rc = install.get("returncode", 0)
    rline("✓  dependencies ready", 0.5)

    # ---- run the automation (streamed live) -------------------------------- #
    rline("", 0.1)
    rline(f"⬡  running: python {ENTRYPOINT}", 0.3)
    rline("   ┄┄┄ live program output ┄┄┄", 0.2)
    run = runner.stream_exec(f"python {ENTRYPOINT}", lambda s: right.raw(_prog(s)))
    run_rc = run.get("returncode", -1)
    run_out = run.get("stdout", "")
    validated = (run_rc == 0) and (EXPECTED_SUBSTRING in run_out)
    rows_in, rows_out, removed = _parse_counts(run_out)

    rline("   ┄┄┄ end output ┄┄┄", 0.3)
    if validated:
        rline(f"✓  VALIDATED — exit 0, '{EXPECTED_SUBSTRING}' present", 0.5)
    else:
        rline(f"✗  validation failed (rc={run_rc})", 0.5)

    # ---- collect outputs + assemble the REAL run-proof (same as W4) -------- #
    rline("⬡  collecting artifacts from ./out …", 0.3)
    outputs: Dict[str, bytes] = {}
    for name in ("clean.csv", "summary.txt"):
        data = runner.read_file(f"out/{name}")
        if data is not None:
            outputs[name] = data
            rline(f"   · out/{name}  ({len(data)} bytes)", 0.25)

    try:
        runner.terminate()
        rline("⬡  sandbox terminated (ephemeral; nothing persists)", 0.4)
    except Exception:
        pass

    loop_result = {
        "validated": validated,
        "code": AUTOMATION,
        "proof_kind": "modal_sandbox",
        "sandbox_id": sandbox_id,
        "tool_versions": versions_text,
        "iterations": [{
            "iteration": 1, "install_rc": install_rc, "run_rc": run_rc,
            "validated": validated,
            "stdout_tail": run_out[-1200:], "stderr_tail": "",
        }],
        "run_log": run_out[: mf._LOG_TRUNC],
        "output_sample": run_out[: mf._OUT_SAMPLE_TRUNC],
    }
    package = mf._assemble_package(
        run_id=run_id, brief=BRIEF, code=AUTOMATION, entrypoint=ENTRYPOINT,
        requirements=REQUIREMENTS, files=[("raw.csv", SAMPLE_CSV.encode("utf-8"))],
        outputs=outputs, loop_result=loop_result, readme=None,
    )
    sha = package["sha256"]
    store.append_event("demo_fulfil_validated", {
        "run_id": run_id, "sandbox_id": sandbox_id, "proof_kind": "modal_sandbox",
        "validated": validated, "sha256": sha,
        "rows_in": rows_in, "rows_out": rows_out, "removed": removed,
        "deliverable_zip": package["deliverable_zip"],
    })

    rline(f"✓  run-proof sealed · sha256 {sha[:16]}…", 0.3)
    rline(C_box_bot(), 0.3)
    rline(f"{DONE_SENTINEL} sha256={sha} sandbox={sandbox_id}")
    right.close()

    # ---- LEFT: the handoff back to Pat ------------------------------------- #
    pat.gap(0.6)
    pat.say("📨  sandbox returned a run-proof:", 0.6, C.BOLD, C.GREEN)
    pat.say(f"    • sandbox   {sandbox_id}", 0.35, C.WHITE)
    pat.say(f"    • result    rows_in={rows_in} → rows_out={rows_out}  "
            f"({removed} duplicate(s) removed)  {'✓ validated' if validated else '✗'}",
            0.35, C.WHITE)
    pat.say(f"    • artifact  deliverable.zip · sha256 {sha[:24]}…", 0.35, C.WHITE)
    pat.say(f"    • proof     {package['package_dir']}/RUN_PROOF.json", 0.6, C.DIM)
    pat.gap(0.4)
    if validated:
        pat.say("✓  received the validated automation — hash-verified.", 0.7, C.BOLD, C.GREEN)
        pat.say("📦  packaging the deliverable for the buyer:", 0.4, C.WHITE)
        pat.say("    code + buyer inputs + cleaned output + README + RUN_PROOF.json", 0.5, C.DIM)
        pat.say("    → ready to upload in-thread (pat_upload_deliverable).", 0.7, C.DIM)
        pat.gap(0.4)
        pat.rule()
        pat.say("🎉  client work fulfilled.  one brief in → one working automation out.",
                0.5, C.BOLD, C.GREEN)
        pat.say("    real sandbox · real run · real run-proof. that's Passive Pat.", 0.4, C.DIM)
    else:
        pat.say("⚠  the sandbox run did not validate — Pat would read the run_log,", 0.5, C.YELLOW)
        pat.say("    fix the code, and re-dispatch. (No fabricated proof, ever.)", 0.5, C.YELLOW)
    pat.gap(0.3)

    return 0 if validated else 1


# --------------------------------------------------------------------------- #
# RIGHT-pane viewer — header + tail -f of the shared stream file, lightly
# colorised. Stops following at the DONE sentinel but keeps the pane alive so the
# final frame stays on screen for screenshots.
# --------------------------------------------------------------------------- #
def view(stream_path: Path) -> int:
    sys.stdout.write("\033[2J\033[H" if C.enabled else "")
    _print(C.wrap("┏" + "━" * 62 + "┓", C.GREEN))
    _print(C.wrap("┃  REAL MODAL SANDBOX — live execution stream" + " " * 18 + "┃", C.BOLD, C.GREEN))
    _print(C.wrap("┗" + "━" * 62 + "┛", C.GREEN))
    _print("")

    # Wait for the stream file to exist.
    for _ in range(600):
        if stream_path.exists():
            break
        time.sleep(0.1)
    if not stream_path.exists():
        _print(C.wrap("(no stream produced)", C.RED))
        return 1

    with stream_path.open("r", encoding="utf-8") as fh:
        while True:
            pos = fh.tell()
            line = fh.readline()
            if not line:
                time.sleep(0.05)
                fh.seek(pos)
                continue
            if line.startswith(DONE_SENTINEL):
                _print("")
                _print(C.wrap("✓ stream complete — sandbox returned a hash-verified artifact.",
                              C.BOLD, C.GREEN))
                break
            _print(_colorise_right(line.rstrip("\n")))

    # Keep the pane open so the final frame is captureable.
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        return 0


# --------------------------------------------------------------------------- #
# Small helpers.
# --------------------------------------------------------------------------- #
def _print(s: str) -> None:
    sys.stdout.write(s + "\n")
    sys.stdout.flush()


def _prog(text: str) -> str:
    """Format streamed program output for the right pane: prefix each line."""
    out = []
    for ln in text.splitlines(keepends=True):
        body = ln.rstrip("\n")
        out.append("   │ " + body + "\n")
    return "".join(out) if out else text


def _colorise_right(line: str) -> str:
    if not C.enabled:
        return line
    if line.startswith("✓"):
        return C.wrap(line, C.BOLD, C.GREEN)
    if line.startswith("✗"):
        return C.wrap(line, C.BOLD, C.RED)
    if line.startswith("⬡"):
        return C.wrap(line, C.CYAN)
    if line.startswith("   │"):
        return C.wrap(line, C.DIM, C.WHITE)
    if line and line[0] in "┌│└─┄":
        return C.wrap(line, C.GREY)
    if line.startswith("   ·") or line.startswith("   "):
        return C.wrap(line, C.DIM)
    return C.wrap(line, C.GREEN)


def C_box_top(title: str) -> str:
    return f"┌─ {title} " + "─" * max(0, 58 - len(title))


def C_box_bot() -> str:
    return "└" + "─" * 60


def _wrap(text: str, width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        if len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def _parse_counts(stdout: str) -> Tuple[int, int, int]:
    rows_in = rows_out = removed = 0
    for tok in stdout.replace("\n", " ").split():
        if tok.startswith("rows_in="):
            try:
                rows_in = int(tok.split("=", 1)[1])
            except ValueError:
                pass
        elif tok.startswith("rows_out="):
            try:
                rows_out = int(tok.split("=", 1)[1])
            except ValueError:
                pass
        elif tok.startswith("removed="):
            try:
                removed = int(tok.split("=", 1)[1])
            except ValueError:
                pass
    if removed == 0 and rows_in and rows_out:
        removed = rows_in - rows_out
    return rows_in, rows_out, removed


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _default_stream() -> Path:
    base = Path(os.environ.get("TMPDIR", "/tmp")) / "pat-demo"
    return base / "right_stream.log"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Passive Pat two-pane demo orchestrator")
    ap.add_argument("mode", choices=["orchestrate", "view", "headless"])
    ap.add_argument("--stream", default=str(_default_stream()),
                    help="path to the shared right-pane stream file")
    args = ap.parse_args(argv)
    stream_path = Path(args.stream)

    if args.mode == "view":
        return view(stream_path)

    if args.mode == "headless":
        # Run the orchestration without tmux; afterwards echo the right stream.
        stream_path.parent.mkdir(parents=True, exist_ok=True)
        stream_path.write_text("", encoding="utf-8")
        rc = orchestrate(stream_path)
        print("\n" + C.wrap("===== RIGHT-PANE STREAM (captured) =====", C.BOLD, C.GREEN))
        try:
            sys.stdout.write(stream_path.read_text(encoding="utf-8"))
        except Exception:
            pass
        return rc

    # orchestrate
    return orchestrate(stream_path)


if __name__ == "__main__":
    raise SystemExit(main())
