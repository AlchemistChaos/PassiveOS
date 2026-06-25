# Driving Fiverr Reliably via Browser Automation (CDP) for Passive Pat

**Scope:** How to RELIABLY drive **Fiverr** (not Upwork) from the Codex reasoning loop that attaches over **CDP** to a **human-logged-in real Chrome on a residential IP**, using the bundled `agent-browser` CLI. Feeds the Phase-1 build.

**Engine model (confirmed):** Pat does NOT launch its own browser for logged-in actions. The user runs real Chrome with `--remote-debugging-port=9222`; Pat attaches with `agent-browser --auto-connect ...` (auto-discovers running Chrome and reuses its auth/cookies) or `agent-browser connect 9222` / `--cdp 9222`. CDP also accepts a `wss://` URL for remote browser services. This keeps the real cookies, the PerimeterX `_pxvid`/auth tokens, the device fingerprint, and the residential egress IP all intact — which is the single most important anti-detection asset. (Source: `agent-browser` README §"Import auth from your browser", §"Connect via CDP"; `--help`.)

**Confirmed `agent-browser` v0.26.0 verbs used below:** `open`, `snapshot [-i|-u|-c|--json]`, `click`, `fill`, `type`, `select`, `check/uncheck`, `upload <sel> <files...>`, `download <sel> <path>` ("Download file by clicking element"), `screenshot [--full|--annotate]`, `pdf <path>`, `connect <port|url>`, `--cdp`, `--auto-connect`, `get <text|html|attr|value|url|title|count>`, `is <what> <sel>`, `find role|text|label|placeholder|testid`, `wait [@ref|--text|--url|--load|--fn]`, `diff snapshot`, `diff screenshot --baseline`, `tab`.

> **Method / source-quality caveat (read once, applies throughout):** `help.fiverr.com` and `fiverr.com/legal-portal/*` return **HTTP 403 to automated fetchers** — itself direct evidence of Fiverr's anti-bot posture. The facts below were assembled from search-engine-indexed snippets of those authoritative Fiverr pages plus reputable third-party guides and anti-bot vendor writeups. Article URLs are cited so the build team can re-open them in the logged-in browser and screenshot the live DOM, which is the ONLY fully authoritative source. Numbers flagged "verify live" should be re-confirmed against the real DOM, which Fiverr changes frequently.

---

## 1. Gig create / update flow (the primary real commit)

### 1.1 Navigation paths and URL patterns
- **Desktop-web only.** Gigs "can only be created and edited from a desktop device," not the mobile app. Automation must use a desktop viewport/user-agent. ([Creating a Gig](https://help.fiverr.com/hc/en-us/articles/360010451397-Creating-a-Gig); [Managing your Gigs](https://help.fiverr.com/hc/en-us/articles/360011028318-Managing-your-Gigs))
- **Menu path:** top nav → **My Business → Gigs** (older UIs said "Selling → Gigs"; treat the label as text to locate, not hardcode). This opens the Gig management hub. ([Managing your Gigs](https://help.fiverr.com/hc/en-us/articles/360011028318-Managing-your-Gigs))
- **Management page URL:** `fiverr.com/users/{username}/manage_gigs`
- **Create:** click the **"Create a new Gig"** button on that page (the wizard is reached by the button, not a documented deep-link URL — do not hardcode a create URL).
- **Edit (internal, login-only, not shareable):** `fiverr.com/users/{username}/manage_gigs/{gig-slug}/edit`
- **Public gig URL (shareable):** `fiverr.com/{username}/{gig-slug}` — see §1.5.

### 1.2 The wizard, step by step (anchor on tab/button TEXT, not hashed classes)
Tabbed flow: **Overview → Pricing → Description & FAQ → Requirements → Gallery → Publish**, each advanced with a **"Save & Continue"** button. ([Creating a Gig](https://help.fiverr.com/hc/en-us/articles/360010451397-Creating-a-Gig))

**Step 1 — Overview**
- **Gig title** — must start with the **"I will…"** prefix (Fiverr enforces this); **max 80 chars**; card truncates ~60–65 chars, so keep the keyword early.
- **Category + Subcategory** — two **dependent** dropdowns; subcategory list loads only after category is chosen (async).
- **Service type / Gig metadata** — **category-dependent** extra fields (service type / style / format / platform). Not all categories show them.
- **Search tags** — up to **5** tags; ~20 chars each (per-tag char limit is third-party-sourced — **verify live**).

**Step 2 — Pricing / Packages**
- Up to **3 tiers** (Basic / Standard / Premium); a single package is allowed. Each: **name, short description, delivery time, # revisions, price (USD)**, plus category-driven **scope rows** (#words/pages/etc., some fixed-value enforced by Fiverr). ([What are packages](https://help.fiverr.com/hc/en-us/articles/360010559138-What-are-packages); [Standardized Gig packages](https://help.fiverr.com/hc/en-us/articles/4410009235601-Standardized-Gig-packages))
- **Gig Extras / add-ons** — count gated by seller level (New ~2; Level 1 ~4 at ≤$40 — verify live). ([Fiverr levels](https://help.fiverr.com/hc/en-us/articles/360010560118-Understanding-Fiverr-s-freelancer-levels))
- **Milestones** (eligible categories only): Basic ≥ **$100**, each milestone ≥ **$50**, **2–5** milestones. ([Working with Milestones](https://help.fiverr.com/hc/en-us/articles/360010560178-Working-with-Milestones))

**Step 3 — Description & FAQ** — Description **max 1,200 chars**; **FAQ up to 10** Q/A pairs. ([FAQ 10-item limit, Fiverr community](https://community.fiverr.com/public/forum/boards/support-and-troubleshooting-by1/posts/suggestion-please-allow-us-to-add-more-than-10-faq-questions-and-answers-to-a-gig-4lb60ml5ne))

**Step 4 — Requirements** — three types: **free text**, **multiple choice**, **file upload**; each has a **Required/Optional** toggle. Marking required means the order clock won't start until answered. ([Gig requirements](https://help.fiverr.com/hc/en-us/articles/360015751397-Gig-requirements-general-information); [Buyer requirements](https://help.fiverr.com/hc/en-us/articles/360011079098-How-to-effectively-use-buyer-requirements))

**Step 5 — Gallery**
- **Images:** up to **3**, **at least 1 required to publish**; ~**1280×769** rec / **550×370** min; **JPG/PNG**; **≤5 MB** each. ([Guidelines for selecting Gig images](https://help.fiverr.com/hc/en-us/articles/15863342952977-Guidelines-for-selecting-Gig-images))
- **Video:** **1**, ~15–75s, MP4/MOV; preview frame set via **Play → Pause → "Set as preview"**; goes through its own (slow, multi-day) review. ([Adding a video](https://help.fiverr.com/hc/en-us/articles/360010451657-Adding-a-video-to-your-Gig))
- **PDFs/docs:** up to **2**, **preview-only** (buyers can't download).
- Upload via the hidden file `<input>` using `agent-browser upload @eN file.png` (this is the resilient path — avoid drag-drop).

**Step 6 — Publish** — preview step, then **"Publish Gig"**. Publish ≠ live: gig enters automatic review.

### 1.3 Draft vs publish + gig-count limits
- **Drafts exist.** An unpublished gig shows status **"Draft"** and lives on `manage_gigs`. Saving progress without publishing leaves a Draft.
- **Gig statuses to drive a state machine:** Draft, **Pending Approval** (under review), **Requires Modification** (reason shown), **Denied** (reason shown), **Active**, **Paused**. ([Managing your Gigs](https://help.fiverr.com/hc/en-us/articles/360011028318-Managing-your-Gigs))
- **Active-gig slots by level:** New Seller **7**, Level 1 **10**, Level 2 **20**, Top Rated **30**. (Whether drafts count toward the 7 cap is unclear — verify live.) ([Fiverr levels](https://help.fiverr.com/hc/en-us/articles/360010560118-Understanding-Fiverr-s-freelancer-levels))
- **For Pat:** in Read Mode, save **Draft** only. In Execute Mode (and only when run config allows), **Publish** — then poll status until Active or surface the Denied/Requires-Modification reason.

### 1.4 Resilient vs fragile to automate
**Resilient (text-anchorable, stable):** step/tab labels (Overview, Pricing, Description & FAQ, Requirements, Gallery, Publish), button text ("Create a new Gig", "Save & Continue", "Publish Gig"), the "I will…" title rule + 80-char cap, plain text inputs/textareas (title, description, prices, delivery, revisions, FAQ), and the status labels for a state machine.

**Fragile (handle defensively / vision fallback):**
- **Async category → subcategory → metadata/scope/extras cascade** — the entire lower field set re-renders per category. Biggest fragility. Must `wait --load networkidle` + re-`snapshot` after each selection; field set cannot be hardcoded.
- **Gallery widget** — drag-reorder, in-browser crop/positioning modal, and video "Set as preview" are canvas/React interactions. Use `upload` on the file input; **avoid relying on drag-reorder**.
- **Denied/restricted-words validation** — undisclosed blocklist flags contact info, competitor/platform names, guarantee claims ("guaranteed results", "money-back"), external links. Produces inline errors that block publish or get the gig **Denied**. Parse these error states. ([Gig policies](https://help.fiverr.com/hc/en-us/articles/360011421218-Gig-policies); [Gig violations](https://help.fiverr.com/hc/en-us/articles/34551698015761-Gig-violations))
- **Post-publish review** — gigs (and especially videos) sit in **Pending Approval**; significant edits re-trigger review and can hide the gig. Poll; never assume immediate live.
- **Desktop-only + per-level gating** — mobile UA blocks the flow; hitting the slot/extras cap surfaces UI blocks.

### 1.5 Capturing the public Gig URL + before/after screenshots
- **Public URL** = `fiverr.com/{username}/{gig-slug}`. Slug is derived from the **first-publish title** and is **permanent** (later title edits don't change it). ([fiverrpromotion: get your gig URL](https://fiverrpromotion.net/blog/how-to-get-the-url-of-your-fiverr-gig/))
- **Do not** record the `/users/.../manage_gigs/{slug}/edit` URL (login-only, not shareable).
- **Capture pattern:** after Publish, navigate to the public view ("View Gig"), `wait --url` until it resolves to `/{username}/{slug}`, then `get url` (strip query params) and store it.
- **Screenshots:** (1) the final **preview step** before publish (`screenshot --full`); (2) **immediately after** clicking Publish, capture the status banner on `manage_gigs` (Active vs Pending/Denied); (3) after review clears, the live public gig page as proof-of-live. (Matches the fiverr-docs rule: screenshot/log before AND after every external action.)

---

## 2. Custom offer / Brief response flow (the gated 2nd commit)

Primary source: [Creating and managing custom offers](https://help.fiverr.com/hc/en-us/articles/360010559198-Creating-and-managing-custom-offers).

### 2.1 Custom offers
- **Entry point is INSIDE an existing inbox conversation** — there is no standalone offer composer and you cannot open it from the public gig page. Flow: **Inbox → open the buyer's thread → "Create an offer"**. The buyer's on-ramp is **"Request a Quote"** on your gig (opens the thread); you respond with an offer.
- **You cannot open the offer composer with a buyer who has never contacted you** — the button only exists in a real thread. This is the platform-level enforcement of the no-unsolicited rule (§3.4).
- **Composer fields:**
  - Select the **Gig** the offer is tied to (dropdown of active gigs).
  - **Order type:** Single payment / Subscription / Milestones (Milestones = up to ~5 steps — verify live).
  - Optionally select a **package** to pre-fill, or customize.
  - **Description** of the service.
  - **Price:** **$5 – $20,000 USD**.
  - **Delivery time:** **1 – 90 days**.
  - **Revisions:** **0–20 or Unlimited**.
  - **Extra services / add-ons.**
  - **Expiry:** default **7 days**, overridable.
  - Option to **skip Gig Requirements**.
  - Attachments use the same inbox mechanism (≤1 GB/file — verify the attach affordance on the live offer screen).
  - Send with **"Send offer"**.
- **Editing/withdrawing:** you **cannot edit a sent offer** — withdraw (**"Withdraw Offer"**, available until accepted/expired) and create a new one. Offers auto-expire.

### 2.2 Briefs / personalized offers
Primary source: [Personalized offers (Briefs) for freelancers](https://help.fiverr.com/hc/en-us/articles/4415608857745-Personalized-offers-Briefs-for-freelancers).
- **No public board.** Briefs replaced the old "Buyer Requests" board (retired ~2023). You **cannot browse** open briefs or see briefs sent to others.
- **AI-matched briefs arrive in the Inbox as a message** ("It's a match! We think you're a great fit for this brief"). For automation: there is no "Briefs" tab to scrape — read matched briefs as inbox items.
- **Three actions per brief:** **Create an offer** / **Ask questions** / **Not interested**. The offer reuses the custom-offer composer + an intro/response message; Fiverr recommends referencing brief specifics and attaching samples.
- **72-hour window** to ask a question or send an offer before the brief lapses.
- **"Brief and Match Spamming"** is an explicit, **account-disabling** Community-Standards/ToS violation (generic mass responses, off-platform steering). ([Policy Violations Explained](https://help.fiverr.com/hc/en-us/articles/47982844549905-Policy-Violations-Explained); [Community Standards](https://help.fiverr.com/hc/en-us/articles/32242973123985-Our-Community-Standards))

### 2.3 Anti-spam constraint (load-bearing for the plan)
A seller can message a user **only if** that user previously messaged them, is a past customer, or is tied to a **brief/order**. Sending **unsolicited custom offers** to no-prior-contact buyers is a known spam trigger and an account-level violation. **Pat must gate ALL sends to: existing inbound threads, matched briefs, or active orders.** This aligns with the spec's rule: "no unsolicited new-client messages outside Fiverr's brief/inbox/custom-offer flow" (`passive_pat_autonomous_gig_goblin.md` L1071).

---

## 3. Inbox / messages (the chat round-trip)

Primary source: [Using your inbox effectively](https://help.fiverr.com/hc/en-us/articles/37030193818257-Using-your-inbox-effectively) (note: a second live ID `37552118241809` resolves to the same title — verify which renders). Section index: [Inbox & communication](https://help.fiverr.com/hc/en-us/sections/37327961606033-Inbox-communication).

- **Read/reply:** Inbox from main menu → select conversation → reply in composer. Fiverr shows a "first conversation with this user" alert (a safety/spam cue).
- **Composer affordances:** rich-text **text**; **attachments ≤1 GB/file**; **emoji**; **video call** (camera icon, Zoom-based, **freelancer-initiated only**); **Custom Offer** button ("Create an offer", §2.1). **Voice messages are NOT documented** — assume absent until verified live.
- **Downloading a buyer's attachment:** attachments render inline with a click-to-download affordance → `agent-browser download @eN /orders/{id}/inbound/file.ext` (the verb is "Download file by clicking element"; set `--download-path` / `AGENT_BROWSER_DOWNLOAD_PATH`). Files are antivirus-scanned. Lifecycle gotchas: attachments not accessed for **2 years** are auto-archived (download fails first, ~12h restore); permanently deleted after **3 years**.
- **Uploading a deliverable in-thread:** use the attach control → `agent-browser upload @eN /orders/{id}/out/deliverable.zip` (≤1 GB/file). For >1 GB, Fiverr's guidance is to link cloud storage. **But paid work should be delivered through the Order Deliver flow, not just an inbox attachment** (§5).
- **File size / type limits (official, use these — ignore third-party "2 GB/2.5 GB" claims):**
  - **Inbox attachment: 1 GB per file.**
  - **Order delivery "Upload work": 1 GB per file.**
  - **"Upload source files": 5 GB.**
  - Limits are **per file**, not a total-thread cap. Broad accepted types (JPG, PNG, PDF, DOCX, ZIP, MP4, MP3, …). ([File Types](https://help.fiverr.com/hc/en-us/sections/17142290433169-File-Types); [Offering source files](https://www.fiverr.com/support/articles/360011149817-Offering-source-files))

### 3.5 Order delivery flow (basics, for completeness)
From the **order page**, click **"Deliver Now" / "Deliver Your Order"** → **"Upload work"** (≤1 GB/file) and/or **"Upload source files"** (≤5 GB) → **"Describe your delivery details"** → **"Deliver Work"**. (If no file attached, Fiverr asks you to confirm.) Status → **Delivered**; buyer has **3 days** to accept / request revision / extend, else **auto-completes**. ([Order process](https://help.fiverr.com/hc/en-us/articles/360010639617-Managing-your-orders-A-freelancer-s-guide-to-the-Fiverr-order-process); [Order statuses](https://help.fiverr.com/hc/en-us/articles/37332473202065-The-complete-guide-to-your-Fiverr-order-Statuses-and-process)). This maps to the spec's Delivery Safety Rule (only files in the exact order manifest, L1200-1209).

---

## 4. Public scanning (login-free, Modal-eligible)

All four surface types render **without login** (basis of every third-party scraper). This is the only Fiverr work safe to run from Modal cloud workers (no account attached).

### 4.1 Scrapable URL patterns
- **Search:** `https://www.fiverr.com/search/gigs?query=...`
  - Params: `query` (spaces as `+`), `page` (integer, 1-based), plus Fiverr-appended `source` / `ref_ctx_id`, and filters `category_id`, `delivery_time`. Generic filter syntax like `&filter=rating` works. **`sort`/`sort_by`/`ref` encoding is NOT reliably documented** — set the filter/sort in the logged-out UI and copy the resulting URL (Fiverr encodes facets into the query string).
  - Use the spec's 16 search terms (`landing page audit`, `website audit`, `cro audit`, `app testing`, `QA testing`, `data cleanup`, `CSV cleanup`, `SEO audit`, … L1214-1231).
- **Category/subcategory:** `https://www.fiverr.com/categories/{category}/{subcategory}[/...]` (e.g. `/categories/programming-tech/qa-services/software-testing`).
- **Gig page:** `https://www.fiverr.com/{username}/{gig-slug}` — exposes packages, FAQs, description, portfolio, and up to ~5 recent reviews (no paginated review API).
- **Seller profile:** `https://www.fiverr.com/{username}` — seller level, country, response time, account age, rating.
- **Data shape:** Fiverr is Next.js and ships initial state in a `__NEXT_DATA__` JSON blob in the HTML. Scrapers parse that JSON, but it "can change between deployments" — prefer accessibility-tree refs / `eval --stdin` with defensive parsing over hardcoding JSON paths.

### 4.2 Gig-card fields + pagination
- **Extractable per card:** gig id/title/URL, **"Starting at" price (USD)**, seller name, **seller level** (Level 1/2/Top Rated/Pro), seller country, seller rating + review count, **gig star rating + review count**, badges (**Pro**, **Fiverr's Choice**), category/subcategory, thumbnail URL(s). (Maps directly to the spec's Opportunity Extraction Fields, L1233-1251.)
- **Pagination:** **48 gigs/page**, server-rendered via `&page=N` — iterate page numbers directly (no infinite-scroll needed). Practical ceiling ~**500 results / ~10 pages** per query (whether that's a Fiverr hard cap or a tooling default is unconfirmed — don't assume infinite depth).
- **Personalization/A-B:** result **ordering and badge assignment are personalized / geo-dependent / A-B-bucketed** — treat as non-deterministic (two scrapes can differ). No evidence "Starting at" **prices** differ logged-out vs logged-in, but spot-check during the build. (Fiverr publicly runs A/B tests: [Fiverr A/B testing guide](https://blog.fiverr.com/post/the-official-fiverr-a-b-testing-guide).)

### 4.3 Scraping reality
Public pages are scrapeable **in practice** (large vendor ecosystem: Apify actors, Piloterr, ZenRows, Scrapfly, etc.), but **only with residential proxies + a real/automated browser that survives PerimeterX**; naive HTTP scraping has "near-0%" success and gets IP-blocked fast (vendors recommend 3+ second delays). It is also a **policy violation** (§5/§6). For Pat, the safer framing: public scanning is for **demand signals + price anchors + competitor gigs**, run at human pace from Modal with residential egress, treated as best-effort (degrade gracefully to the default track if blocked, per spec L1275).

---

## 5. Anti-bot + account safety

### 5.1 WAF / bot-detection stack
- **Primary: PerimeterX (now HUMAN Security).** Multiple independent anti-bot vendors name Fiverr explicitly as PerimeterX-protected. ([ZenRows](https://www.zenrows.com/blog/perimeterx-bypass); [Scrapfly](https://scrapfly.io/blog/posts/how-to-bypass-perimeterx-human-anti-scraping))
- **Cookies to expect/preserve:** `_px`, `_px2`, `_px3`, `_pxhd`, `_pxvid`. **`_pxvid`** = persistent visitor/device ID (lifetime ~1 year) that links sessions across time — **preserving it via CDP-attach to the real Chrome profile is the key to not looking like a fresh bot**. `_px3` = primary clearance token. ([HUMAN cookie docs](https://docs.perimeterx.com/pxconsole/docs/cookies))
- **Challenge:** the **"Press & Hold to confirm you are human"** CAPTCHA — a telemetry trap measuring mousedown frequency / `requestAnimationFrame` jitter to separate human from bot; hard-block page is the generic "Access to this page has been denied." ([ScrapingBee](https://www.scrapingbee.com/blog/how-to-bypass-perimeterx-anti-bot-system/))
- **Detection signals:** TLS/JA3 fingerprint, header-order analysis, JS/hardware/OS fingerprint, behavioral analysis (pages visited, rate, resource patterns) → a continuously-adjusted trust score. PerimeterX trains **per-site ML baselines**, so Fiverr's "normal user" model is tuned to Fiverr traffic specifically. Cloudflare is reported as an additional/edge layer (single-source). No evidence of Akamai/DataDome.
- **Implication:** a CDP-attached real Chrome (real fingerprint, real cookies, residential IP) is exactly the profile PerimeterX is least likely to challenge. The danger is **behavior**, not the browser.

### 5.2 Login / 2FA / device checks
- **New-device or new-location login triggers a verification code** (email by default; SMS if phone-verified; with 2FA on, an SMS code every new device/location). Code valid **10 minutes**; re-requesting too soon can temp-block. ([Accessing my account](https://help.fiverr.com/hc/en-us/articles/17832447172241-Accessing-my-account); [2FA](https://help.fiverr.com/hc/en-us/articles/360010239658-Password-security-question-and-two-factor-authentication))
- **Implication:** **let the human log in once** in their real Chrome; Pat attaches over CDP and never handles credentials/2FA. Keep the egress IP and device stable so logins don't re-challenge. (Matches spec L968: "log into Fiverr once, then Pat reuses that session.")

### 5.3 What trips a seller flag/ban (cite-backed)
- **Loss of selling eligibility:** prohibited services, **multiple accounts**, **methods to hide identity/location**, or prior fraud. ([Account restrictions](https://help.fiverr.com/hc/en-us/articles/37554957394321-Account-restrictions))
- **Location nuance:** logging in from different places **alone** is fine, BUT "**rapid changes in login locations or frequent use of multiple IP addresses**" and **VPNs** can flag the account. ([Special restrictions](https://help.fiverr.com/hc/en-us/articles/37555021830929-Special-restrictions))
- **Multiple accounts:** one active account (Fiverr fingerprints/links by device+IP); circumvention accounts and all linked accounts get disabled.
- **Automation/bots:** Fiverr "prohibits using any artificial tools and/or automated processes (through software, scripts, bots, or any other means) to send mass messages" and bans artificial engagement. ([Community Standards](https://help.fiverr.com/hc/en-us/articles/32242973123985-Our-Community-Standards))
- **Disable VPN during verification.** ([Personal & business verification](https://help.fiverr.com/hc/en-us/articles/22582440968849-Personal-business-information-verification))
- **Response-rate mechanics matter:** response rate = % of buyers' **first messages** answered within **24h** over a rolling **90 days** — and **spam counts** unless you **mark it spam within 24h**. Low response rate drags level/Success Score. ([Response time and rate](https://help.fiverr.com/hc/en-us/articles/360011451678-Everything-you-need-to-know-about-response-time-and-rate))

### 5.4 ToS stance on automation/scraping (honest)
- Fiverr's **Community Standards** (incorporated into the ToS) explicitly prohibit "any attempts to access the platform through unauthorized methods, … **scrape data from the platform**, or undermine the security and integrity of our marketplace" — the phrase "scrape data from the platform" is **verbatim**. Fiverr "reserves the right to permanently suspend" violators. ([Community Standards](https://help.fiverr.com/hc/en-us/articles/32242973123985-Our-Community-Standards))
- The formal ToS lives at [fiverr.com/legal-portal/legal-terms/terms-of-service](https://www.fiverr.com/legal-portal/legal-terms/terms-of-service) (403 to fetchers; the exact "robot/spider/scraper" sentence couldn't be retrieved verbatim, but the scraping/automation/multi-account prohibition is unambiguous via the incorporated Community Standards).
- **Bottom line: automation and scraping are prohibited.** Honest risk picture:
  - **Public scraping logged-out:** technically doable but a policy violation; realistic enforcement is *technical* (PerimeterX challenge + IP block), not legal — no account to ban. Mitigate with residential proxies + real browser + slow rates.
  - **Automating the logged-in seller account: HIGH risk — the account IS the asset and the thing Fiverr can permanently destroy.** A residential IP + persistent human-logged-in session (stable `_pxvid`/auth, stable geo, human pacing) **reduces but does not eliminate** detection; Fiverr runs per-site behavioral ML, links accounts by device/IP, and flags rapid IP/geo churn, VPNs, and bot-like messaging. **Treat the account as expendable, never run linked accounts, keep IP+fingerprint stable, and keep a human in the loop on external sends.**

### 5.5 Human-paced playbook (dwell, jitter, caps)
- **Attach, don't launch:** `--auto-connect` / `--cdp 9222` to the human's real Chrome; never spin a fresh headless profile for logged-in work.
- **Dwell + jitter:** between actions wait on *page conditions* (`wait --text`, `wait --url`, `wait --load networkidle`) plus randomized human dwell (e.g. 1.5–6s, varied). Avoid bare fixed waits/machine cadence.
- **Pacing caps (from spec L1066-1071):** ≤ **5 custom offers/run**, min fit 75 / max risk 35 / min price $15; respond to inbox within 24h; never message non-contacts.
- **Session caps:** a handful of gig edits/offers per session, spread across the day; no overnight burst loops. One account only.
- **Reuse cookies/state:** persist via the real profile (or `state save`/`--session-name`) so `_pxvid`/auth survive across runs; don't clear cookies.
- **Mark spam within 24h** to protect response rate; reply only inside allowed flows.
- **Hard stops** (spec L1021-1029): no fake identity, no guarantees, no off-platform steering, no mass spam.

---

## 6. Resilient selector strategy + first-class pause/failure states

Fiverr is React with hashed/rotating class names and a Next.js JSON payload — **never anchor on CSS classes or generated IDs.**

**Selector priority (most → least durable), all native to `agent-browser`:**
1. **Accessibility-tree refs** — `snapshot -i` then act on `@eN`. ~200-400 tokens, role+text based. Refs go **stale on any page change** → **re-snapshot after every navigation/click/async re-render** (the cascading category dropdowns make this mandatory).
2. **Semantic text/role locators** (no prior snapshot needed): `find role button click --name "Publish Gig"`, `find text "Create a new Gig" click`, `find label "Delivery time" fill "3"`, `find placeholder "..."`. Best for stable Fiverr button/label text.
3. **Raw CSS** — fallback only, for stable structural anchors.
4. **Vision fallback** — `screenshot --annotate` overlays numbered `[N]` labels that map to `@eN` refs, for icon-only buttons, the gallery crop modal, the video "Set as preview" frame, and canvas/drag widgets the a11y tree can't express. Feed to the multimodal model, act on the matching ref.

**Change detection:** `diff snapshot` (current vs last a11y tree) and `diff screenshot --baseline` to detect re-renders, validation errors appearing, or layout shifts before acting on stale refs.

**First-class pause/failure states (map to spec statuses `needs_login`, `blocked`, `failed`, L1100):**
- **`needs_login`** — detect by `get url` matching `**/login**`, or `is visible` on a login form / "Sign in" text, or absence of the seller-nav element. Pause, surface to the user (they log in in the real Chrome), resume.
- **`captcha`** — detect "Press & Hold" / "Access to this page has been denied" text, `_px`-challenge markers, or a sudden a11y tree with no app content. **Never attempt to solve** — pause, back off (cool-down), notify the human; resume only after the human clears it. (Solving = exactly the bot signal PerimeterX hunts.)
- **`selector_failed`** — a `find`/ref action throws or `wait @ref` times out. Recovery ladder: re-`snapshot` → retry → `find` by text/role → `--annotate` vision pass → if still failing, mark `selector_failed`, screenshot, and pause for human/replan rather than blind-clicking.
- **`blocked_external_action`** — Execute Mode disabled, run-config cap hit (≤5 offers), denied-words validation error, or content fails a hard-law check → stop the send, log the event, keep the draft.
- **Post-publish review states** — surface **Pending Approval / Requires Modification / Denied** (with the reason text) rather than reporting "published" on click.

**Every action emits an event** (spec L1105-1116): `opened_fiverr_search`, `opened_fiverr_brief`, `opened_fiverr_inbox_thread`, `created_fiverr_gig_draft`, `published_fiverr_gig`, `drafted_custom_offer`, `sent_custom_offer`, `blocked_external_action`, plus a before/after screenshot.

---

## 7. Fiverr vs Upwork deltas for the plan

| Dimension | **Fiverr** (this build) | **Upwork** (prior research, for contrast) |
|---|---|---|
| Core seller motion | **Gigs** (storefront) + matched **Briefs** + **custom offers** in inbox | Open **job proposals** (Connects) + **Project Catalog** |
| Primary "commit" to automate | **Create/update a Gig** (draft → publish) | Submit a proposal (costs variable Connects) |
| Open job board to scrape? | **No.** Briefs are AI-matched, arrive in inbox, 72h window, not browsable | Yes — public/listed job feed (but bot access prohibited) |
| Cost to apply | None (offers are free) | **Connects** (variable, burnable, boost auctions) |
| Outreach rule | **Cannot message non-contacts**; offers only inside existing thread/brief/order | Proposals are the sanctioned outbound; still anti-spam |
| Official API | **None** for third-party automation | **Yes**, but gated + "not for commercial use" |
| Anti-bot WAF | **PerimeterX/HUMAN** ("Press & Hold"), + Cloudflare edge | Cloudflare + own T&S; explicitly bans extensions/RPA/scrapers |
| Login friction | Email/SMS code on new device/location; VPN flags | Identity verification; device/session checks |
| Public scrape (logged-out) | Search/category/gig/profile pages render w/o login; 48/page; PerimeterX-gated | More aggressively gated; bot page-automation explicitly barred |
| File limits | Inbox/delivery **1 GB**/file; source files **5 GB** | Differs; not the focus here |
| Pkg structure | Basic/Standard/Premium maps 1:1 to Pat tiers | Project Catalog tiers/add-ons |
| Ban triggers | Multi-account, VPN/IP churn, bots/mass-msg, scraping | Bots/automation, account sharing, non-circumvention |
| ToS on automation | **Prohibited** ("scrape data from the platform", no bots/scripts) | **Prohibited** (no exceptions for page-automation tools) |
| Net posture for Pat | Gigs + scoped offers, human-in-loop sends, CDP-attach to real Chrome, residential IP | De-prioritize; proposal automation is the worst-fit, most terms-sensitive surface |

**Plan takeaway:** Fiverr is the better Phase-1 wedge because the primary commit (publish a Gig) is a *self-service storefront edit* on login-free-readable pages, and the outbound surface (offers) is structurally fenced to existing conversations/briefs — so Pat physically *cannot* spray strangers. Upwork's proposal economics (Connects, boost auctions) and explicit RPA ban make it the wrong first target.

---

## Source index
**Fiverr Help Center / policy** (re-open in logged-in browser to screenshot live DOM):
Creating a Gig `360010451397` · Managing your Gigs `360011028318` · What are packages `360010559138` · Standardized Gig packages `4410009235601` · Working with Milestones `360010560178` · Gig images `15863342952977` · Adding a video `360010451657` · Gig requirements `360015751397` · Buyer requirements `360011079098` · Gig policies `360011421218` · Gig violations `34551698015761` · Freelancer levels `360010560118` · Creating/managing custom offers `360010559198` · Personalized offers (Briefs) `4415608857745` · Using your inbox `37030193818257` / `37552118241809` · Inbox & communication section `37327961606033` · File Types section `17142290433169` · Offering source files `360011149817` · Order process `360010639617` · Order statuses `37332473202065` · Avoiding spam `360010978898` · Policy Violations Explained `47982844549905` · Community Standards `32242973123985` · Account restrictions `37554957394321` · Special restrictions `37555021830929` · How we enforce policies `22569899568913` · Response time and rate `360011451678` · Accessing my account `17832447172241` · Password/security/2FA `360010239658` · Phone verification `360010140357` · Personal & business verification `22582440968849`. ToS: `fiverr.com/legal-portal/legal-terms/terms-of-service`. A/B testing: `blog.fiverr.com/post/the-official-fiverr-a-b-testing-guide`.

**Anti-bot / scraping (third-party):** zenrows.com/blog/perimeterx-bypass · scrapfly.io/blog/posts/how-to-bypass-perimeterx-human-anti-scraping · scrapingbee.com/blog/how-to-bypass-perimeterx-anti-bot-system · docs.perimeterx.com/pxconsole/docs/cookies · dev.to/agenthustler/how-to-scrape-fiverr-in-2026-… · docs.piloterr.com/fiverr-search · apify.com/automation-lab/fiverr-scraper.

**Build sources (local):** `agent-browser` README + `--help` (v0.26.0) at `/Users/chaosalchemist/.hermes/hermes-agent/node_modules/agent-browser`; spec `passive_pat_autonomous_gig_goblin.md`; prior research `marketplaces.md`, `risks-positioning.md`; fiverr-docs skill.

> **Re-verify-live before Phase-1 ship:** top-nav label, per-tag char limit, whether drafts count toward the 7-gig cap, video size cap, milestone step max, the exact `search/gigs` sort/filter param encoding, and current inbox-article ID — all change frequently and are only authoritative in the live logged-in DOM.
