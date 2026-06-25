# Modal Sandbox Image: Hermes + Playwright + Chromium

**Goal:** an ephemeral Modal sandbox image that lets "Passive Pat" *build* and *run/validate* AI-generated
automations. Those automations are frequently themselves **Hermes agents** and/or **Playwright browser
flows**, so the image must ship: the `hermes-agent` Python package + deps, **agent-browser** (Hermes's
bundled browser tool) and/or **Playwright + Chromium** directly, plus the apt libs Chromium needs.

Sources read (authoritative):
- Modal docs (WebFetched 2026-06-25): `guide/sandboxes`, `guide/images`, `examples/webscraper`, `guide/secrets`; `modal-docs` house skill.
- Local install: `/Users/chaosalchemist/.hermes/.install_method` = `git`; `~/.local/bin/hermes` is a bash shim → `~/.hermes/hermes-agent/venv/bin/hermes`; venv is `uv`-managed CPython **3.11.14**.
- `hermes-agent` repo: `pyproject.toml` (requires-python `>=3.11,<3.14`, name `hermes-agent`, v0.17.0, on PyPI), the production **`Dockerfile`** (the canonical Linux recipe), `package.json` (`agent-browser ^0.26.0`, node `>=20`).
- `agent-browser` npm package (`scripts/postinstall.js`, `README.md`): standalone **Rust binary**, downloads its own Chrome.

---

## 0. Key facts that drive the recipe

**Hermes is a normal pip package.** `hermes-agent==0.17.0` is published on PyPI. The official installer
(`curl https://hermes-agent.nousresearch.com/install.sh | bash`) just bootstraps `uv`, git-clones to
`~/.hermes/hermes-agent`, and runs `uv pip install -e ".[all,dev]"` against CPython 3.11. For a container
we don't need any of that ceremony — `pip install "hermes-agent[all]"` reproduces it. Python **3.11**
matches this machine exactly (3.13 also works; the official Docker image uses 3.13).

**agent-browser is NOT Playwright and does NOT need Node at runtime.** It's a self-contained Rust binary
(`bin/agent-browser-linux-x64` / `-linux-arm64`). The npm package is only a delivery shim: its
`postinstall.js` downloads the matching prebuilt binary from GitHub releases. Its README is explicit:
*"No Playwright or Node.js required for the daemon."* It downloads its **own** Chrome (Chrome for Testing)
via `agent-browser install`, and on Linux needs system libs via `agent-browser install --with-deps`.
=> You can install it via `npm i -g agent-browser` **or** just `curl` the linux binary straight from the
GitHub release and skip Node entirely (unless you also want Hermes's npm-based TUI/web bits).

**How the real Hermes Dockerfile does Chromium** (the ground truth): it installs Node 22 (Debian's bundled
node is EOL 20.x, so they copy node:22), then runs
`npx playwright install --with-deps chromium --only-shell` — i.e. it leans on Playwright's installer to pull
Chromium **and** all the apt libraries Chromium needs, even though agent-browser ships its own Chrome.
`PLAYWRIGHT_BROWSERS_PATH` is pinned to a fixed path so the browser survives volume overlays.

**Two browser stacks, pick per need (the "AND/OR"):**
- **Playwright + Chromium** — for automations written as raw Playwright scripts. `pip install playwright` +
  `playwright install --with-deps chromium`.
- **agent-browser** — for automations that drive the browser through *Hermes's* browser tool.
- Baking **both** is simplest/most compatible but ~2x browser download (~700 MB Chrome + Chromium shell).
  If you know the automation class, bake one. Playwright's `--with-deps` provides the apt libs that
  agent-browser's Chrome also needs, so installing Playwright-with-deps first makes a later
  `agent-browser install` cheap (deps already present).

**Modal version:** Hermes pins `modal==1.3.4` in its `modal` extra, so we target the **Modal 1.x** API
(`modal.Image`, `modal.Sandbox.create`, `modal.Secret`, `modal.Volume`) — which is what the fetched docs show.

---

## 1. The concrete `modal.Image` definition

Recommended: **PyPI install of Hermes** (reproducible, no repo copy), Node 22 via NodeSource (Debian's is
too old for agent-browser's `>=20`), Playwright+Chromium, and agent-browser. Layer order = least-changing
first so the cache holds.

```python
# image.py  — build/deploy ONCE, reuse for every sandbox
import modal

PLAYWRIGHT_VERSION = "1.49.1"   # pin; bump deliberately
HERMES_VERSION     = "0.17.0"   # matches local install
AGENT_BROWSER_VER  = "0.26.0"   # matches hermes package.json
NODE_MAJOR         = "22"       # agent-browser needs >=20; hermes uses 22 LTS

pat_sandbox_image = (
    modal.Image.debian_slim(python_version="3.11")
    # --- base OS libs + Node 22 (NodeSource; debian_slim ships none / too old) ---
    .apt_install("curl", "ca-certificates", "git", "gnupg", "xz-utils", "procps")
    .run_commands(
        # NodeSource setup -> installs nodejs 22 (npm bundled)
        f"curl -fsSL https://deb.nodesource.com/setup_{NODE_MAJOR}.x | bash -",
        "apt-get install -y --no-install-recommends nodejs",
        "node --version && npm --version",
    )
    # --- Playwright + Chromium + ALL its apt deps (the heavy, stable layer) ---
    .env({"PLAYWRIGHT_BROWSERS_PATH": "/opt/ms-playwright"})
    .pip_install(f"playwright=={PLAYWRIGHT_VERSION}")
    .run_commands(
        "playwright install --with-deps chromium",   # installs chromium + apt libs
    )
    # --- Hermes agent (pip, from PyPI) + provider extras the automations may use ---
    #     [all] = cron,cli,pty,mcp,web,google,youtube,...  Add provider extras as needed.
    .pip_install(
        f"hermes-agent[all]=={HERMES_VERSION}",
        "anthropic==0.87.0",   # if built automations talk to Anthropic directly
    )
    # --- agent-browser (Hermes's browser tool): npm shim downloads the rust binary,
    #     then `install --with-deps` fetches Chrome-for-Testing (+ libs, already present) ---
    .run_commands(
        f"npm install -g agent-browser@{AGENT_BROWSER_VER}",
        "agent-browser install --with-deps",   # downloads Chrome; --with-deps = apt libs
    )
    # --- ephemeral, NON-personal Hermes home (NO baked OAuth/keys — see §3) ---
    .env({
        "HERMES_HOME": "/root/.hermes",
        "HERMES_DISABLE_LAZY_INSTALLS": "1",      # everything we need is baked
        "PYTHONUNBUFFERED": "1",
    })
)
```

Notes / correctness:
- `debian_slim` is Debian-based, so `apt-get` (and therefore `playwright install --with-deps`) works. The
  Modal webscraper example does the equivalent (`apt-add-repository non-free contrib` +
  `playwright install-deps chromium`); `--with-deps` rolls that into one step on current Playwright.
- `PLAYWRIGHT_BROWSERS_PATH` is set **before** `playwright install` so the browser lands in a fixed,
  image-baked location (mirrors the Hermes Dockerfile). Keep it outside any path you later mount a Volume
  over, or the baked browser disappears at runtime.
- **Slim variants:** drop the `agent-browser` block if automations are pure Playwright; drop the Playwright
  block (and add `agent-browser install --with-deps`, which then also pulls the apt libs) if they only use
  Hermes's browser tool.

**Alternative A — use Hermes's own published Docker image** (skip rebuilding the stack):
```python
pat_sandbox_image = modal.Image.from_registry(
    "ghcr.io/nousresearch/hermes-agent:latest",   # Hermes publishes this image
    add_python="3.11",  # only if the tag lacks a usable python on PATH
)
```
Caveat: that image uses **s6-overlay as PID 1** and a non-root `hermes` user — fine for `docker run`, but
Modal injects its own init/entrypoint for sandboxes, so the s6 supervision tree won't run. Good for
"Hermes is already installed" but you lose control over layout. Treat as a fallback, not the default.

**Alternative B — install from the LOCAL repo** (for unreleased/edited Hermes):
```python
.add_local_dir("/Users/chaosalchemist/.hermes/hermes-agent", remote_path="/opt/hermes", copy=True)
.run_commands("cd /opt/hermes && uv pip install --system -e '.[all]'")
```
`copy=True` is **required** — by default `add_local_dir` mounts files at *runtime*, so a build-time
`pip install -e` against them would fail; `copy=True` bakes them into the layer first. (Exclude
`node_modules`, `.venv`, `state.db`, `auth.json`, `.env`, `config.yaml` — see `.dockerignore`.)

---

## 2. Pre-build vs per-run (build ONCE, reuse everywhere)

Per the Images docs: *"Modal uses the definition of an Image to determine whether it needs to be rebuilt.
If the definition hasn't changed since the last time you ran or deployed your App, the previous version
will be pulled from the cache."* Images are cached **per layer** (per `Image` method call) and built
**lazily on first use**. So:

- The image is **NOT** rebuilt per `Sandbox.create`. It's built once (first time the owning App is
  run/deployed or the image is first used), content-hashed, and reused for every subsequent sandbox.
- Reference it from the sandbox like this:

```python
import modal
from image import pat_sandbox_image

app = modal.App.lookup("passive-pat", create_if_missing=True)   # ephemeral-friendly

sb = modal.Sandbox.create(
    image=pat_sandbox_image,
    app=app,
    timeout=15 * 60,          # default 5 min, max 24 h
    secrets=[modal.Secret.from_name("pat-automation-keys")],   # §3
    # volumes={"/work": modal.Volume.from_name("pat-artifacts", create_if_missing=True)},
)
# build the AI-generated automation, then validate it inside the sandbox:
p = sb.exec("bash", "-lc", "hermes --version && playwright --version && agent-browser --version")
print(p.stdout.read())
p = sb.exec("python", "/work/generated_automation.py")
for line in p.stdout:
    print(line, end="")
sb.terminate()
```

**Pre-build deliberately** (don't pay the build cost on a user's first request) by deploying an app that
references the image, or by force-building:
```bash
modal deploy image.py        # or: modal run a trivial fn that uses the image
MODAL_FORCE_BUILD=1 modal deploy image.py   # force a clean rebuild
```

**Cold-start expectations:**
- *First* build of this image is the slow one: NodeSource + `npm`, Playwright `--with-deps` Chromium
  (apt libs + ~150 MB shell) and/or agent-browser's Chrome (~700 MB) push build time to roughly **5–12 min**
  and the image to **~2–4 GB**.
- After that, **no rebuild**. A fresh `Sandbox.create` is just a container cold start — **single-digit
  seconds** to start, since the heavy install already happened at build time.

---

## 3. Hermes auth/config inside an ephemeral sandbox (secrets stance)

**The brain stays local; the sandbox is a worker.** When Hermes acts as Pat's planner (deciding *what*
automation to build) it runs on Pat's machine with his personal OAuth (`~/.hermes/.anthropic_oauth.json`,
`auth.json`, `config.yaml`). **None of that goes into the image.**

**Does a *built* automation need creds to run/validate?** Only if the automation itself calls an LLM/API at
runtime (many Hermes automations do — they're Hermes agents). In that case Hermes reads creds from the
**environment** (its `.env` model: `OPENROUTER_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, etc. — see
`.env.example`). So inject a *scoped, non-personal* key via a Modal Secret rather than baking the user's
OAuth:

```bash
modal secret create pat-automation-keys \
    OPENROUTER_API_KEY=sk-or-... \
    ANTHROPIC_API_KEY=sk-ant-...
```
```python
sb = modal.Sandbox.create(image=..., app=..., secrets=[modal.Secret.from_name("pat-automation-keys")])
```
Modal exposes secret entries as env vars inside the container; Hermes picks them up automatically (no file
needed). Use a dedicated/limited key for sandbox automations, not Pat's personal account OAuth.

**What MUST NOT go into the image (or any layer / log / artifact):**
- `~/.hermes/.anthropic_oauth.json`, `~/.hermes/auth.json`, `~/.hermes/.env`, `~/.hermes/config.yaml`
- the local `state.db` / `health.db` / sessions / memories
- any personal OpenRouter/Anthropic/Google OAuth or API key.

Point `HERMES_HOME=/root/.hermes` so the sandbox boots a **fresh, empty** Hermes home (config supplied via
env vars / a non-secret baked `config.yaml` snippet if needed). **agent-browser** needs *no* auth for local
headless Chromium; only cloud-browser providers would, and per the `modal-docs` skill, logged-in marketplace
sessions (Fiverr/Upwork device-trust) should stay on **local headed** Playwright — don't run those in Modal.

---

## 4. Playwright-in-sandbox specifics

- **Headless launch in a container:** `await p.chromium.launch()` is headless by default (matches Modal's
  webscraper example) — no Xvfb needed for headless. Provide the standard container-hardening flags when
  launching:
  ```python
  browser = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
  ```
  `--no-sandbox` because the container already isolates; `--disable-dev-shm-usage` avoids Chromium's tiny
  `/dev/shm` crashing on big pages.
- **`--with-deps`** is what makes this reliable: Playwright's installer knows Chromium's full apt dependency
  set (libnss3, libatk, libxkbcommon, libgbm, libasound2, fonts, etc.) and installs them, so you don't
  hand-maintain an `apt_install` list. This is exactly the Hermes Dockerfile approach
  (`playwright install --with-deps chromium`) and the Modal example approach (`playwright install-deps`).
- **No special Modal sandbox flags** are required for headless Chromium; standard CPU sandbox is fine.
  Raise `timeout` for long flows. Consider a Volume for screenshots/artifacts; bump memory for heavy pages.

---

## 5. Caveats / gotchas

- **Image size & build time:** Chromium/Chrome dominate. Baking both Playwright Chromium *and*
  agent-browser's Chrome → ~2–4 GB and 5–12 min first build. Pick one stack if you can; use
  `playwright install chromium --only-shell` (headless shell, smaller) when you don't need headed/full
  Chromium (Hermes itself uses `--only-shell`).
- **Node + Python coexistence:** `debian_slim` has Python but no Node; Debian's bundled Node is too old for
  agent-browser (`>=20`). Install Node 22 via NodeSource (shown) — don't rely on `apt_install("nodejs")`.
- **agent-browser ≠ Playwright:** they download *separate* browsers. Installing one does not satisfy the
  other's browser, only the shared apt libs. Don't assume `playwright install` gives agent-browser its Chrome.
- **`add_local_dir` needs `copy=True`** if you build-time `pip install -e` from it; otherwise files are
  runtime-mounted and the build step won't see them. Always exclude `node_modules`, `.venv`, `state.db`,
  and the secret files when copying the local repo.
- **`PLAYWRIGHT_BROWSERS_PATH` vs Volumes:** set it before `playwright install`, and keep it off any path a
  runtime Volume overlays, or the baked browser vanishes (the bug the Hermes Dockerfile comment calls out).
- **Lazy installs:** Hermes lazy-installs some provider deps at first use via PyPI; sandboxes may block
  egress. Set `HERMES_DISABLE_LAZY_INSTALLS=1` and pre-bake every extra/provider the automations need
  (`hermes-agent[all]` + e.g. `anthropic`), exactly as the production Dockerfile does.
- **Don't `from_registry` Hermes's image expecting s6 supervision** — Modal overrides PID 1; the s6 service
  tree (dashboard/gateways) won't come up. Use it only as a "Hermes is preinstalled" base and drive it via
  `sb.exec`.
- **Cold start ≠ build:** only the first build is slow; pre-build via `modal deploy` so end users never see it.
- **Pin versions** (`playwright`, `hermes-agent`, `agent-browser`, Node major). Hermes's pyproject exact-pins
  every dep on purpose (supply-chain blast radius); mirror that discipline here.
