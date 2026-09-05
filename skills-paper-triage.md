---
name: paper-triage
description: Fetch a paper (arXiv id, URL, or search query), extract its actual method with verbatim supporting quotes, and issue a relevance verdict against the local RESEARCH_CONTEXT.md. Use when asked to read/triage/assess a paper, find papers on a topic, decide whether a method is worth trying, or update the paper ledger. Produces research/papers/<id>.md.
---

# Paper triage

Turn a paper into a decision: **adopt / reject / test-later**, with evidence a human
can check in ten seconds.

## The rule that makes this trustworthy

**Every factual claim in the note carries a verbatim quote from the paper.**

A language model paraphrasing an equation is a guess. A quote is checkable. If you
cannot find a quote supporting a claim, the claim does not go in the note — write
`NOT STATED` instead. Never fill a gap with what the method "probably" does.

Mark anything you reasoned rather than read as `INFERRED:`. A note that says
"INFERRED: this needs ~10B tokens" is useful. A note that silently asserts it is a trap.

## Before reading anything: load the context

Read `RESEARCH_CONTEXT.md` in the project root. It defines who is asking and what
they can act on. Without it every verdict is generic and worthless.

You need from it: hardware ceiling, regime (what training is even possible), licence
policy, closed questions, and the existing paper ledger.

**Check the ledger first.** If the paper is already there, do not re-read it — report
the existing verdict and stop. Re-reading known papers is the main way this wastes time.

## Retrieval — deterministic, not model-generated

Never recall a paper from memory. Fetch it.

- arXiv metadata: `http://export.arxiv.org/api/query?id_list=<id>` or
  `search_query=all:<terms>&max_results=N&sortBy=submittedDate`
- Abstract is enough for a *reject*. It is **not** enough for an *adopt* — the
  conditions that decide feasibility (token budgets, GPU counts, what the ablation
  actually held fixed) live in the body and appendix.
- For a promising paper, fetch the full text: `arxiv.org/abs/<id>` → HTML if present
  (`arxiv.org/html/<id>`), else the PDF.
- Always try to find the official repo, and record its **licence**. A method the
  project cannot legally ship is a reject regardless of its numbers.

If retrieval fails, say so and stop. Do not substitute recollection.

## The four gates, in order

Stop at the first failure — do not keep reading a paper that is already disqualified.

1. **Already known?** In the ledger → report and stop.
2. **Licence.** Incompatible with the project's policy → reject, record the licence.
3. **Regime.** Does it require training the project cannot run (pretraining, large
   token budgets, multi-GPU)? Convert the requirement into *local* cost using the
   context's hardware line, and state the arithmetic. "10B tokens would take about three weeks on our GPU" is
   a decision; "requires substantial compute" is noise.
4. **Closed question.** Does it re-open something the context marks settled? Reject and
   name the closed item — unless the paper presents evidence that directly contradicts
   the reason it was closed, which is worth flagging loudly.

## What to extract

- **Mechanism** — what it actually does, in 3-6 bullets, each with a quote. Not the
  abstract's summary of itself.
- **The equations** that define the method, verbatim.
- **Reported numbers** — model, metric, value. Copy exactly; never round or convert.
- **Conditions** — what hardware, how many tokens, what calibration set, what baseline.
  These decide whether the numbers transfer.
- **What the paper does NOT report.** Often the most useful section: an accuracy paper
  that never measures inference cost, an ablation missing the obvious control. Gaps are
  where the project's own contribution can go.

## Output

Write `research/papers/<arxiv-id-or-slug>.md`:

```markdown
# <title>
id | authors | venue/date | repo | LICENCE
verdict: adopt | reject | test-later
one-line reason: <the single fact that decided it>

## Mechanism
- <claim>  > "<verbatim quote>"

## Equations
<verbatim>

## Reported numbers
| model | metric | value | conditions |

## Cost here
<arithmetic against this project's hardware>

## Not reported
- <gap>

## Relevance to us
<2-4 bullets tied to specific context items — open questions, constraints, prior results>
```

Then append one line to the ledger in `RESEARCH_CONTEXT.md`:
`<name> | <id> | verdict | <reason>`

## Traps

- **The abstract oversells.** Conditions in the body routinely disqualify a method the
  abstract makes sound perfect. Never adopt on an abstract.
- **Reported baselines are often weak.** Check what they compared against before
  believing a margin.
- **A number without its conditions is unusable.** Perplexity on a different calibration
  set, or accuracy under a different eval protocol, is not comparable.
- **Bit-width claims are frequently wrong.** "1.58-bit" often excludes scales, masks or
  metadata. Compute the real budget from what the format stores.
- **Do not rank by novelty.** Rank by what the project can act on, at its cost ceiling,
  and defend afterwards.
