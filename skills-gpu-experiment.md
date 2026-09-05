---
name: gpu-experiment
description: Run an experiment on a scarce or shared GPU without wasting it or disrupting other users. Use when about to launch training, quantization, evaluation, or benchmarking on a GPU, when a run failed partway, or when deciding whether a job fits in available memory. Covers preflight, capacity arithmetic, ordering cheap checks first, logging, and recovering from an interrupted run.
---

# GPU experiment

On a shared or single-GPU setup, the scarce resource is not your time — it is the
card. Every rule here exists to avoid discovering a bug after an hour of compute.

## Before anything runs

**1. Is the GPU actually free?**

Check used *and* total memory, and what else is running. A desktop machine idles
with several GB consumed by the display and applications; a threshold written
against "used < 500MB" will skip every run forever. Gate on **free** memory
against what the job needs, not on used memory against zero.

If the card is busy, **wait and retry** rather than aborting the experiment.
Someone else's job finishing is normal; losing your queued work to it is not.

**2. Does it fit?**

Do the arithmetic before launching, and write it down:

```
weights + gradients + optimizer state + activations + fragmentation headroom
```

Optimizer state is the one people forget: plain Adam holds two fp32 moments per
parameter. If the arithmetic says it does not fit, it does not fit — changing
the batch size after an OOM twenty minutes in is the expensive way to learn this.

**3. Will you be able to tell what happened?**

Redirect to a log file *before* starting, not after. A long run with no log
cannot be diagnosed, only repeated. Record the exact command, the commit, and
the configuration alongside the output.

## Order the work so failures are cheap

Run the checks most likely to fail, first and smallest:

1. **Import and construct** — does the model build, do the shapes agree? Seconds, on CPU.
2. **One batch, one step** — does a forward and backward complete, is the loss finite? Seconds.
3. **A few dozen steps** — is the loss moving in the right direction?
4. **The full run.**

Most failures are shape errors, dtype mismatches, missing files and OOM. All of
them surface in the first two stages. Reaching stage 4 to find a stage 1 bug is
the single most wasteful thing that happens on a GPU.

If the codebase already contains a smoke test or single-layer harness, use it
rather than writing a new one. Repositories usually have one and it is usually
faster than anything written fresh.

## While it runs

- Watch the first logged steps before walking away. A run that is already
  diverging will still be diverging in an hour.
- Log a metric that would reveal silent failure — gradient norm, a weight
  statistic, throughput — not just the loss.
- Guard against NaN/Inf explicitly and stop early. A run that goes non-finite at
  step 50 and continues to step 5000 has wasted everything after step 50.

## When it fails

Read the log before changing anything. The common causes, in order of frequency:
out of memory, a shape or dtype mismatch, a missing file or checkpoint, a
non-finite loss, and a version mismatch between the installed toolkit and the
hardware.

Distinguish **infrastructure failure** from **method failure**. "The GPU was
busy" and "the learning rate was too high" require completely different
responses, and treating the first as if it were the second leads to weakening a
method that was never actually tested.

## Reporting

State what you ran, on what hardware, for how long, and what the numbers were.
Include peak memory — the next person needs to know whether it fits for them.
Never report a result without the conditions that produced it.

## Sharing the machine

- One heavy job at a time unless you know the memory arithmetic for both.
- Do not kill processes you cannot attribute. Ask.
- Leave the card as you found it: free the memory, remove scratch files.
