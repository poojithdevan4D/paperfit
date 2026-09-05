# Contributing

The most useful contribution is **not code**.

## Add a profile for your field

`paperfit` has no domain knowledge. Everything specific lives in a profile. Every
profile added makes the tool immediately usable by everyone else in that field.

```bash
paperfit init --out profiles/community/<your-field>.yaml
# use it for a week, fix what annoys you
```

Then open a PR. A good profile:

- describes a **real** setup, with measured numbers rather than guesses
- carries honest `evidence:` strings — they are shown to whoever reads a verdict
- includes at least one `closed_questions` entry with an `exclude_if`, because
  that is the mechanism that prevents the commonest false reject

**Fields we have nothing for yet:** bioinformatics, materials science, HPC/systems,
computer vision, NLP-on-a-laptop, economics, computational chemistry, climate.

If you write one, you are the first person to make the tool work for that field.

## Report a wrong verdict

The single most valuable bug report. Include:

```
paper:    <id, DOI, URL or attached PDF>
profile:  <your yaml, or the example you used>
expected: reject | review, and why
got:      what it said
```

Every rule change we have made came from exactly this. Two examples now in the
test suite:

- a paper rejected because a term appeared only in its **bibliography**
- a paper rejected for a technique it explicitly **criticises** and does not use

Both were found by running the tool on a field it had not been designed against.

## Add a source

`paperfit/sources.py` resolves an identifier to text. Adding a route means one more
community stops having to ask "will it cover my papers?".

Missing: **OpenReview**, **ACL Anthology**, **bioRxiv/medRxiv**, **SSRN**,
**institutional repositories**, **Zotero import**.

A route is one function returning a `Paper`. Look at `from_europepmc` for the shape.

## Code

```bash
git clone <repo> && cd paperfit
python3 -m venv .venv && ./.venv/bin/pip install -e ".[dev,retrieval]"
./.venv/bin/python -m pytest
```

House rules:

1. **A rule change needs a test.** Prefer one built from a real paper that was
   judged wrongly — those are the tests that have caught regressions.
2. **No network in tests.** They must run offline, in under two seconds.
3. **Rules over models.** If something can be decided deterministically, decide it
   deterministically. The tool being free and auditable is the point.
4. **Every fact carries its quote**, and quotes are verified against the source.
   A claim the user cannot check in ten seconds does not belong in the output.

## What this project will not become

Saying no keeps it useful:

- **Not a quality judge.** `REVIEW` means "nothing blocks this", never "this is good".
- **Not a summariser.** Plenty of those exist.
- **Not dependent on a paid API.** Optional layers may use one; the core never will.

## Scope of a good first PR

Small and self-contained. Some that would genuinely help are listed in
[`GOOD_FIRST_ISSUES.md`](GOOD_FIRST_ISSUES.md).
