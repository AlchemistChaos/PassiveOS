---
name: w4-build-deliver
description: W4 — Build & Deliver the Automation. Use per won order to build the buyer's requested AI-agent / process-automation by dogfooding Pat's own stack (Codex + Hermes building blocks), validate it actually runs in an isolated Modal sandbox on the buyer's real inputs, and hand over a working, runnable package with proof (code + setup README + Modal run-proof). AI-generated code + untrusted buyer files execute ONLY in the Modal sandbox.
version: 0.1.0
platforms: [linux, macos]
metadata:
  hermes:
    tags: [fiverr, modal, fulfilment, build, validate, deliver, execution-isolation, w4, passive-pat]
    related_skills: [pat-operator, w3-inbox-win, modal-docs, productivity/ocr-and-documents, productivity/nano-pdf, creative/humanizer]
---

# W4 — Build & Deliver the Automation

**Cadence:** per won order. Load `pat-operator` first for the autonomy laws and
the browser/proof discipline.

## Outcome
For each won order, Pat **builds** the buyer's requested AI-agent /
process-automation by **dogfooding its own stack** (Codex reasoning + Hermes
building blocks), **validates it actually runs** in an isolated **Modal sandbox**,
and **hands over a working, runnable package with proof** — a real automation,
not a description.

## Form (inputs)
- The qualified **brief + inputs/sample files** from W3.
- Pat's **building blocks**: Codex reasoning, Hermes tools/skills, `agent-browser`,
  file ops, `web_search`.
- The **Modal sandbox** — safe execution of AI-generated code (image ships
  Hermes + Playwright + Chromium; see `modal-docs` and the image recipe).
- A **deliverable spec**: runnable code + setup README + Modal run-proof.
- Success criteria from the brief.
- **Delivery form = a standalone runnable package** (a self-contained repo/script
  the buyer runs per the README). Modal is where it's **built + proven**, NOT
  where it's hosted.

## Skill (procedure)
1. **Understand.** Pin down the exact process — inputs, trigger, steps, output.
   Parse buyer uploads with `ocr-and-documents` **inside the sandbox**. Request
   anything missing via W3.
2. **Build.** Codex designs + writes the **real, runnable** automation, reusing
   Hermes building blocks where useful — so the delivered automation is itself an
   agent/workflow of the same kind Pat is.
3. **Execute & validate in Modal.** Run it in an **ephemeral Modal sandbox**
   (`pat_fulfil_in_modal`) against the buyer's sample inputs; capture a **run log
   + outputs** proving it works. **Log the Modal sandbox id + an output sample +
   the sha256.** For software, loop build → run → fix until green.
   **NEVER run AI-generated code or untrusted buyer files locally** — the guard
   blocks local exec on untrusted artifacts; isolation is mandatory.
4. **Package.** Assemble the deliverable as a **standalone runnable package**:
   code + setup README + the run-proof. Use `nano-pdf` for a polished
   deliverable doc; de-slop the delivery note with `humanizer`. Don't echo buyer
   PII.
5. **Hand over.** Upload the package in-thread (`pat_upload_deliverable` with
   `thread_url` + `files`); confirm delivery with a **confirmation screenshot**.
   Humanize the delivery note through the `creative/humanizer` skill and pass
   **`humanized: true`** — the guard BLOCKS the upload (it lints the package +
   delivery note) without that marker.
6. **Log the full build → validate → deliver chain.**

## Outputs / success criteria
- A runnable automation that passed a **real Modal run** (sandbox id + run log +
  sha256 in the log).
- The package **delivered in-thread** with a confirmation screenshot.
- A buyer who can **run it themselves** (per the setup README).
- Delivered as a **standalone package** — Modal proved it, doesn't host it.

## Guards
- **AI-generated code + untrusted buyer files execute/parse ONLY in the Modal
  sandbox**, never on the machine holding the Fiverr session / Codex auth.
- **No fabricated results or run-proofs.** A local fixture proves the code path
  but is NOT the done-check proof — the real Modal run on the buyer's inputs is.
- **No buyer PII echoed back.**
- Deliver only what was scoped.
- The guard lints the package + delivery note before upload.
- The authenticated Fiverr session + Codex auth NEVER enter Modal.
