# Scientific Protocol Generator — 2-Minute Pitch

## What it is

A research assistant that turns a one-line scientific hypothesis into a
**fully costed, fully scheduled, literature-grounded experimental protocol**
in under 60 seconds.

Five specialised AI agents collaborate on the result. Real web search
(Tavily) provides live catalog numbers and prices, so the output is a
procurement-ready document — not a generic LLM essay.

---

## 2-minute presentation script

> Total time budget: ~120 s. Numbers in `[]` are the elapsed seconds.

### `[0:00 – 0:15]`  Hook — the problem

> "Designing a new experiment costs a postdoc 2–3 days of work:
> reading papers, drafting a protocol, sourcing reagents, costing the
> budget, planning the timeline. We compress that into one minute."

### `[0:15 – 0:35]`  Demo — paste a hypothesis

> Open the homepage, paste a real-world hypothesis
> (e.g. *"Does Lactobacillus rhamnosus GG improve gut barrier function in
> antibiotic-treated C57BL/6 mice?"*), hit **Generate**.
>
> Show the **live multi-agent progress panel** — five animated agents
> running sequentially (Biologist → Chemist → Timeline → Budget →
> Validator). Mention "this is a real LangGraph pipeline, not a fake
> spinner."

### `[0:35 – 1:10]`  Walk through the protocol

> Click each tab and call out one quality signal per tab:
>
> 1. **Protocol** — steps cite real papers from PubMed / arXiv /
>    protocols.io (Tavily-fetched), not hallucinated DOIs.
> 2. **Budget & Materials** — every reagent has a real catalog number
>    and a price scraped from the supplier's own website
>    (Sigma-Aldrich, Thermo Fisher, Abcam, ATCC, Charles River …).
>    Click any catalog # to open the live product page.
> 3. **Timeline** — Gantt-style phase plan with realistic weeks per phase.
> 4. **Validation** — pre-registered success metrics (effect size,
>    statistical test, sample size) so the experiment is falsifiable
>    before it runs.

### `[1:10 – 1:35]`  How the agents work (the technical bit)

> "Under the hood we use **LangGraph** to orchestrate five agents."
> Show the diagram (next section). Emphasise three design choices:
>
> - **Sequential, not free-for-all** — each agent sees the full
>   accumulated state from the prior ones, so the budget knows the
>   timeline, the timeline knows the chemist's materials, etc.
> - **Mixed LLM + rules** — Biologist, Chemist, Validator are LLM-driven
>   (creativity + reasoning). Timeline and Budget are deterministic
>   rule engines (reproducibility — same hypothesis always gives the
>   same numbers).
> - **Real-world grounding via Tavily** — every agent that needs
>   external facts (literature, prices) goes through a single
>   `TavilyService`, never the LLM's training memory alone.

### `[1:35 – 2:00]`  Close — what makes it different

> "This isn't a chatbot wrapper. It's a **multi-agent system that
> produces a real, purchasable, fundable research protocol**.
> Reproducible budgets, live catalog data, peer-reviewed citations.
> Demo-ready today, deployable tomorrow."

---

## How the agentic AI parts work

### The pipeline

```
                       ┌──────────────────────────────┐
                       │   Phase 1 — Question         │
                       │   `question_analysis.yaml`   │
                       │   Extracts: domain, organism,│
                       │   intervention, measurement, │
                       │   techniques, safety flags   │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │   Phase 2 — Novelty check    │
                       │   arXiv + Semantic Scholar   │
                       │   + Tavily literature search │
                       │   → "novel" / "incremental" /│
                       │     "well-studied"           │
                       └──────────────┬───────────────┘
                                      │
                       ┌──────────────▼───────────────┐
                       │   Phase 3 — LangGraph        │
                       │   protocol pipeline          │
                       └──────────────┬───────────────┘
                                      │
        ┌──────────────┬──────────────┼──────────────┬──────────────┐
        ▼              ▼              ▼              ▼              ▼
  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
  │BIOLOGIST │ → │ CHEMIST  │ → │ TIMELINE │ → │  BUDGET  │ → │VALIDATOR │
  │  (LLM)   │   │  (LLM +  │   │  (rules) │   │  (rules) │   │  (LLM)   │
  │          │   │  Tavily) │   │          │   │          │   │          │
  └──────────┘   └──────────┘   └──────────┘   └──────────┘   └──────────┘
```

State flows left-to-right. Each node returns only its delta and LangGraph
merges it into `ProtocolAgentState`.

### The five agents in detail

#### 1. Biologist — *Protocol design*

- **Type:** LLM (`gpt-4o`, structured Pydantic output via
  `BiologistOutput`).
- **Prompt:** `agent_biologist.yaml`.
- **Inputs:** hypothesis, question analysis, **real literature snippets**
  fetched in parallel from:
  - `protocols.io`, `bio-protocol.org`, `nature.com`, `jove.com`,
    `openwetware.org` (via Tavily).
  - arXiv methods papers.
  - Semantic Scholar.
- **Output:** numbered protocol steps with materials, critical notes,
  safety precautions and a list of reference DOIs/URLs the LLM actually
  used.
- **Why this matters:** the LLM is forced to ground every step in a real
  cited source — DOI hallucination drops to near-zero.

#### 2. Chemist — *Materials sourcing*

- **Type:** LLM (`gpt-4o`) + multi-stage Tavily product search.
- **Prompt:** `agent_chemist.yaml`.
- **Pipeline:** for every material the LLM proposes, the Chemist runs a
  4-stage lookup (`product_search.py`):
  1. **Categorise** the item (animal, cell line, antibody, reagent,
     consumable, equipment, software, chow).
  2. **Targeted Tavily search** restricted to that category's
     supplier domain whitelist
     (e.g. mice → criver.com, jax.org, envigo.com; antibodies →
     abcam.com, cellsignal.com, biolegend.com).
  3. **Unrestricted web fallback** if the targeted search yielded no price.
  4. **LLM-estimated price** as the absolute last resort
     (clearly tagged "Estimated price …").
- **Output:** materials list with catalog # / supplier / unit cost /
  total / supplier-website URL.
- **Why this matters:** the user can click a catalog # and arrive at a
  live "Add to basket" page on the actual supplier — the budget table
  is procurement-ready, not theoretical.

#### 3. Timeline — *Scheduling*

- **Type:** **deterministic rule engine** (no LLM).
- **Logic:** `domain → 10/12/14-week phase template`. Phase tasks are
  templated from the question analysis (techniques, organism) for
  context.
- **Why this is rule-based, not LLM-based:** when this was an LLM call,
  literature snippets shifted between runs, so week counts drifted
  (6 → 8 → 10 wk) and the personnel cost downstream drifted with them.
  A fixed template guarantees the same hypothesis always yields the
  same timeline.
- **Output:** ordered phases with start/end weeks and a list of tasks
  per phase, plus `timeline_total_weeks` (consumed by the Budget agent).

#### 4. Budget — *Cost estimation*

- **Type:** **deterministic rule engine** (no LLM).
- **Cost rules** (UK academic averages, all GBP):
  - Postdoc: £40/hr × 12 hr/wk × `timeline_total_weeks`.
  - Animal housing: £3/day × `n_animals` × days.
  - Core facilities: £250/session × (4 baseline + 3 per technique).
  - Equipment rental: capped at £2,500 per project.
  - Reagents: domain-driven planning estimate (NOT chemist's live total
    — see next bullet).
  - Contingency: 10 % of subtotal.
- **Why decoupled from the Chemist's totals:** the Chemist's number is
  a *live shopping list* that varies per run because Tavily prices
  fluctuate. Budgeting needs a *stable planning estimate*, so the two
  are intentionally separate. The UI surfaces both: planning budget
  (Budget agent) and procurement-ready list (Chemist agent), in one
  combined "Budget & Materials" tab.
- **Output:** line items grouped by category, with a recomputed total.

#### 5. Validator — *QC + falsifiability*

- **Type:** LLM (`gpt-4o`).
- **Prompt:** `agent_validator.yaml`.
- **Output:** success metrics (statistical test, effect size threshold,
  sample-size justification) and failure criteria. Pre-registered before
  the experiment runs, so the science is falsifiable.

### Other technical nuts and bolts worth a mention

- **LLMService** — single entry point for every LLM call; loads YAML
  prompt configs (`backend/app/resources/prompts/*.yaml`) and enforces
  Pydantic structured outputs so we never parse free-form text.
- **TavilyService** — single entry point for every external web search
  (literature, supplier prices, equipment). Domain whitelists per
  use-case live in one place.
- **Caching** — Redis caches Tavily and Semantic Scholar results so
  repeated demos don't burn API credits.
- **Storage** — MongoDB stores questions, protocols and
  per-section feedback; supports versioned re-generation.
- **Resilience** — if any one agent node fails, the others still run and
  the UI surfaces an `agent_errors` banner (partial degradation, not
  total failure).
- **Reproducibility** — LLM calls use `temperature=0`, `seed=42`,
  `top_p=1.0`. The same hypothesis returns the same protocol on
  re-generation, which matters for scientific defensibility.
