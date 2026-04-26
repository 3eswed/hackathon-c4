# Lovable Prompt — AI Scientist Pitch Deck

Build a **5-slide PDF pitch deck** for a hackathon project called
**"AI Scientist"**.

**Style:** clean, minimal, white background, dark slate typography,
one accent colour. Big headlines, short bullets, generous whitespace.
No emojis. Project subtitle: *"From hypothesis to runnable experiment plan."*

---

## Slide 1 — Title

- Title: **AI Scientist**
- Subtitle: *From hypothesis to runnable experiment plan.*
- Tag: Hackathon Challenge 04 · Powered by Fulcrum Science

## Slide 2 — The Problem

- **Headline:** "Ideas don't slow science down. Operations do."
- Bullets:
  - Turning a hypothesis into a runnable experiment takes **weeks** of
    manual work — protocol design, costing, sourcing, scheduling.
  - A senior scientist who's done it before takes hours. A junior takes
    days. The quality difference is real and expensive.
  - The mRNA vaccine wasn't a new idea — it was a new *speed*. That's
    the gap we close.

## Slide 3 — Our Solution

- **Headline:** "Hypothesis in. Procurement-ready plan out. 60 seconds."
- 3-stage flow (visual: 3 boxes with arrows):
  **Input → Literature QC → Experiment Plan**
- The plan includes: Protocol steps · Materials with real catalog #s &
  prices · Budget · Timeline · Validation metrics.
- Differentiator: every reagent links to a live "Add to basket" page.
  Every step cites a real paper. Every budget line has a defensible rule.

## Slide 4 — Agent Workflow

- **Headline:** "Five agents, orchestrated by LangGraph."
- Visual: a horizontal pipeline of 5 boxes with arrows between them:
  **Designer → Sourcing → Scheduler → Estimator → Validator**
- Tiny caption under each box:
  - Designer (LLM) — drafts protocol grounded in real papers
  - Sourcing (LLM + Tavily) — live catalog #s & prices
  - Scheduler (rules) — fixed phase template per domain
  - Estimator (rules) — defensible budget in GBP
  - Validator (LLM) — pre-registered success metrics
- Footer: *Mixed LLM + rules: creativity where useful, determinism
  where defensibility matters.*

## Slide 5 — Feedback: the key factor

- **Headline:** "Every scientist edit makes the next plan better."
- Visual: a circular loop with 4 nodes (Generate → Correct → Store →
  Re-inject as few-shot)
- Bullets:
  - Click a pencil icon on any step. Edit it. Add a one-line reason.
  - The diff is tagged by domain · technique · keyword and stored.
  - On the next similar hypothesis, those edits re-appear in the
    Designer agent's prompt as **BEFORE / AFTER / LESSON** examples.
  - **Demo:** generate · correct · re-generate · the correction shows
    up in the new plan with no re-prompting.
- Footer: *This is the difference between a tool and a platform.*
