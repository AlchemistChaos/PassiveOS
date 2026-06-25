# Question

What is the fastest shippable MVP for Passive Pat that still proves full autonomous operation: Pat launches an offer, creates content/product assets, sells or simulates sales, fulfils work, tracks metrics, pivots, and writes a board report without per-action approval?

# Lane

cto-implementation-risks

# CTO / user stance

Be ruthless: the MVP is not a general autonomous business OS. It is a convincing autonomous business run replayed through one narrow, real-enough loop.

The fastest version that still works is:

- One offer: Landing Page Roast.
- One input type: a customer URL.
- One generated deliverable: a structured PDF/HTML roast report with screenshots, scores, rewrite, hooks, and next actions.
- One commerce surface: a local/mock storefront plus Stripe Payment Links in test mode if needed.
- One content surface: generated posts saved to an outbox and optionally published via a simple local/static page. Do not integrate real social APIs for MVP.
- One digital product: an automatically generated "Landing Page Fix Pack" mock product derived from roast patterns.
- One autonomous loop: Pat runs every few minutes, decides what to do next from state, executes, logs actions, updates metrics, pivots copy/price/content, and writes a board report.

As a potential user, I do not need 12 integrations to believe this. I need to see Pat making commercially coherent decisions, taking external-looking actions, producing a useful deliverable, tracking dollars, and changing strategy without asking me.

# Search / inspection path

Inspected:

- `passive_pat_autonomous_gig_goblin.md`
- `.context/research/mvp-autonomous-pat-implementation/brief.md`

No web/API research was needed for this lane because the implementation recommendation is to avoid live platform dependencies unless they have a free sandbox or can be mocked locally.

# Key implementation recommendations

Build the autonomous run engine for real. Fake most platform edges.

The hard product claim is autonomy, not marketplace integration. A credible MVP needs durable run state, task selection, execution traces, budget accounting, generated artifacts, and strategy mutation. It does not need real Gumroad, Fiverr, X, LinkedIn, email, OAuth, webhooks, or multi-account orchestration.

Recommended MVP loop:

1. Seed Pat with constitution, budget, offer category, starting price, target customer, and profit goal.
2. Pat creates or updates the Landing Page Roast offer page.
3. Pat generates 3-5 promotional posts and places them in a public/mock content feed.
4. Pat creates a checkout/order link in a local storefront or Stripe test-mode link.
5. Pat receives either a manual test order or seeded simulated buyer event.
6. Pat fulfils the order by visiting the target URL with Playwright, taking desktop/mobile screenshots, scoring the page, and generating the report.
7. Pat delivers the report to a local customer portal or generated email file.
8. Pat updates revenue, spend, conversion, pipeline, and learning.
9. Pat decides whether to change price, copy, angle, or product asset.
10. Pat writes a board report with cash, actions, revenue, failures, next experiments, and rationale.

What to build for real:

- Autonomous scheduler/job loop.
- Event log and state machine.
- Budget ledger with dollar caps.
- Offer/storefront generator.
- Landing page screenshot and audit pipeline.
- Report generation.
- Metrics table.
- Strategy decision step that can mutate price/copy/content based on observed state.
- Board report.
- Dashboard showing current run, actions taken, dollars spent/earned, artifacts, and next planned actions.

What to fake:

- Sales source. Use seeded/simulated orders, a "buy" button that creates an order locally, or Stripe test mode. Do not block MVP on live customers.
- Social publishing. Generate posts into a mock feed/outbox with timestamps and engagement counters. Optional manual export, no OAuth.
- Gumroad/Whop. Generate a product page locally. Optional exportable markdown/HTML. Do not integrate.
- Marketplace listings. Show generated listing artifacts locally. Do not touch Fiverr or marketplace automation.
- Email delivery. Write `.eml`/HTML files or use Mailpit locally. Do not wire production SMTP.
- Analytics. Use local event counts, not GA4 or platform APIs.

What to build only if the core loop is already working:

- Stripe test-mode Payment Link creation.
- A public static demo storefront.
- A replay mode that shows a run over time.
- Multiple offer variants.

The minimum convincing demo can have $0 real spend. Model spend as internal ledger entries:

- $0.03-$0.25 estimated LLM cost per generated post/report section.
- $0.00 hosting if local.
- $0.00 payment processing in mock/test mode.
- $19 simulated revenue per roast.
- $49 simulated revenue for a "full teardown" upsell.

The UI must show dollars as if Pat is operating a business:

- Starting budget: `$50.00`
- Spent: `$1.12`
- Revenue: `$38.00`
- Net: `$36.88`
- Pipeline: `$147.00`
- Next experiment budget: `$3.00`

Avoid vague metrics like "activity score." Use business primitives: views, clicks, orders, refund risk, fulfilment time, revenue, cost, profit, conversion rate.

# Questions for the builder

1. What is the single run path we will demo end to end: seeded order first, or Pat creates offer/content first and then receives a simulated order?
2. Will the MVP be judged by live revenue or by autonomous operation? If live revenue is required, the schedule and risk change materially.
3. What exact action counts as "launched": local offer page, public hosted page, Stripe test checkout, or real checkout?
4. What is the minimum acceptable external surface: localhost only, public static URL, or real payment link?
5. What is the constitution schema? Budget, categories, forbidden claims, price range, max posts per day, refund policy, and delivery SLA are enough for MVP.
6. What are Pat's allowed autonomous actions after setup? The answer should be explicit and machine-readable, not buried in copy.
7. How will we prevent the agent from inventing fake customer results, testimonials, credentials, or guaranteed outcomes?
8. Are generated posts allowed to be spicy/funny, or should MVP default to commercially safe copy?
9. What is the fulfilment quality bar for the Landing Page Roast? A bad report kills the demo faster than missing integrations.
10. Do we need screenshots in the report? I think yes. Without screenshots, it feels like generic LLM output.
11. What is the order input contract: URL only, or URL plus target audience/product notes?
12. What happens when the target URL fails, blocks automation, or renders poorly?
13. Do we need mobile and desktop screenshots, or can we cut mobile for the first pass? I would keep both because Playwright makes it cheap.
14. What is the pivot rule? Example: if views > 50 and clicks = 0, rewrite hook; if clicks > 5 and orders = 0, change price or offer page; if order fulfilled, create product asset.
15. What data must persist between runs? Offers, posts, orders, artifacts, metrics, ledger entries, strategy versions, board reports.
16. Should the agent run continuously or as a "run one cycle" button for the demo? Build both: continuous for theatre, single-cycle for debugging.
17. What does "no auth" mean for connected accounts? It should mean no user login system, not no local secrets. For MVP, avoid third-party account auth entirely.
18. Are we comfortable with simulated sales clearly labelled inside the system? We should be. Hiding simulation is a trust problem.

# Free/open-source tools recommended

- Next.js or Vite + React for the local dashboard and storefront.
- Tailwind or plain CSS for speed; no heavy design system.
- SQLite for durable local state.
- Drizzle ORM or Prisma only if already present; otherwise raw SQLite is fine.
- Playwright for screenshots, mobile/desktop capture, and basic page inspection.
- Node cron, BullMQ, or a simple interval worker for the autonomous loop. For MVP, a simple worker is enough.
- Zod for schemas around constitution, actions, orders, metrics, and report sections.
- MDX/Markdown plus Playwright/Puppeteer print-to-PDF for report generation.
- Mailpit for local email testing, or skip email and generate delivery files.
- Stripe test mode only if commerce needs to feel real; otherwise local mock checkout.
- OpenTelemetry is overkill. Use a simple append-only action log.
- LiteLLM only if model-provider swapping matters. Otherwise call one model provider behind a small interface.
- Ollama can be an optional local/free path, but do not make the MVP depend on local model quality for fulfilment.

# MVP cut list

Cut these from the first shippable MVP:

- Real user auth.
- Multi-tenant accounts.
- OAuth to X, LinkedIn, Gumroad, Whop, Fiverr, Shopify, or email providers.
- Real marketplace posting.
- Real social posting.
- Real analytics integrations.
- Customer support inbox.
- Refund/dispute flows.
- Multiple business models.
- Multiple offers beyond Landing Page Roast.
- App QA Smoke Test.
- Data Health Scan.
- Complex agent planning frameworks.
- Multi-agent orchestration.
- Vector database/memory.
- Browser-use marketplace automation.
- Subscription billing.
- Production-grade permissions.
- Admin roles.
- Team workspaces.
- Human approval queues.
- Fancy compliance framework.
- Fully automated tax/accounting.
- Public scraping for demand research.
- Long-running background infra before the loop works locally.

Do not cut:

- Autonomous decision loop.
- Durable action log.
- Budget ledger.
- Screenshot-backed fulfilment.
- Report artifact.
- Simulated or test checkout/order.
- Strategy mutation.
- Board report.

# Suggested plan changes

Change the MVP goal from "autonomous internet business operator across channels" to "autonomous Landing Page Roast business operator with mocked channels and real fulfilment."

Suggested fastest plan:

1. Build local data model: constitution, run, action, offer, post, order, artifact, metric, ledger, strategy, board report.
2. Build the run engine with deterministic action types before adding LLM calls.
3. Build the Landing Page Roast fulfilment pipeline using Playwright screenshots plus structured LLM scoring.
4. Build local storefront and mock checkout that creates a `$19.00` order.
5. Build generated offer page, content feed, and digital product page as local/public artifacts.
6. Build strategy mutation rules with LLM copy generation only inside bounded fields.
7. Build dashboard around the action log, artifacts, dollars, and board report.
8. Add continuous autonomous mode after single-cycle mode is reliable.
9. Add Stripe test mode only after the mock order loop is stable.
10. Defer every third-party publishing integration until after the demo proves Pat can run the business loop.

The fastest credible demo script:

1. User enters budget `$50.00`, profit target `$100.00`, allowed offer `Landing Page Roast`, price range `$19.00-$49.00`, and forbidden claims.
2. Pat launches a `$19.00` roast offer page.
3. Pat generates five posts into the content feed.
4. Simulated traffic produces views/clicks and one order.
5. Pat fulfils the order from a URL, creates the report, and delivers it.
6. Pat records `$19.00` revenue and estimated costs.
7. Pat notices conversion weakness or success and changes copy/price/content.
8. Pat creates a small digital product asset from the audit patterns.
9. Pat writes the board report.

This achieves the fantasy because the user does not approve actions. They configure laws and budget once, then Pat operates, sells or simulates selling, fulfils, learns, and reports. Everything else is integration vanity until this loop works.
