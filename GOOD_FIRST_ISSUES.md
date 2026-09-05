# Good first issues

Each of these is real, small, and independently useful. None require understanding
the whole codebase.

---

### 1. Add an OpenReview source route
**difficulty:** small · **file:** `paperfit/sources.py`

ICLR/NeurIPS papers and their reviews live on OpenReview and are not covered.
Add `from_openreview(query)` returning a `Paper`. Their API is public and key-less.
Follow the shape of `from_europepmc`.

---

### 2. Add bioRxiv / medRxiv
**difficulty:** small · **file:** `paperfit/sources.py`

Biology and medicine preprints. Free API, full text available for many records.
Closes a large coverage gap for life-science users.

---

### 3. `--file` input for bulk triage
**difficulty:** small · **file:** `paperfit/cli.py`

Right now identifiers are passed on the command line. People have 200 papers, in a
`.bib` file or a folder of PDFs. Accept `--file refs.bib` and `--dir ./pdfs/`.

---

### 4. `paperfit why <paper>` — explain a verdict fully
**difficulty:** small · **files:** `paperfit/cli.py`, `paperfit/constraints.py`

Currently only the *first* blocking rule is shown. Print every rule that was
checked, whether it fired, and the evidence. Builds trust, especially when the
tool is wrong.

---

### 5. Surface confidence on a verdict
**difficulty:** small · **file:** `paperfit/constraints.py`

`_term_verdict` already distinguishes `strong` from `weak` evidence, but the CLI
does not show it. A `REJECT` backed by an abstract statement should read
differently from one backed by a single passing mention.

---

### 6. Detect "we do NOT use X"
**difficulty:** medium · **file:** `paperfit/sections.py`

`classify_match` handles contrastive framing (`unlike`, `however`, `limits`) but
not explicit negation: *"we do not quantize activations"* is currently read as
ownership. Add negation detection, with a test.

---

### 7. Zotero / BibTeX export
**difficulty:** medium · **file:** new `paperfit/export.py`

Export the survivors to `.bib` so they drop straight into a reference manager.
Screening is only useful if the output goes where the writing happens.

---

### 8. Stopping rule for a screening session
**difficulty:** medium · **file:** `paperfit/rank.py`

ASReview uses statistical stopping rules — "you have probably found everything
relevant, stop". Implement one over the ranker's ordering, so a sweep has a
defined end instead of running forever.

---

### 8b. `paperfit watch` — only what is new since last run
**difficulty:** small · **file:** `paperfit/cli.py`

`hunt` re-reports the same papers every time. Record the last sweep date in the
ledger and default `--since` to it, so a weekly run shows only genuinely new work.

---

### 8c. Better query generation for `hunt`
**difficulty:** medium · **file:** `paperfit/hunt.py`

Queries are currently the profile's interest terms, paired with the field name.
That works but is crude. Ideas: use the titles of papers already accepted, expand
with synonyms, or drop queries that keep returning off-topic results.

---

### 9. A profile for a field we do not cover
**difficulty:** small, and the most valuable · **file:** `profiles/community/`

See `CONTRIBUTING.md`. Bioinformatics, materials science, HPC, computer vision,
economics, computational chemistry — all empty.

---

### 10. Better `train_tokens_per_sec` guidance
**difficulty:** small · **file:** `paperfit/init_profile.py`

This one number drives every cost conversion, and `init` currently supplies a
generic default. Add a short guide, or a helper that measures it, so people do
not silently base every verdict on a guess.
