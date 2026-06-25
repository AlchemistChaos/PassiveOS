# Question

What is the fastest free/open-source architecture and tool stack for a Passive Pat MVP that feels like a fully autonomous internet-business operator: agent loop, local storage, UI, job runner, report generation, mocks/sandbox integrations, no auth, no per-action approval gates, dollars.

# Lane

cto-architecture

# CTO / user stance

I would not build this MVP as a broad integration platform. I would build it as a believable autonomous operating theatre around one business loop: `Landing Page Roast` from demand signal to offer, checkout mock, content, fulfillment, metric update, pivot, and board report.

The MVP should prove the product fantasy: Pat starts with a mission and budget, chooses a move, acts repeatedly, records business state, changes strategy, and produces deliverables without waiting for the user. The fastest architecture is a single local web app with a durable event log and a background worker. Real integrations should be simulated behind connector interfaces until the loop is convincing.

My bias as a CTO and potential user: I do not care whether the first demo actually publishes to Gumroad, X, Fiverr, or Stripe. I care that Pat visibly runs a coherent business, keeps accounts, produces useful output, obeys hard laws and budgets, and leaves an audit trail good enough that I would trust the next version with real accounts.

# Search / inspection path

- Read `.context/research/mvp-autonomous-pat-implementation/brief.md`.
- Read `passive_pat_autonomous_gig_goblin.md`.
- Checked for repo-level `AGENTS.md` under `/Users/chaosalchemist/Github/PassiveOS`; none exists in this repo path.
- Checked whether `/Users/chaosalchemist/Github/PassiveOS` is a git repository; it is not.
- Did not use web research because the requested output is an architectural recommendation from the supplied local source docs, not an implementation against current external APIs.

# Key implementation recommendations

Build a local-first monolith, not microservices:

- `Next.js` app for UI and API routes.
- A single background worker process started with the app, or a separate `pnpm worker` command for cleaner logs.
- `SQLite` as the source of truth, stored in `./data/passive-pat.sqlite`.
- `Drizzle ORM` for schema and typed queries.
- Server-sent events for the live activity feed. Use WebSockets only if the UI needs bidirectional live control later.
- File artifacts under `./data/artifacts`, with database rows pointing to generated markdown, PDFs, screenshots, traces, product files, and reports.

Use a deterministic agent loop before adding agent-framework complexity:

- Model the business as a persisted state machine: `observe -> decide -> law_check -> act -> measure -> learn -> report`.
- Store every step in `agent_runs` and `activity_events`.
- Each "agent" should initially be a role prompt plus a tool contract, not an independent service.
- The CEO loop should select one next action at a time from a finite action enum.
- The worker should run until the configured run ends, budget is exhausted, a hard law blocks further work, or the demo timebox finishes.
- Do not use approval steps. The UI can show laws, blocked actions, and pivots, but Pat should continue autonomously when a strategy is blocked.

Recommended MVP action graph:

1. Seed or scan demand signals.
2. Choose `Landing Page Roast`.
3. Create offer page copy and pricing in dollars, e.g. `$19`, `$49`, `$99`, `$199`.
4. Create a mock checkout product.
5. Generate launch content across mocked channels.
6. Pick a target URL from seeded prospects or user-provided URL.
7. Run Playwright screenshot capture for desktop and mobile.
8. Generate a roast report from screenshots, page text, and a rubric.
9. Generate a PDF deliverable and a mock customer delivery event.
10. Generate fake-but-plausible metrics from a seeded simulator.
11. Detect an underperforming channel or offer variant.
12. Pivot copy, price, channel, or product.
13. Write a board report.

Use connectors, but make most of them mocks:

- `CommerceConnector`: mock Stripe/Gumroad product, checkout URL, order, refund.
- `ChannelConnector`: mock X/LinkedIn/Reddit/Fiverr publishing with views, clicks, leads, sales.
- `StorefrontConnector`: local generated offer page route.
- `FulfillmentConnector`: real Playwright URL capture plus LLM report generation.
- `MetricsConnector`: deterministic simulator seeded by content quality, price, channel fit, and random noise.
- `ReportConnector`: markdown and PDF generation.

Make the UI prove autonomy:

- A prominent run status: `Operating`, `Budget: $50`, `Mission: Make first $100`.
- Live activity feed with concrete verbs: found, chose, created, published, fulfilled, killed, pivoted, reported.
- Business board with offers, products, content, orders, revenue, spend, profit/loss, and current strategy.
- Queue/worker panel showing active job, next jobs, retries, cost, and run phase.
- Board report page generated from real stored events, not static demo copy.
- Artifact viewer for offer page, mock checkout, posts, screenshots, deliverables, and PDFs.

Architecture shape:

```text
Next.js app
  app UI
  route handlers
  server-sent events endpoint

Worker loop
  run scheduler
  agent roles
  action executor
  law engine
  connector adapters

SQLite
  business state
  event log
  runs/jobs
  metrics
  artifact metadata

File storage
  screenshots
  PDFs
  markdown reports
  generated product files
```

Suggested schema additions beyond the source doc:

- `activity_events`: append-only feed for UI and replay.
- `jobs`: background job state, attempts, errors, timestamps.
- `run_config`: mission, budget, allowed categories, forbidden categories, target profit, operating laws.
- `connector_events`: every mock or sandbox external action.
- `metrics_snapshots`: point-in-time rollups for charts and board reports.
- `artifacts`: normalized file index instead of scattering `asset_url` fields everywhere.

For the LLM layer, keep it provider-swappable:

- Define one `generateObject(schema, prompt)` wrapper.
- Default to Ollama for a free local path: `qwen2.5`, `qwen3`, or `llama3.1` depending on local availability.
- Allow `OPENAI_API_KEY` or another provider key as an optional quality boost, but do not make paid APIs required for the MVP.
- Use `zod` schemas for every model output.
- Retry malformed JSON once, then fall back to a deterministic template so the loop never stalls.

For report generation:

- Generate deliverables as markdown plus structured JSON.
- Render PDF with Playwright printing a local HTML route, or use `md-to-pdf` if the team wants the absolute shortest path.
- Keep the board report as markdown, HTML, and PDF.
- Store screenshots and report source next to the PDF so the demo has evidence, not just prose.

For autonomy laws:

- Implement as code, not another freeform agent.
- Law checks should return `allowed`, `blocked_reason`, `law`, `replacement_action`.
- Block overspend, forbidden categories, fake claims, private data leaks, and platform-rule violations.
- When blocked, the worker logs the event and pivots. It does not ask the user.

# Questions for the builder

- What is the actual first-run mission: `make first $100`, `launch first offer`, or `complete first simulated order`? These produce different demo pacing.
- Is the MVP allowed to contact the public internet for reading landing pages, or must everything run from seeded HTML fixtures?
- Should the demo support a user-entered URL on day one, or should it use 5 curated target URLs to avoid flaky page capture?
- What counts as "sold" in sandbox mode: a simulated checkout event, a seeded mock order, or a real $0 test checkout?
- Does Pat need to generate a public storefront route, or is an internal offer preview enough for the first demo?
- Are content channels purely mocked, or should one low-risk local "published feed" act as the canonical channel?
- What is the budget model in sandbox mode: fake spend only, LLM token cost estimate, or both?
- Does "no auth" also mean no account setup screen, or should there be a fake connected-accounts configuration page?
- What are the hard operating laws for the first run, and are they editable before clicking `Start Company`?
- Should the worker be deterministic enough for rehearsed demos, or should it have real stochastic behavior that may surprise the presenter?
- What is the minimum acceptable quality for the Landing Page Roast? If it is weak, the whole product fantasy collapses.
- Should failed jobs be visible as operational reality, or hidden unless they trigger a pivot?
- How long should the first autonomous run take: 60 seconds, 3 minutes, or 10 minutes?
- Does the board report need a downloadable PDF in the first build, or is a polished in-app report enough?
- Which one artifact should feel "real": the checkout, the published content, or the customer deliverable? Pick one and over-invest there.

# Free/open-source tools recommended

- App framework: `Next.js`, `React`, `TypeScript`.
- Styling/UI: `Tailwind CSS`, `shadcn/ui`, `lucide-react`.
- Local database: `SQLite`.
- ORM/migrations: `Drizzle ORM`.
- Validation: `zod`.
- Background execution: simple in-process worker with `p-queue`, `node-cron`, or a custom SQLite-backed job loop. Avoid Redis for the MVP unless already present.
- Live updates: server-sent events.
- Browser automation and screenshots: `Playwright`.
- PDF/report rendering: Playwright `page.pdf()` from local HTML routes.
- Local file storage: filesystem under `./data/artifacts`.
- LLM local/free path: `Ollama` with `qwen2.5`, `qwen3`, or `llama3.1`.
- Optional LLM adapter: Vercel `ai` SDK or a tiny custom provider wrapper. Use whichever is faster for the existing team.
- Structured logs: `pino`.
- Tests: `vitest` for laws, state transitions, and connector mocks; Playwright for one end-to-end autonomous run.
- Charts: `recharts` or simple SVG/HTML counters. Do not overbuild analytics.
- Mock data: checked-in JSON fixtures for demand signals, target URLs, customer profiles, channel performance, and competitor offers.

# MVP cut list

Cut real auth entirely.

Cut real Stripe, Gumroad, Whop, Fiverr, Upwork, X, LinkedIn, Reddit, and email integrations. Replace each with a connector interface and mock event log.

Cut multi-tenant architecture.

Cut Supabase for the first local MVP unless the team already has it installed and running. SQLite is faster for no-auth internal testing.

Cut Redis, queues-as-infrastructure, distributed workers, and cloud schedulers.

Cut LangGraph/CrewAI/AutoGen unless the team already knows them well. A deterministic state machine will ship faster and be easier to debug.

Cut marketplace scraping. Use seeded demand signals and maybe one simple RSS/public page fetch later.

Cut real customer messaging. Generate mock inbound orders and mock delivery messages.

Cut broad business loops. Build only `Landing Page Roast` plus one derived digital product mock, such as a `$9 Landing Page Scorecard`.

Cut video generation, carousel image generation, and social media asset design. Text posts plus screenshots are enough.

Cut a complex memory system. Persist business state, metrics, and previous decisions in SQLite.

Cut autonomous code execution beyond Playwright page capture. The MVP should not run arbitrary generated scripts.

Cut enterprise observability. The activity feed, job table, logs, and board report are the observability layer.

# Suggested plan changes

Change the build target from "autonomous agent platform" to "single autonomous business run with durable evidence."

Use this first milestone:

1. `Start Company` creates a run with mission, budget, laws, and seeded accounts.
2. Worker autonomously launches `Landing Page Roast`.
3. Worker creates mock checkout, mock channel posts, and a local offer page.
4. Worker performs one real Playwright landing page audit.
5. Worker generates a customer-ready report PDF.
6. Worker simulates metrics, kills one weak angle, and pivots.
7. Worker writes a board report with revenue, spend, profit/loss, what changed, and next 24-hour plan.

Prioritize proof artifacts over integration breadth:

- A real screenshot beats a fake marketplace integration.
- A good PDF roast beats five weak generated products.
- A coherent board report beats complex agent choreography.
- A visible pivot beats a hidden optimization algorithm.

Recommended implementation order:

1. Schema, seed data, and event log.
2. Worker loop and finite action enum.
3. Mock connectors.
4. UI live feed and business board.
5. Landing Page Roast fulfillment with Playwright.
6. PDF and board report generation.
7. Law engine and pivot behavior.
8. One end-to-end demo run with deterministic fixtures.

Definition of done for the architecture MVP:

- One command starts the app and worker locally.
- No auth is required.
- The user clicks `Start Company` once.
- Pat completes at least 20 autonomous logged actions without user approval.
- The run creates an offer, product mock, content posts, order, deliverable, metrics, pivot, and board report.
- Every external action is either a mock connector event or a sandbox/local artifact.
- All prices and reports use dollars.
- The final board report can be opened later from persisted storage.
