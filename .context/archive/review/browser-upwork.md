# Lane Review: Browser Automation & Upwork (Re-Scoped Build)

**Reviewer lane:** Browser automation & Upwork — the highest technical risk in the build.
**Scope:** Adversarial review of `passive_pat_autonomous_gig_goblin.md` against the LOCKED GOAL (CLI-resident autonomous operator, Codex CLI = brain, REAL Upwork actions first, chat+file round-trip via a self-thread harness, full-auto Execute Mode bounded only by run config, with a Read Mode for rehearsal).
**Evidence base:** the spec; `.context/research/mvp-autonomous-pat-implementation/{brief,cto-implementation-risks}.md`; `.context/research/autonomous-gig-agent/{marketplaces,risks-positioning}.md`; live inspection of `/Users/chaosalchemist/Github/hermes-agent` browser tooling; `codex-cli 0.142.2` at `/opt/homebrew/bin/codex`.

> Plugin question (Pat-as-Hermes-plugin) is explicitly out of scope here; a separate agent owns it. I inspected Hermes only for reusable browser/scraping primitives.

---

## Headline verdict

The spec's browser layer is written for the WRONG architecture for the locked goal. It assumes a Next.js product that calls `Playwright.launchPersistentContext` against a fresh-fingerprint Chromium (spec L871, L1348). On a **real, logged-in Upwork account in 2026 that is the single fastest way to get challenged, rate-limited, device-locked, or banned.** The reliable design is the opposite: a **real human-logged-in Chrome launched with `--remote-debugging-port`, driven over CDP** at human pace. This is also — and this is the load-bearing discovery of this review — **the only path that can satisfy the done-check's file download + upload requirement**, because Hermes' browser abstraction has no file-I/O tool and the raw-CDP escape hatch is gated to exactly the connect-over-CDP path.

Everything else in the Upwork lane (scan, score, extract, proposal form, messages) is feasible if and only if that architectural pivot is made and the run is paced and bounded like a careful human, not a scraper.

---

## The one finding that reframes the whole lane: there is NO file-I/O primitive

The done-check demands "one full chat round-trip including a REAL file download + REAL deliverable upload." This is the part of the build most likely to silently not exist until the last day. Evidence from Hermes (`/Users/chaosalchemist/Github/hermes-agent`):

- The complete browser tool surface is: `browser_navigate`, `browser_snapshot`, `browser_click`, `browser_type`, `browser_scroll`, `browser_back`, `browser_press`, `browser_get_images`, `browser_vision`, `browser_console`, `browser_screenshots`, `browser_recordings`, `browser_engine` (`tools/browser_tool.py`, tool defs at L1601-3996). **There is no upload, no download, no file-chooser, no `setInputFiles` tool anywhere** (grep across `tools/`, `run_agent.py`, `cli.py` returns only Daytona-sandbox and security-updater file ops — nothing browser-facing).
- `browser_dialog` (`tools/browser_dialog_tool.py`) is **response-only for native JS dialogs** (alert/confirm/prompt/beforeunload). It cannot drive an `<input type=file>` chooser.
- The only escape hatch is `browser_cdp` (`tools/browser_cdp_tool.py`, L428-557): raw CDP, `params` is free-form (`additionalProperties: True`), any method reachable. **But its availability check (`_browser_cdp_check`, L525-552) gates it to a reachable CDP endpoint — i.e. `/browser connect` set `BROWSER_CDP_URL`, or `browser.cdp_url` in config.** The docstring is explicit (L436-438): "Not currently wired up for cloud backends (Browserbase…). Camofox is REST-only and will never support CDP." Default local agent-browser also hides Playwright's CDP port (L532-535).

**Implication:** Camoufox (the anti-detect Firefox, `tools/browser_camofox.py`), Browserbase cloud, and default agent-browser **cannot do the file round-trip at all** through Hermes. File upload/download is reachable **only** when you attach to a real local Chrome over CDP. That single constraint forces the architecture below — and conveniently, that architecture is also the most detection-resistant for a logged-in Upwork account. The constraint and the right answer point the same way.

---

## Recommended reliable architecture (replaces spec L868-885, L1347-1355)

**"Human logs in once; Pat drives the human's browser over CDP."**

1. **One real desktop Chrome** (the user's real machine, real residential IP, real fingerprint) launched once with a dedicated persistent profile:
   ```bash
   /Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
     --remote-debugging-port=9222 \
     --user-data-dir="$HOME/.passive-pat/chrome-profile" \
     --no-first-run --no-default-browser-check
   ```
   The **human** navigates to Upwork and logs in **by hand** — solving Cloudflare/PerimeterX press-and-hold, email device-authorization codes, and 2FA manually. Cookies/session persist in `--user-data-dir` across restarts. This is the spec's "log in once, reuse the session" intent (L871, L1306) implemented the reliable way.
2. **Hermes attaches over CDP**: `/browser connect` → sets `BROWSER_CDP_URL=http://localhost:9222`. Pat now drives navigation, snapshot extraction, scoring, and form-fill via the resilient ref model — and `browser_cdp` becomes available for file ops.
3. **A thin Playwright `connectOverCDP('http://localhost:9222')` helper** (Node or Python, ~60 lines) runs the file-specific steps that raw CDP makes fiddly:
   - **Upload:** `page.locator('input[type=file]').setInputFiles('/abs/path/deliverable.pdf')` (or `page.expect_file_chooser()` for click-triggered choosers).
   - **Download:** `with page.expect_download() as dl: <click attachment>` → `dl.value.save_as('/abs/path')`.
   Playwright multiplexes cleanly over the same CDP endpoint that Hermes is attached to; both see the same logged-in session. This avoids hand-rolling `DOM.getDocument`→`DOM.querySelector`→`DOM.setFileInputFiles` (node-id resolution) and `Browser.setDownloadBehavior`+filesystem-polling through stateless `browser_cdp` calls (each `browser_cdp` call is independent — events don't persist between calls, L464-467).

Why this beats the three alternatives for a **logged-in** Upwork account:
- **Browserbase cloud** (Hermes' default per `.env.example`: "Browser automation requires Browserbase cloud service"): wrong IP/geo/device → Upwork emails a device-auth code and may lock the account on a "new device from a new country" signal. Also no `browser_cdp` → no file I/O. **Reject for the logged-in surface.**
- **Camoufox anti-detect Firefox** (`CAMOFOX_URL`, profile-scoped persistence via `tools/browser_camofox_state.py`): excellent fingerprint spoofing, but **REST-only → no file I/O**, and a synthetic fingerprint on an account whose history was built on a real browser is itself an anomaly. Useful for **anonymous, logged-out demand scanning** (see below), not for the authenticated account.
- **Playwright `launchPersistentContext` with bundled Chromium** (what the spec literally says, L1348): a fresh automation-controlled Chromium with `navigator.webdriver`, CDP-automation flags, and a cold fingerprint is the textbook bot signature. Highest detection risk on the login wall.

**Optional split:** logged-out demand scanning (public job search pages) can run through Camoufox for fingerprint isolation; the authenticated account work runs through connect-over-CDP. Keep them as two distinct browser contexts so a scan never touches the real session cookies.

---

## KEEP (works as-is under the re-scope)

- **Persistent logged-in profile, log in once, reuse** (L871, L1306) — correct instinct; implement via `--user-data-dir` + connect-over-CDP rather than `launchPersistentContext`.
- **Resilient text-first selectors** (L1353). Hermes already implements exactly this: the accessibility-snapshot + ref model (`browser_snapshot` → click/type by `@e5`-style ref, `browser_tool.py` L1630-1660). Refs are derived from role/label, not hashed CSS classes — the right answer for Upwork's obfuscated React DOM. **Use Hermes' snapshot model; do not write CSS selectors.**
- **Read Mode vs Execute Mode split** (L887-917) — keep verbatim; it maps cleanly to "rehearse vs commit" and is the right safety primitive for full-auto.
- **Screenshots before AND after every external action** (L1378), append-only external-action event log with typed events (L1106-1118), store raw HTML + screenshot per card (L1180, L1354). This IS the done-check's "logged proof." Keep all of it; it's load-bearing.
- **Run-config bounds**: max proposals/run, fit ≥ 75, risk ≤ 35, min budget, forbidden categories (L953-960). Keep as the autonomy fence.
- **Default-to-Track-1 / pause on login/captcha** (L1204, L1420 failure events: `login required`, `captcha`, `selector failed`, `platform blocked action`). Keep — these are the right failure states.
- **Opportunity extraction field set** (L1162-1181) — good schema for a scored card; keep.

## CUT (dead weight under the re-scope)

- **Next.js dashboard / storefront / cockpit / SSE feed / shadcn / Recharts** (L635-643, L743-802, L1320-1346, L688-704). The deliverable runs in *this CLI session*. The "dashboard" is the CLI transcript + the append-only event log (JSONL) + the artifacts dir. All UI build time is pure distraction from the done-check. **Cut entirely.**
- **`launchPersistentContext` as the browser entry point** (L1348) — replaced by connect-over-CDP (above).
- **Fiverr (all of it) for V0** (gig flow L1058-1090, Fiverr search terms L1123-1141, custom offers). Locked goal: "Fiverr is a later add." Every Fiverr selector/flow is dead weight now. **Cut from the first run.**
- **Mock connectors `mock_upwork`/`mock_fiverr`** (L722-724) and the "do not depend on live Upwork/Fiverr" principle (L622). This directly **contradicts** the two-task plan (L850-851) and the locked goal. The re-scope resolves it: real Upwork is required, so the mock-Upwork connector is dead. Keep mock connectors only for channels not in the done-check (X/LinkedIn/Reddit/Gumroad).
- **Simulated/seeded paid order + `pat_ledger` mock checkout** (L713-716, L1316, L1363) as a *proof* mechanism — the done-check is satisfied by real external artifacts (proposal/listing URL + chat round-trip), not by a simulated order. The ledger can stay as a thin cost log; the fake-order theater should not consume build time.
- **40-opportunity-card target** (L1307). 40 cards across 16+ Upwork search terms (L1142-1160) at human pace = ~50-100 authenticated page loads in one session = a strong velocity/scraping signal on the exact account you cannot afford to lose. **Cut to N ≈ 10-20** from 3-5 terms. (See risk table.)

## CHANGE (with why)

| # | Change | Why |
|---|--------|-----|
| 1 | Browser entry: `launchPersistentContext` → **connect-over-CDP to a human-logged-in Chrome** + Playwright `connectOverCDP` file helper | Only path that survives the 2026 Upwork login wall AND the only path with file upload/download (the no-file-I/O finding above). |
| 2 | Done-check "REAL proposal **or** listing": make the **Upwork Project Catalog listing create/update the primary satisfier**; treat a real job *proposal* as the higher-risk optional path | Research (`marketplaces.md` L50-53): seller surfaces (Project Catalog) are far better tolerated than open-job proposal automation; proposals burn paid Connects (L99) and auto-submitting is named a "high-risk use" (`risks-positioning.md` L167). A listing edit is an owned-surface action — cheaper, lower spam/ban signal, still a real external commit with a public URL. |
| 3 | "Auto-solve CAPTCHA" (implied by Hermes' Browserbase "auto CAPTCHA solving", `.env.example`) → **never auto-solve on Upwork; PAUSE for human** | Auto-solving is itself a bot signal and a ToS breach. The headed real browser lets the human solve in-loop. Encode `captcha_encountered` → halt + screenshot + await human. |
| 4 | Scan scope: 16 terms / 40 cards → **3-5 terms / 10-20 cards, one sequential tab, paced** | Velocity is the dominant ban signal on the authenticated account. |
| 5 | Add explicit file-I/O actions to the action enum (L1333) and event types (L1106-1118): `cdp_attached`, `file_downloaded`, `file_uploaded`, `captcha_encountered`, `device_auth_required` | The current enum has no file or detection events — they cannot be proven or paused-on if they can't be logged. |
| 6 | Fulfilment ("imagine we won this job", spec L1399-1406) stays Playwright/Hermes screenshot-based, but runs in a **separate clean browser context**, never the authenticated Upwork session | Pointing the audit crawler at arbitrary client URLs from inside the logged-in Upwork profile mixes session state and risks leaking the Upwork session to third-party sites. |

---

## Reliable Upwork playbook (concrete, 2026)

**Pre-req (human, once):** real verified Upwork account with Connects balance and — if proposals are in scope — Project Catalog eligibility confirmed; Chrome launched with `--remote-debugging-port=9222 --user-data-dir`; logged in by hand; `/browser connect` attached.

1. **Scan / search.** Navigate `https://www.upwork.com/nx/search/jobs/?q=<term>&sort=recency` for 3-5 terms (subset of L1142-1160). After each navigation: dwell 3-6 s for hydration, then `browser_snapshot`. Scroll incrementally (`browser_scroll`) to lazy-load cards, pausing 1-3 s between scrolls.
2. **Extract job cards** from the snapshot's role/label tree (title, posted-time, budget/hourly, proposals count, payment-verified badge, client spend, location, skills). Save full-page `browser_screenshots` + a trimmed HTML/snapshot artifact per card (L1180). Normalize into the extraction schema (L1162-1181).
3. **Open detail page** only for cards that pass a cheap pre-filter (track match, budget ≥ min). Re-snapshot; extract description, Connects-required, screening questions, client history. Cap detail opens (e.g. ≤ 8/run).
4. **Score** (L1182-1202) → reject if fit < 75 or risk > 35, or if it needs calls/credentials/regulated advice/sensitive systems (L934). Log `classified_job` / `rejected_job`.
5. **Draft proposal** (Codex brain) into the fixed package shape (L942-951). In **Read Mode** stop here (draft + screenshot only). In **Execute Mode**, proceed only within run caps.
6. **Fill + submit proposal form** by ref: click cover-letter textarea ref → `browser_type` the letter with per-char delay; set bid/milestone; answer screening questions; attach a sample via the Playwright `setInputFiles` helper if a field exists. **Idempotency guard:** before clicking submit, snapshot for an "already applied" / existing-proposal marker to avoid double-spending Connects. Screenshot before submit, click submit, screenshot after, capture the resulting proposal URL + Connects spent. Log `filled_form` → `submitted_proposal`.
7. **Project Catalog (preferred done-check path).** `Find Work → Your services` → create/update a service (title, tiers, requirements, FAQ, delivery time, sample image/PDF via `setInputFiles`). Save-draft in Read Mode; submit-for-review in Execute Mode. Capture public/edit URL + before/after screenshots. Log `created_project_catalog_draft` / `submitted_project_catalog`.

**Messages inbox (read/reply):** `https://www.upwork.com/ab/messages/` → snapshot the room list, open a thread, snapshot the message column, read latest buyer message, click the reply box ref, `browser_type` reply (human cadence), screenshot, send. Log each step.

**File round-trip (the hard part):**
- **Download** an attachment: hand off to the Playwright helper — `with page.expect_download() as dl: await attachment_locator.click()` → `dl.value.save_as(artifacts/inbound/<name>)`. (Fallback: `Network.getAllCookies` via `browser_cdp`, then fetch the authenticated attachment URL with those cookies.) Log `file_downloaded` + path + bytes.
- **Upload** a deliverable: helper does `message_input_file_locator.setInputFiles(artifacts/outbound/deliverable.pdf)` (or `expect_file_chooser` if a button opens an OS dialog), confirm the attachment chip renders in the snapshot, send. Screenshot the sent message with attachment. Log `file_uploaded`.

---

## Confronting the defenses (Cloudflare / PerimeterX / captcha / login / 2FA / detection)

- **Cloudflare + PerimeterX/HUMAN press-and-hold:** Upwork fronts login and some search/proposal flows with these. The connect-over-CDP-to-real-browser design sidesteps the *automation* fingerprint that triggers them most. When a challenge still appears mid-run, **detect it** (interstitial markers / title / known DOM) → `captcha_encountered` event → **pause and await human** in the headed browser. Never script the press-and-hold, never call an auto-solver. Backoff hard; do not retry-hammer (retrying a challenge is itself a signal).
- **Login wall:** never automated. Human-only, once, in the headed profile. Session persists in `--user-data-dir`.
- **Device authorization email / 2FA:** Upwork frequently emails a one-time device code or prompts TOTP on new device/IP. Because login is human in the real browser on the real IP, this fires rarely and the human handles it. (If it fires mid-automation, that's a `device_auth_required` halt.)
- **Selector brittleness:** Upwork ships hashed class names and frequent A/B DOM. CSS selectors rot within weeks. **Mitigation is already in Hermes:** snapshot + role/label ref model, with `browser_vision`/`browser_screenshots` as a visual fallback when the text snapshot misses an element. Re-snapshot after every DOM mutation (refs invalidate); never cache a ref across an action.
- **Detection / behavioral:** the literal policy (research `marketplaces.md` L28-32, L96) bans bots, extensions, macros/RPA, page monitors, scrapers — "no exceptions." You are operating against this by design per the locked goal; the only defense is to **look like one careful human**: human-logged-in real browser, residential IP, human-paced single-tab sequential actions, low daily volume, run caps. Treat the account as burnable and isolate it (dedicated profile, no other logins in it).

---

## Self-thread harness (proving chat + file loop without a live buyer)

Three layers, in order of build cost vs. fidelity. **Build Layer A first (it is the deterministic proof); add B; treat C as gold-standard-if-available.**

- **Layer A — local high-fidelity Upwork-thread fixture (deterministic, always-green).** A tiny local server (Express/static) serving a page whose DOM mirrors a real Upwork message room captured via `browser_snapshot` from the user's actual inbox: a message list, a contenteditable/textarea reply box, a real `<input type=file>`, and real downloadable attachment links (served with `Content-Disposition: attachment`). The **exact same automation code path** runs against it: `browser_navigate` → `browser_snapshot` → read last message → `browser_type` reply → Playwright `setInputFiles` upload → `expect_download` on the attachment. This proves the round-trip code (read, reply, download, upload) end-to-end with zero Upwork risk and is safe to run in CI. It satisfies the locked goal's "thread/fixture the user controls."
- **Layer B — live-DOM selector validation (Read Mode, real Upwork).** Point the *reader* at one real existing Upwork thread the user already has and run snapshot-only extraction (no send, no file ops). Confirms the fixture's selectors/role-tree still match live Upwork DOM. Cheap insurance against the fixture drifting from reality.
- **Layer C — two-account real round-trip (gold standard, optional).** A second real Upwork **client** account the user owns sends a Direct Message / small Project-Catalog order to the freelancer account, including a file; Pat replies and uploads in-thread on the real platform. Highest fidelity, but: (a) two accounts per person is ToS-sensitive (must be genuinely separate verified identities — flag to human), (b) costs and friction. Only if the human already has a clean client account.

**Done-check mapping:** N scored opportunities + ≥1 real proposal/listing come from the live authenticated run (listing preferred); the chat+file round-trip is proven by **Layer A** (deterministic) and corroborated by **Layer B** (selectors match live DOM). Layer C is the optional cherry.

---

## Concrete config

**Connect-over-CDP (primary):**
```
Chrome: --remote-debugging-port=9222 --user-data-dir=~/.passive-pat/chrome-profile --no-first-run
Hermes: /browser connect  → BROWSER_CDP_URL=http://localhost:9222   (unlocks browser_cdp)
File helper: playwright.chromium.connect_over_cdp("http://localhost:9222")
```
**Pacing (human envelope):** post-navigation dwell 3-6 s; inter-action jitter 0.8-3.0 s; typing per-char delay 40-120 ms (`type`, never instant `fill`) for cover letters/messages; scroll step + 1-3 s pause; one tab, strictly sequential; ≤ ~1 page load / 3-8 s; hard caps: ≤ 8 job-detail opens, ≤ 1-2 proposals (spec allows 5, L954 — start lower), ≤ 1 listing edit per run.

**Retries/resilience:** selector miss → re-`browser_snapshot` (refs are stale after any DOM change) up to 3× with exponential backoff (1s/2s/4s); still missing → `browser_vision` to locate visually; challenge/interstitial detected → **halt**, do not retry; submit actions guarded by an idempotency snapshot ("already applied"/"draft exists") to prevent double Connects spend.

**Artifacts (the proof):** append-only `events.jsonl` with the spec's typed events (L1106-1118) **plus** `cdp_attached`, `file_downloaded`, `file_uploaded`, `captcha_encountered`, `device_auth_required`; full-page screenshot before+after every external commit (L1378); per-card HTML/snapshot + screenshot; inbound files in `artifacts/inbound/`, deliverables in `artifacts/outbound/`; final run summary listing the proposal/listing public URL + the file paths exchanged.

**Codex brain (confirmed available):** `codex exec` runs non-interactively; `--json` (JSONL events), `--output-schema <FILE>` (constrain the final response to a JSON Schema — use for scored-card and proposal-package shapes), `-o/--output-last-message`, `resume`/`--last` (session continuity across the loop), `-s/--sandbox` and `--dangerously-bypass-approvals-and-sandbox` for full-auto. This is sufficient to drive Codex as the tool-calling reasoning engine; the loop shells `codex exec` per decision and parses `--json`.

---

## Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| **Account ban / suspension.** Upwork policy explicitly bans bots/automation/scraping with "no exceptions" (`marketplaces.md` L28-32, L96); any detected automation can lose the account, its Connects, history, and the 2-yr non-circumvention-bound contacts (`risks-positioning.md` L67). The locked goal accepts this risk by design. | **critical** | Use a **dedicated, burnable** Upwork account isolated in its own profile; human-logged-in real browser on residential IP; human-paced single-tab; hard run caps; prefer owned-surface actions (Project Catalog edit) over proposal spraying; pause-on-challenge; never auto-solve captcha. Accept residual risk explicitly with the human (open question). |
| **File round-trip doesn't exist in the tool stack** until built. No upload/download/file-chooser tool in Hermes; only reachable via connect-over-CDP. If the team builds on Camoufox/Browserbase, the done-check is **unreachable**. | **critical** | Commit to connect-over-CDP from day one; build the Playwright `setInputFiles`/`expect_download` helper and prove it on **Layer A fixture** in week one, before any Upwork polish. |
| **Login/captcha/2FA blocks the run** mid-flight. | **high** | Detect-and-halt with typed events + screenshot; human resolves in the headed browser; session persists so it's a once-per-device cost, not per-run. |
| **Selector rot** on Upwork's hashed/A-B React DOM breaks scan/submit. | **high** | Role/label snapshot refs (not CSS) + vision fallback + re-snapshot-on-change; Layer B keeps the fixture honest against live DOM. |
| **Double-spend of Connects / duplicate proposal** from a retry or a stale ref. | **med** | Idempotency snapshot before every submit; Connects-balance check; per-run submit cap = 1-2. |
| **Proposal/listing rejected or account ineligible** (new accounts may lack Project Catalog; proposals need Connects + a credible profile; an AI cover letter on a zero-history account is low-trust). | **med** | Human confirms account state + eligibility + Connects before the run; prefer listing edit; keep proposal copy specific and human-reviewed in Read Mode first. |
| **Mixing the authenticated session with fulfilment crawling** leaks the Upwork session to third-party sites. | **med** | Run "imagine we won this job" fulfilment in a separate clean browser context; never the logged-in profile. |
| **Cloud/IP geo mismatch** (if Browserbase is used for the account) triggers device-auth/lock. | **high** | Do not use cloud for the authenticated account; cloud/Camoufox only for logged-out demand scanning, isolated context. |

---

## Open questions (only the human can answer)

1. **Account state & disposability:** Is there a real, verified Upwork account with Connects and Project Catalog eligibility ready? Is it acceptable that this account may be flagged/banned (treat as burnable), given the policy explicitly forbids this automation?
2. **Done-check satisfier:** Does "≥1 REAL proposal/listing submitted" accept a **Project Catalog listing create/submit** (lower risk, recommended), or must it be a job **proposal** that burns Connects?
3. **Self-thread layer:** Is a local high-fidelity fixture (Layer A) acceptable as the file-round-trip proof, or do you require the two-real-account round-trip (Layer C)? If C, do you already control a separate, legitimately-verified Upwork **client** account?
4. **`N` for "≥ N scored opportunities":** confirm the threshold. Recommend N = 10-20 (not the spec's 40) to keep scan velocity below detection thresholds.
5. **Captcha/2FA SLA:** is a human reliably available to solve challenges in-loop during a run, or must the run be fully unattended (which makes a mid-run challenge a hard stop)?
6. **Connects budget:** exact Connects/$ cap per run for proposals, if proposals are in scope at all for the first proof.
7. **Machine for the headed browser:** does the CLI session run on the same machine as the real Chrome (required for connect-over-CDP + local file paths), or remote (which breaks the file-path assumptions)?
