# passive-pat — manual trigger (`pat`)

**V0 = say-to-run.** PIVOT from cron: the operator fires Passive Pat **on demand** by typing or
dictating a short phrase. Real launchd/cron is deferred (see "Later: cron" below).

Each phrase maps to the verified Hermes one-shot:

```bash
hermes -z "<kickoff>" -m gpt-5.5 --provider openai-codex --yolo -t passive_pat
```

The wrapper picks the right run-kickoff prompt (from `.context/plan/operator-system-prompt.md` §2),
writes the run **mode** into `~/.hermes/passive-pat/run.config.json`, runs a **precondition check**
(is the logged-in CDP Chrome on `:9222` up?), then launches the session.

## Install (one-liner)

Add a `pat` shell function that forwards to the wrapper (zsh — swap `~/.zshrc` for `~/.bashrc` on bash):

```bash
echo 'pat(){ bash "/Users/chaosalchemist/Github/PassiveOS/passive-pat/scripts/pat-run.sh" "$@"; }' >> ~/.zshrc && source ~/.zshrc
```

Alternative (alias, if you prefer):

```bash
chmod +x /Users/chaosalchemist/Github/PassiveOS/passive-pat/scripts/pat-run.sh
echo 'alias pat="/Users/chaosalchemist/Github/PassiveOS/passive-pat/scripts/pat-run.sh"' >> ~/.zshrc && source ~/.zshrc
```

## The phrases

| Say / type            | What it does                                                                 |
|-----------------------|------------------------------------------------------------------------------|
| `pat apply`           | **W1 Find & Apply — Read-Mode rehearsal (default, safe).** Drafts + screenshots, ZERO real sends. |
| `pat apply --go`      | **W1 Find & Apply — Execute mode (armed).** Real applications. Requires live Chrome. |
| `pat apply execute`   | same as `--go` (dictation-friendly).                                         |
| `pat apply go`        | same as `--go` (dictation-friendly).                                         |
| `pat report`          | **W5 Daily Board Report.** Read-only; reconciles from `events.jsonl`.        |
| `pat run`             | **Full W1→W5 pass — Read-Mode rehearsal (default).**                         |
| `pat run --go`        | **Full W1→W5 pass — Execute mode (armed).**                                  |
| `pat help`            | usage.                                                                       |

Add `--print` (or `-n`) to any command to see the resolved invocation + mode **without launching**:
`pat apply --go --print`.

## What the precondition check does

Before an **Execute** run (`--go`), the wrapper confirms the human's already-logged-in, PerimeterX-cleared
Chrome is reachable over CDP on `:9222` (a read-only `GET /json/version`; it never drives the browser)
and does a quick Fiverr-tab sanity check. If Chrome is **down** it **halts + notifies**:

- a macOS notification (`osascript`),
- a `needs_login` line appended to `~/.hermes/passive-pat/needs_state.jsonl`,
- a non-zero exit — so a doomed session never launches.

**Read-Mode** (`pat apply`, `pat run`) skips the hard live-Chrome requirement (warns only). **`pat report`**
needs no browser at all (it reads `events.jsonl`).

The wrapper **attaches** to the existing Chrome; it never launches Chrome, auto-logs-in, or solves a captcha.
Launch Chrome once by hand and log into Fiverr:

```bash
# example — launch a debuggable Chrome, then log into Fiverr in it by hand
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222
```

## Config & env

- **Mode** is written by the wrapper into `~/.hermes/passive-pat/run.config.json` (`"mode": "read" | "execute"`),
  merging over any existing settings. The plugin honors it; the kickoff restates it.
- **Credentials** are loaded from `<repo>/.env.local` (MODAL tokens, `OPENAI_API_KEY`, etc.) before launch.
- **Overrides** (env vars): `HERMES_BIN`, `PAT_MODEL` (default `gpt-5.5`), `PAT_PROVIDER` (default `openai-codex`),
  `PAT_TRUST` (default `passive_pat`), `PAT_CDP_PORT` (default `9222`), `HERMES_HOME` (default `~/.hermes`),
  `PAT_ENV_FILE`, `PAT_NOTIFY` (set `0` to silence notifications).

## Later: cron (DEFERRED — not built)

The scheduled path is intentionally **not** implemented for V0. When the apply loop is trusted, wire:

- **launchd / cron (local):** the apply loop must stay **local** (Modal cannot drive the residential Chrome).
  A daily `pat apply --go` (W1) + a daily `pat report` (W5) would run via a `launchd` `LaunchAgent` plist (macOS)
  or a user crontab calling this same `pat-run.sh`. Design notes live in `.context/research/scheduling.md`.
- **Modal `Cron` (cloud):** only for cloud-side tasks that do **not** need the local Chrome.

For now: keep it manual. Say the phrase.
