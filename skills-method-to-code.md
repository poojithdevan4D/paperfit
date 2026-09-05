---
name: method-to-code
description: Turn an extracted paper method into a minimal, locally-verified implementation against the project's existing interfaces, without executing anything expensive. Use when asked to implement a paper, write code for a method, reproduce a technique, or prepare an experiment to run. Produces code plus a verification report and an exact run command.
---

# Method to code

Produce an implementation the user can run, and be honest about exactly how far it
has been verified.

## The rule

**Never report that code works because it looks right.** Report what you ran and what
it printed. A model's confidence that an implementation is correct is worth nothing;
an executed test is worth everything.

Three states, and say which one you are in:
- `VERIFIED: <test> -> <result>` — you executed it and saw the output
- `UNVERIFIED` — written but not run, and why not
- `CANNOT VERIFY HERE` — needs resources this session must not use

## Cost discipline

Verify in this order and stop as soon as something fails:

1. **Static** — does it parse and import? Do the APIs referenced actually exist?
2. **Toy tensors on CPU** — shapes, dtypes, finiteness, and the method's defining
   invariant (see below). Milliseconds, catches most errors.
3. **Small real fixture on CPU** — one layer, one batch, tiny model.
4. **Anything requiring the expensive accelerator** — do NOT run. Emit the command.

Most implementation errors die at step 2. Reaching for expensive compute to find a
shape bug is the single most wasteful thing this skill can do.

## Check the invariant, not just the absence of a crash

Code that runs is not code that is correct. Every method has a property that must hold
if it was implemented at all; test that property explicitly.

Examples of the shape of such a check:
- a quantiser must actually emit the claimed number of distinct levels per scaling group
- a rotation must be orthogonal, and must leave the layer's function unchanged before
  quantisation is applied
- a packing format must round-trip to the stated error
- a sparsity method must hit the stated sparsity

Write the invariant test **before** the implementation is trusted. If the paper states
a number (an error bound, a bit budget, a sparsity ratio), reproduce that number on toy
data and compare.

## Reuse before writing

Read the project's existing code first and conform to it. A new implementation that
does not fit the existing interface cannot be compared against existing results, which
defeats the purpose.

Specifically look for: the existing verifier or test helpers, the interface the method
must satisfy, and the way prior methods were registered. Prefer the smallest diff that
adds the method to the existing structure.

If an official implementation exists and its licence is compatible, port from it rather
than reimplementing from the paper. Paper pseudocode routinely omits the detail that
makes the method work; the repo has it. Record the commit you ported from.

## Verification report

State plainly:

```
Implementation: <file>
Ported from: <repo@commit> | reimplemented from <paper section>

VERIFIED
- parses/imports              -> ok
- <invariant test>            -> <actual measured value vs expected>
- toy forward, CPU            -> <shapes, finite, matches reference to <tol>>

NOT VERIFIED
- <what needs the accelerator, and why it cannot be checked here>

Run it yourself:
  <exact command>
Expected wall-clock: <estimate, with the reasoning>
```

## Traps

- **Hallucinated APIs.** Small models invent plausible library functions. Every
  non-obvious call must be checked against the installed version, not assumed.
- **Silent transposition.** Weight layouts differ between frameworks and layer types.
  A transposed weight often still runs and produces finite, wrong output.
- **Plausible-but-wrong output.** Correct shape, no NaN, and completely wrong values is
  the normal failure mode for quantisation and kernel work. This is why the invariant
  test exists.
- **Copying the paper's hyperparameters unexamined.** Repos frequently ship values that
  differ from the paper, and the repo's are usually the ones that were actually run.
- **Scope creep.** Implement the method under test and nothing else. Extra
  "improvements" make the result uninterpretable.
