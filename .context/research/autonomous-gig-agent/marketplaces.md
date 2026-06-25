# Question

Are Upwork and Fiverr a good wedge for an autonomous gig agent, and if so is the better wedge marketplace jobs, marketplace seller gigs, or inbound/productized service?

# Lane

`marketplaces.md` - Upwork/Fiverr feasibility, terms-sensitive workflow, and best marketplace wedge.

# Search / inspection path

- Read local brief: [`.context/research/autonomous-gig-agent/brief.md`](/Users/chaosalchemist/Github/PassiveOS/.context/research/autonomous-gig-agent/brief.md)
- Read concept note: [`/Users/chaosalchemist/Desktop/passive_pat_autonomous_gig_goblin.md`](/Users/chaosalchemist/Desktop/passive_pat_autonomous_gig_goblin.md)
- Reviewed official Upwork help/legal/docs on:
  - account authenticity and agency access
  - bots / automation
  - proposals / Connects / boosting
  - Project Catalog
  - API eligibility
- Reviewed official Fiverr help/legal/docs on:
  - account integrity / verification / team accounts
  - gigs / briefs / custom offers
  - AI use guidelines
  - spam / off-platform / third-party ToS / quality enforcement
  - seller metrics, response expectations, and order workflow

# Key findings

1. **Do not make “autonomous agent applies to Upwork/Fiverr jobs” the primary wedge.**
   - Both platforms are identity-and-trust marketplaces first, automation surfaces second.
   - Upwork explicitly blocks bots and browser automation that interact with the platform, and warns that extensions, auto-refreshers, macros, and scraping-style tools can trigger restrictions or suspensions.
   - Fiverr enforcement language is similarly hostile to spam, repetitive messaging, brief abuse, fake identity, and account manipulation.
   - The practical result: a browser bot that hunts jobs, sends proposals/messages, and runs unattended is much more likely to look like abuse than like a legitimate business tool.

2. **Upwork is more automation-capable than Fiverr, but only in a narrow, internal-tooling sense.**
   - Upwork is the one platform here with an official API story. Its developer docs say APIs can support clients, agencies, and freelancers, including proposal management.
   - But API access is gated: the requester needs a verified real account, active payment method, and manual approval; the key is tied to the requester’s account; and the help docs say the API is not available for commercial use.
   - Upwork also says it cannot approve exceptions for productivity tools that automate interactions with Upwork pages.
   - Assessment: compliant internal automation may be possible for a verified operator or agency, but “public product that auto-applies on your behalf” is a weak wedge and probably the wrong compliance posture.

3. **The only operator-sharing paths that look clearly sanctioned are team/agency features, not account sharing.**
   - Upwork: freelancer accounts are personal and must not be shared. Agency business managers can submit/edit/withdraw proposals on behalf of agency members using shared agency Connects, but each user still has their own account.
   - Fiverr: users are limited to one account, but Team Account lets multiple team members collaborate under one seller account with tracked actions and limited permissions.
   - This matters for the product story: the “manager of agents” fantasy can be framed as supervised operators working through sanctioned team structures, not an unsupervised ghost operator inside a single personal account.

4. **Marketplace job proposals are the worst fit operationally.**
   - Upwork job proposals have variable Connects cost, optional boost auctions, screening questions, cover-letter expectations, and proposal loss if you withdraw and resubmit. That makes low-quality automated spraying expensive and reputation-destructive.
   - Fiverr does not have an Upwork-style open-application job flow as its core seller motion. Its seller motion is Gigs, custom offers, and matched briefs. Fiverr also explicitly disables accounts for spam and for “Brief and Match Spamming.”
   - Buyer expectation on both platforms is still human-sounding specificity: clear scope, good communication, revisions handled professionally, and dependable delivery.

5. **Marketplace seller gigs fit materially better than marketplace jobs.**
   - Fiverr Gigs are storefronts by design. Buyers browse, request to order, or send messages; Fiverr supports quick responses, auto-replies, and an AI Personal Assistant for pre-order communication.
   - Upwork’s Project Catalog is the nearest equivalent: fixed-scope projects with tiers, add-ons, requirements, steps, and revisions. Upwork also encourages sharing Project Catalog links on your own site/social.
   - These seller surfaces are better for an autonomous system because the offer can be constrained before the buyer arrives: scope, inputs, delivery time, revisions, and exclusions are all declared up front.

6. **The best service categories are fixed-scope, async, low-liability deliverables that can be templated but still customized.**
   - Best fits:
     - landing-page / conversion audits
     - homepage or ad creative teardowns
     - email / lifecycle copy rewrites
     - FAQ / help-center draft packs
     - lightweight competitor or messaging audits
     - QA / user-testing reports with screenshots and reproduction steps
   - Poor fits:
     - regulated advice
     - anything requiring fake credentials or misrepresented seniority
     - high-access ongoing admin work
     - services that depend on violating third-party ToS
     - mass-produced generic AI output
     - synchronous consulting that lives or dies on live calls
   - Fiverr’s AI guidance explicitly pushes originality, ownership, legality, and avoidance of mass-produced AI content. Fiverr’s Community Standards also reserve enforcement where the service violates a third party’s terms.

7. **Buyer expectations make “cheap but fully autonomous” a trap.**
   - On Fiverr, response rate, ratings, Success Score, revisions, and delivery handling are central to visibility and progression.
   - On Upwork, profile quality, identity verification, proposal quality, and reputation signals matter before automation has any leverage.
   - In both marketplaces, the system is not just matching work to capability; it is ranking trust. That favors narrow promises, predictable deliverables, and human review on all external sends.

8. **Best wedge ranking**
   - **#1: inbound/productized service**
   - **#2: marketplace seller gigs** (`Fiverr Gigs` and `Upwork Project Catalog`)
   - **#3: marketplace jobs / proposal automation**

   Why:
   - Inbound/productized service lets you keep the “autonomous operator” story without fighting marketplace identity rules on every action.
   - Seller gigs still give you marketplace distribution and trust scaffolding, but with tighter scope and more first-party support for templated communication.
   - Open job proposals are the most terms-sensitive, reputation-sensitive, and labor-intensive surface.

# Evidence

- **Upwork account and operator constraints**
  - Upwork says accounts are personal and must not be shared: [Represent yourself authentically](https://support.upwork.com/hc/en-us/articles/18513114070419-Represent-yourself-authentically)
  - Upwork repeats this for agency members: [How does joining an agency work on Upwork?](https://support.upwork.com/hc/en-us/articles/360009523574-How-does-joining-an-agency-work-on-Upwork)
  - Agency members / roles are the sanctioned multi-operator model: [How to add or remove agency members](https://support.upwork.com/hc/en-us/articles/360009646473-How-to-add-or-remove-agency-members), [How to manage your agency proposals and offers](https://support.upwork.com/hc/en-us/articles/360009524274-How-to-manage-your-agency-proposals-and-offers)

- **Upwork automation constraints**
  - Upwork bot policy: [Use bots and other automation properly](https://support.upwork.com/hc/en-us/articles/43342677368467-Use-bots-and-other-automation-properly)
  - It specifically calls out extensions, scraping-like activity, macros/RPA, page monitors, and says no exceptions will be approved for tools that automate interactions with Upwork.

- **Upwork proposal economics / workflow**
  - Connects are required and variable: [Understanding and using Connects](https://support.upwork.com/hc/en-us/articles/211062898-Understanding-and-using-Connects), [Why Connects required can change while a job is live](https://support.upwork.com/hc/en-us/articles/41289488426643-I-noticed-the-number-of-Connects-required-to-submit-a-proposal-for-a-job-changed-from-when-I-first-saw-the-post-Why)
  - Proposal flow expects customized cover letters and screening answers: [How to submit a proposal on Upwork](https://support.upwork.com/hc/en-us/articles/211062998-How-to-submit-a-proposal-on-Upwork)
  - Boosting is an auction layered on top of proposal submission: [How to boost your proposal](https://support.upwork.com/hc/en-us/articles/4406395531795-How-to-boost-your-proposal)
  - Withdrawing proposals burns Connects and boosted proposals cannot be resubmitted: [How to withdraw and resubmit a proposal on Upwork](https://support.upwork.com/hc/en-us/articles/211060288-How-to-withdraw-and-resubmit-a-proposal-on-Upwork)

- **Upwork seller-gig / inbound support**
  - Project Catalog setup: [How to create a project in Project Catalog](https://support.upwork.com/hc/en-us/articles/360057397533-How-to-create-a-project-in-Project-Catalog)
  - Project management, visibility, and external promotion: [How to manage your project in Project Catalog](https://support.upwork.com/hc/en-us/articles/4407886394131-How-to-manage-your-project-in-Project-Catalog)
  - Requirement collection and review flow: [How to manage your Project Catalog order on Upwork](https://support.upwork.com/hc/en-us/articles/4407886701459-How-to-manage-your-Project-Catalog-order-on-Upwork), [How to use the Project Catalog contract workroom as a freelancer](https://support.upwork.com/hc/en-us/articles/4413502781843-How-to-use-the-Project-Catalog-contract-workroom-as-a-freelancer)
  - Direct inbound brought to Upwork: [Direct Contracts (bring a client to Upwork)](https://support.upwork.com/hc/en-us/articles/360025040794-Direct-Contracts-bring-a-client-to-Upwork)

- **Upwork API nuance**
  - API eligibility and non-commercial restriction: [How to request an API key from Upwork](https://support.upwork.com/hc/en-us/articles/115015857647-How-to-request-an-API-key-from-Upwork)
  - API ownership is tied to the requesting account: [How API key ownership and sharing works on Upwork](https://support.upwork.com/hc/en-us/articles/115015855747-How-API-key-ownership-and-sharing-works-on-Upwork)
  - Developer docs show proposal-related APIs exist: [Upwork Developer Space](https://www.upwork.com/developer)

- **Fiverr account and operator constraints**
  - One-account/account integrity enforcement: [Account restrictions](https://help.fiverr.com/hc/en-us/articles/37333328644625-Account-restrictions)
  - Identity / business verification for freelancers: [Verify your identity](https://help.fiverr.com/hc/en-us/articles/13127850435345-Verify-your-identity), [Personal & business information verification](https://help.fiverr.com/hc/en-us/articles/22582440968849-Personal-business-information-verification)
  - Team operations are first-party supported: [Team Account](https://help.fiverr.com/hc/en-us/articles/31972197528337-Team-Account)
  - Real identity / anti-misrepresentation posture: [Managing your display name](https://help.fiverr.com/hc/en-us/articles/13409224346257-Managing-your-display-name), [Our Community Standards](https://help.fiverr.com/hc/en-us/articles/32242973123985-Our-Community-Standards)

- **Fiverr seller motion and buyer workflow**
  - Seller storefront model: [Creating a Gig](https://help.fiverr.com/hc/en-us/articles/360010451397-Creating-a-Gig)
  - Buyer flow via Gigs and request-to-order: [How Fiverr works for clients](https://help.fiverr.com/hc/en-us/articles/360010558038-How-Fiverr-works-for-clients)
  - Brief-based inbound matching: [Post a project brief: get tailored offers for your project](https://help.fiverr.com/hc/en-us/articles/4415601609361-Post-a-project-brief-get-tailored-offers-for-your-project), [Personalized offers (Briefs) for freelancers](https://help.fiverr.com/hc/en-us/articles/4415608857745-Personalized-offers-Briefs-for-freelancers)
  - Gig promotion / external traffic allowed when it points back to Fiverr: [Promoting your Gigs outside of Fiverr](https://help.fiverr.com/hc/en-us/articles/360010490438-Promoting-your-Gigs-outside-of-Fiverr)

- **Fiverr communication / response tooling**
  - First-party templated communication: [Quick responses and auto-replies](https://help.fiverr.com/hc/en-us/articles/10092069817617-Quick-responses-and-auto-replies)
  - First-party AI pre-order handling: [Personal Assistant for freelancers](https://help.fiverr.com/hc/en-us/articles/32545737221649-Personal-Assistant-for-freelancers)

- **Fiverr performance expectations**
  - Level system / ranking metrics: [Understanding Fiverr’s freelancer levels](https://help.fiverr.com/hc/en-us/articles/360010560118-Understanding-Fiverr-s-freelancer-levels)
  - Success Score: [Success score](https://help.fiverr.com/hc/en-us/articles/21965360854673-Success-score)
  - Review requirements for top visibility: [Top Rated freelancers](https://help.fiverr.com/hc/en-us/articles/15140188560913-Top-Rated-freelancers)
  - Delivery / revision / dispute workflow: [Managing your orders: A freelancer's guide to the Fiverr order process](https://help.fiverr.com/hc/en-us/articles/360010639617-Managing-your-orders-A-freelancer-s-guide-to-the-Fiverr-order-process)
  - Analytics / completion / cancellation signals: [Viewing your sales analytics](https://help.fiverr.com/hc/en-us/articles/360010750238-Viewing-your-sales-analytics)

- **Fiverr AI, spam, and policy boundaries**
  - AI output must be original and compliant: [Using AI on Fiverr: Guidelines for freelancers and clients](https://help.fiverr.com/hc/en-us/articles/34998793899665-Using-AI-on-Fiverr-Guidelines-for-freelancers-and-clients)
  - Gig content / off-platform restrictions: [Gig policies](https://help.fiverr.com/hc/en-us/articles/360011421218-Gig-policies)
  - Third-party ToS / service restrictions / misrepresentation: [Our Community Standards](https://help.fiverr.com/hc/en-us/articles/32242973123985-Our-Community-Standards)
  - Spam and repetitive messaging risk: [Avoiding spam and staying safe on Fiverr](https://help.fiverr.com/hc/en-us/articles/360010978898-Avoiding-spam-and-staying-safe-on-Fiverr), [Account restrictions](https://help.fiverr.com/hc/en-us/articles/37333328644625-Account-restrictions)

# Contradictions or uncertainty

- **Upwork is not a simple “no automation” story.** Its trust-and-safety docs prohibit bot-like page automation, but its official API and developer site show some proposal/workflow automation is possible for approved users. The unresolved question is commercial packaging: the API help page says the API is not available for commercial use, which makes a public SaaS wedge look weak even if an internal operator tool is possible.
- **Fiverr has first-party automation features, but no equivalent public API surfaced in this research.** Fiverr clearly supports auto-replies, quick responses, an AI Personal Assistant, and Team Accounts. That makes supervised workflow automation plausible, but it does not create much room for a third-party auto-bidding or auto-messaging product.
- **Category fit is partly an inference from platform mechanics, not a platform-issued list of “best services for autonomy.”** The fixed-scope recommendations above are inferred from revision workflows, quality metrics, AI originality rules, and third-party-ToS constraints.

# Recommended follow-up

1. **Position the MVP as an autonomous productized-service operator, not a marketplace job bot.**
   - Core claim: it finds demand, chooses from pre-approved offers, drafts the deliverable, and prepares customer comms for approval.
   - External send remains approval-gated.

2. **Use a three-channel hierarchy.**
   - Primary: inbound/productized service on your own landing page
   - Secondary: mirrored seller listings on Fiverr Gigs and/or Upwork Project Catalog
   - Tertiary: selective human-approved Upwork proposals only after reputation and a narrow offer exist

3. **Constrain the first offer aggressively.**
   - Example: “24-hour landing page conversion audit” is better than “I will do growth consulting.”
   - Force requirements, clear exclusions, and a fixed revision policy.

4. **Treat marketplace automation as assistive, not autonomous.**
   - Allowed-looking uses: lead scoring, brief summarization, draft proposals/messages, deliverable generation, QA, and approval queues.
   - High-risk uses: auto-submitting proposals, auto-messaging new buyers, auto-refresh/scraping, and any impersonation.

5. **If you want a marketplace-native experiment, choose seller surfaces first.**
   - Fiverr: one or two narrow Gigs plus first-party quick responses / PA
   - Upwork: one or two Project Catalog listings plus optional Direct Contracts for inbound leads

6. **Define a red-line service policy before building.**
   - No regulated advice
   - No fake experience or fake portfolio claims
   - No third-party ToS-violating services
   - No mass-produced generic AI output
   - No off-platform diversion of marketplace leads
