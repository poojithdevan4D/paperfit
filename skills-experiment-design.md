---
name: experiment-design
description: Turn a candidate method into a controlled experiment with a falsifiable claim, the right baseline, an explicit cost, and a stop rule. Use when asked what to run next, to plan or design an experiment, to prioritise ideas, or to check whether a proposed comparison is confounded. Produces research/experiments/<name>.md.
---

# Experiment design

The job is not to plan a run. It is to plan a run **whose result means something
regardless of how it comes out**.

## Start from the claim, not the method

Write the claim first, as one falsifiable sentence with a number:

> "Configuration X reaches <=Y on <metric> at <cost>, versus <baseline>'s Z."

Then immediately write what would refute it. If no outcome would change anyone's mind,
the experiment is not worth GPU time — say so and stop. This check kills more bad
experiments than anything else here.

## The baseline is the experiment

A number with no comparison is not a result. Before designing anything, name:

- **The control** — the current best, run under *identical* conditions. Same data, same
  eval protocol, same seed policy, same hardware. Prefer a control measured in this
  project over one quoted from a paper; published numbers usually differ in conditions
  you cannot see.
- **The one variable that changes.** Exactly one. If two things differ, the result
  cannot be attributed, and the run has to be repeated to be usable.

When an existing comparison differs in more than one variable, say so plainly and
propose the de-confounding run. That is often more valuable than a new idea.

## Choose the metric the project actually cares about

Read `RESEARCH_CONTEXT.md` for which metrics have been shown to correlate with the
project's real goal, and which have been shown NOT to.

A cheap proxy is only worth using if its *ranking* has been validated against the real
metric on this project's own data. If it hasn't, either validate it first or measure
the real thing. Optimising a proxy nobody has checked is how projects spend months
improving a number that does not matter.

Report the metric that decides, plus enough secondary numbers to explain the outcome.

## Cost, honestly

Estimate before proposing:

- wall-clock, from a measured rate in the context or a prior run, with the arithmetic shown
- peak memory against the hardware ceiling, with the headroom stated
- whether it fits the project's per-run budget

Rank candidates by **defensibility per unit cost**, not by novelty or excitement. A
two-hour run that settles an open question beats a two-day run that might produce a
better number.

## Sequence: cheap disqualifiers first

Order the plan so the runs most likely to kill the idea come first and cheapest. If a
five-minute check can invalidate the whole direction, that check is step one.

State the **stop rule** explicitly: what result at each stage means abandon, and what
means continue. Deciding this in advance is what stops a dead idea absorbing a week.

## Respect what is already settled

Cross-check the plan against the context's closed questions and constraints. Proposing
something already ruled out — or forbidden by a hardware, licence or regime constraint
— wastes the reader's trust as well as their time.

If the project has a mandatory gate (for example, reproducing a published number before
trusting a novel configuration), the plan must satisfy it before anything else.

## Output

Write `research/experiments/<name>.md`:

```markdown
# <name>
claim: <one falsifiable sentence with a number>
refuted if: <specific outcome>
cost: <wall-clock + memory, with arithmetic>
priority: <defensibility / cost, versus the alternatives>

## Baseline
<what it is compared against, and why that control is valid here>

## Variable
<the single thing that changes; what is held fixed>

## Protocol
1. <step> -> stop rule: <what result means abandon>
2. ...

## Metrics
primary: <the one that decides>
secondary: <what explains the outcome>

## Threats to validity
- <confound, sample size, single seed, calibration/eval overlap>

## Run
<exact command>
```

## Traps

- **Single seed reported as a finding.** One run is a hypothesis. Say so, or plan the
  repeats.
- **Calibration and evaluation on the same data.** Inflates results; note it if
  unavoidable and never compare such a number against one measured cleanly.
- **Two variables at once.** The most common way a run has to be thrown away.
- **Winner's curse.** The best of many configurations is optimistically biased.
  Re-measure the winner independently before claiming it.
- **Optimising a proxy.** See the metric section. This is the expensive mistake.
- **No stop rule.** Without one, a dead idea consumes budget indefinitely.
