---
name: benchmark-honesty
description: Produce comparisons that survive scrutiny. Use when measuring speed, memory, accuracy or quality against a baseline, when writing up results, when a speedup or improvement number looks large, or when reading someone else's reported numbers. Covers baseline choice, matched conditions, what to report, and the specific ways benchmark numbers mislead.
---

# Benchmark honesty

A number without a comparison is not a result, and a comparison against the
wrong thing is worse than no comparison — it produces confident, wrong decisions.

## The baseline decides everything

Before measuring, name what you are comparing against and why it is the right
choice. The failure mode is almost never bad measurement; it is a baseline that
was easy rather than fair.

**Signs the baseline is too weak:**
- It is the unoptimized default of a general-purpose framework, while your
  system is hand-tuned.
- It is a version or configuration nobody actually deploys.
- It was chosen because it was already installed.
- The margin is enormous. A 50x speedup usually measures "tuned versus untuned",
  not "our approach versus theirs".

**The right baseline is the thing a competent person would otherwise use.** If a
mature, widely used alternative exists, that is the comparison, even when it is
harder to set up and less flattering.

Prefer a baseline you measured yourself on your own hardware over one quoted
from a paper. Published numbers come with conditions you cannot see.

## Match the conditions, or say you did not

Everything except the variable under test must be identical: same hardware, same
data, same precision, same batch size and sequence length, same warmup, same
measurement window, same software versions.

If something could not be matched, state it plainly next to the number. A caveat
costs a sentence; a reviewer finding the confound costs credibility.

**One variable at a time.** When two things differ, the result cannot be
attributed, and the run has to be repeated to be usable. If an existing
comparison differs in more than one variable, the de-confounding run is often
more valuable than a new idea.

## Measurement mechanics

- **Warm up.** First iterations include compilation, allocation and cache
  effects. Discard them, and say how many.
- **Repeat.** Report a median and a spread, not one number. A single measurement
  is a sample, not a result.
- **Synchronise** before stopping the timer on any asynchronous device, or you
  are timing the queue, not the work.
- **Measure at the level you claim.** End-to-end throughput and kernel latency
  are different claims. Do not use one to support the other.
- **Report the regime.** Batch size, sequence length and concurrency change
  conclusions completely. A batch-1 result says nothing about serving.

## What to report

Always: hardware, software versions, the exact configuration, the baseline and
why it was chosen, warmup and repeat counts, and the spread.

Report the metric that decides alongside the metrics that explain. If a cheap
proxy is used in place of the real objective, say so — and only trust it if its
*ranking* has been validated against the real metric on your own data. Optimising
an unvalidated proxy is how months get spent improving a number that does not
matter.

State the axes where you lose. A comparison that reports only favourable axes
reads as marketing, and one unfavourable axis discovered by a reader destroys
trust in the favourable ones.

## Reading other people's numbers

Ask: what is the baseline, and is it strong? What conditions produced this? What
is *not* reported — and is the omission convenient? Does the headline number come
from the mechanism they are claiming credit for, or from an engineering
difference that would benefit the baseline equally?

An accuracy paper that never measures cost, or a speed paper that never measures
quality, has told you half of something.

## When the result is bad

Report it. A negative result measured under fair conditions is a real
contribution and protects everyone from repeating the work. Rewriting the
comparison until the number improves is the one failure this skill exists to
prevent.
