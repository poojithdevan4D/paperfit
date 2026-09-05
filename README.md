# paperfit

**Stop reading papers you can't run.**

You find a promising paper. Two hours later you discover it needs 8 A100s, or 10
billion training tokens, or a licence you can't ship. `paperfit` tells you that in
five seconds, with the sentence from the paper that proves it.

```
$ paperfit 2601.07892

REJECT   10.00B tokens at 5,000 tok/s is ~23.1 days here; budget is 48h
         > "For quantization-aware training, we utilize 10B tokens..."
```

No API key. No subscription. No GPU.

---

## Try it

```bash
pip install paperfit
paperfit demo
```

`demo` runs on three real papers, offline, with no setup. Then:

```bash
paperfit init          # six questions -> your own profile
paperfit hunt          # go find papers that fit
```

## The three things it does

**1. Judge a paper you have**

```bash
paperfit 2601.07892                        # arXiv id
paperfit 10.1038/s41586-021-03819-2        # any DOI
paperfit "Attention Is All You Need"       # a title
paperfit ./downloads/paper.pdf             # a local PDF
```

**This is not an arXiv tool.** Measured across nine publishers, by DOI:

| publisher | result |
|---|---|
| Nature, Science, Springer, PLOS | **full text** |
| IEEE, ACM | **full text** — via the arXiv preprint of the same paper |
| Elsevier, Oxford UP, Wiley | abstract |

Six of nine give complete full text; the rest resolve to an abstract, which the tool
labels on screen. Four routes are tried cheapest-first — OpenAlex (~250M works, every
discipline), arXiv, Europe PMC, and Crossref — so a paper that is closed at one is
usually open at another.

If you have institutional access, hand it the PDF and it reads that instead.

**2. Find papers you don't have**

```bash
paperfit hunt --since 2025
```

It builds the searches from your profile and sweeps OpenAlex (~250M works, every
field), arXiv and Europe PMC. You get back only what is both on-topic and runnable.

**3. See what it would take to reproduce**

```bash
paperfit repro 2601.07892
```

```
reproducible: PARTIAL
  yes  code             github.com/... (Apache-2.0)
   NO  hardware         hardware unstated — you cannot tell whether it fits your machine
   NO  learning rate    never given — the commonest thing you must guess
  yes  seeds            "averaged over three independent runs"
```

Then record what actually happened when you tried:

```bash
paperfit repro 2601.07892 --record
```

Those records go in `registry/reproductions.yaml`. **Negative results are the most
valuable entries** — papers report successes, nobody reports the six weeks that went
nowhere. One paragraph from you can save a stranger a month.

**4. Remember, so nothing is read twice**

```bash
paperfit report          # what you screened, and why things were excluded
paperfit reopen hardware # what became possible now that your hardware changed
```

That last one is the trick nothing else does. Every rejection records *which*
constraint caused it, so buying a GPU tells you which papers just came back to life.

---

## Your profile

One file. It says what you have and what you have ruled out.

```yaml
hardware:
  gpus: 1
  vram_gb: 24
  train_tokens_per_sec: 5000     # measure this — every cost estimate uses it

budgets:
  max_wall_clock_hours: 48
  max_gpu_count: 1

licences:
  forbidden: ["CC-BY-NC", "non-commercial"]

interests:
  strong: ["post-training quantization", "calibration"]
```

`paperfit init` writes one for you. The full version has more options, all optional.

**Two tips that matter:**

- **Measure `train_tokens_per_sec`.** Every "this would take three weeks" comes from it.
- **Use multi-word interests.** `post-training quantization` identifies a field.
  `calibration` also matches EEG studies and impact mechanics.

---

## Why you can trust it

**Every fact comes with its quote, and every quote is checked against the source.**
If it's wrong, you see that in ten seconds.

It also knows the difference between a paper *using* something and *mentioning* it:

- **References are stripped.** A term in a bibliography is someone else's work.
- **Criticism isn't usage.** *"prior work has been constrained to teleoperation,
  which limits usage"* is not a paper that uses teleoperation.
- **Contradictions win.** A paper mentioning 4-bit activations but stating it is
  `weight-only` is discussing, not doing.

Each of those exists because it caught a real paper being wrongly rejected.

---

## What it does *not* do

- **It doesn't judge quality.** `REVIEW` means "nothing blocks this", not "this is
  good". You still read the survivors.
- **It doesn't summarise papers.** Plenty of tools do.
- **It can't read paywalled papers** without the PDF. It says so when that happens.

---

## Any field

The engine has no domain knowledge — it all lives in your profile. Two examples ship
with it: LLM quantization, and a robotics lab with no physical robot. The robotics one
exists because "works for any field" is easy to claim and easy to get wrong.

## Contributing

The most useful contribution is **a profile for your field** — ten minutes, and it
makes the tool work for everyone else in that field.

The second is **a wrong verdict**. Every rule in here came from one.

See [CONTRIBUTING.md](CONTRIBUTING.md) · [good first issues](GOOD_FIRST_ISSUES.md)

## Commands

| | |
|---|---|
| `paperfit <paper>` | judge a paper |
| `paperfit hunt` | find papers that fit |
| `paperfit repro <paper>` | what's missing to reproduce it |
| `paperfit init` | make your profile |
| `paperfit demo` | see it work, no setup |
| `paperfit report` | screening summary |
| `paperfit reopen <rule>` | what your constraint change unlocked |
| `paperfit rank` | queue ordered by what you've kept before |
| `paperfit check` | ledger integrity |

## Tests

```bash
pytest      # 54 tests
```

Apache-2.0.
