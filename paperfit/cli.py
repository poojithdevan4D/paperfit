#!/usr/bin/env python
"""paperfit — feasibility triage for research papers.

Answers what search engines and screening tools do not: *can I actually run
this, given what I have?*

  paperfit triage 2601.07892 2608.01078 --profile profiles/mine.yaml
  paperfit reopen hardware            # what became viable after a hardware change
  paperfit report                     # PRISMA-style screening summary
  paperfit rank                       # queue ordered by learned relevance
  paperfit check                      # ledger integrity
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paperfit.constraints import Profile, evaluate           # noqa: E402
from paperfit.facts import extract, verify_quotes            # noqa: E402
from paperfit.ledger import Entry, Ledger                    # noqa: E402
from paperfit.rank import RelevanceRanker                    # noqa: E402
from paperfit.sources import ARXIV_RE, DOI_RE, resolve       # noqa: E402

PAPERS = ROOT / "papers"
DEFAULT_PROFILE = ROOT / "profiles" / "example-llm-quantization.yaml"
DEFAULT_LEDGER = ROOT / "ledger.jsonl"


def _slug(ident: str) -> str:
    """Stable, filesystem-safe key for any identifier.

    Must NORMALISE, not just sanitise: the same paper given as an arXiv id, an
    arXiv URL, or a DOI must land on one key, or it gets triaged twice and the
    ledger disagrees with itself.
    """
    import hashlib
    s = ident.strip().replace("arXiv:", "").strip()

    # any arXiv reference -> the bare id
    if "arxiv.org" in s.lower() or ARXIV_RE.fullmatch(s):
        m = ARXIV_RE.search(s)
        if m:
            return m.group(1)

    # any DOI reference -> the bare doi, lowercased
    m = DOI_RE.search(s)
    if m:
        return "doi-" + re.sub(r"[^a-z0-9.]+", "-", m.group(1).lower()).strip("-")

    if s.lower().endswith(".pdf"):
        return "pdf-" + re.sub(r"[^A-Za-z0-9._-]+", "-", Path(s).stem)[:50]

    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", s).strip("-")[:60]
    return safe or hashlib.sha1(s.encode()).hexdigest()[:16]


def _load(ident: str):
    """Cached text for any identifier: arXiv id, DOI, URL, PDF path, or title."""
    key = _slug(ident)
    cached = PAPERS / f"{key}.rawtext.txt"
    meta_p = PAPERS / f"{key}.meta.json"
    if cached.exists():
        meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
        return cached.read_text(encoding="utf-8"), meta.get("title", ""), key, meta

    paper = resolve(ident)
    if not paper or not paper.usable:
        print(f"  {ident}: could not retrieve text")
        return None, "", key, {}
    PAPERS.mkdir(parents=True, exist_ok=True)
    cached.write_text(paper.text, encoding="utf-8")
    meta = {"title": paper.title, "source": paper.source, "doi": paper.doi,
            "url": paper.url, "licence": paper.licence,
            "is_full_text": paper.is_full_text}
    meta_p.write_text(json.dumps(meta, indent=2))
    return paper.text, paper.title, key, meta



def _warn_if_unfinished(prof, path) -> None:
    """Say once, up front, that the profile still holds placeholder values —
    rather than letting them surface inside individual verdicts."""
    import yaml as _y
    raw = Path(path).read_text(encoding="utf-8")
    if "PLACEHOLDER" in raw or raw.lstrip().startswith("# EXAMPLE"):
        print("Note: you are using an EXAMPLE profile, so these verdicts are "
              "illustrative.\n      Run `paperfit init` to describe your own setup.\n")


def _profile_or_help(path):
    from pathlib import Path as _P
    if not _P(path).exists():
        sys.exit(f"No profile at {path}\n\n"
                 f"Make one in about a minute:\n"
                 f"    paperfit init\n\n"
                 f"Or see what the tool does first, with no setup:\n"
                 f"    paperfit demo")
    return Profile.load(path)


def cmd_triage(a):
    prof = _profile_or_help(a.profile)
    led = Ledger(a.ledger)
    _warn_if_unfinished(prof, a.profile)
    if a.verbose:
        print(f"profile: {prof.name}")
    for ident in a.paper_ids:
        pid = _slug(ident)
        prior = led.get(pid)
        if prior and not a.force:
            print(f"{pid}  SKIP   already decided: {prior['decision']} "
                  f"({prior['reason'][:60]})")
            continue
        text, title, pid, meta = _load(ident)
        if not text:
            continue
        pf = extract(text, pid, title)
        if not meta.get("is_full_text", True):
            print(f"\n        (abstract only — enough to reject, "
                  f"never enough to adopt)")
        ok, tot = verify_quotes(pf, text)
        v = evaluate(pf, prof, text)

        top = v.blocking[0] if v.blocking else None
        reason = top.reason if top else "nothing blocks this"
        label = title or pid
        print(f"\n{v.decision.upper():7} {label[:66]}")
        print(f"        {reason[:74]}")
        if top:
            print(f'        > "{top.evidence[:88]}"')
        for h in (h for h in v.hits if h.decision == "flag"):
            print(f"        ! {h.reason[:74]}")
        if a.verbose:
            print(f"        [{pid} · score {v.score:.1f} · quotes verified {ok}/{tot}"
                  + (f" · rules {v.blocking_rules}" if v.blocking_rules else "") + "]")

        led.add(Entry(
            paper_id=pid, title=title or pf.title, decision=v.decision, reason=reason,
            blocking_rules=v.blocking_rules,
            constraints=sorted({h.constraint for h in v.blocking}),
            evidence=top.evidence if top else "", score=v.score,
            profile=str(a.profile), source="rules"))
    print(f"\n{len(a.paper_ids)} paper(s) recorded. "
          f"`paperfit report` for a summary, -v for detail.")


def cmd_reopen(a):
    led = Ledger(a.ledger)
    hits = led.reopen(a.changed)
    print(f"\nconstraint(s) changed: {', '.join(a.changed)}\n")
    if not hits:
        print("Nothing re-opens. Every rejection had at least one other cause.")
        return
    print(f"{len(hits)} paper(s) were rejected ONLY because of this:\n")
    for r in hits:
        print(f"  {r['paper_id']:14} {r.get('title') or '(untitled)'}")
        print(f"  {'':14} was: {r['reason'][:88]}")
    print("\nThese are now worth re-reading.")


def cmd_report(a):
    led = Ledger(a.ledger)
    p = led.prisma()
    print(f"""
SCREENING SUMMARY
  records screened   {p['screened']}
  excluded           {p['excluded']}
  carried forward    {p['included']}

EXCLUDED BY REASON""")
    for reason, n in p["excluded_by_reason"].items():
        print(f"  {reason:22} {n}")
    print("""
Every exclusion carries the constraint that caused it and a verbatim quote,
so the screening is auditable and reproducible by a third party.""")


def cmd_rank(a):
    led = Ledger(a.ledger)
    recs = led.all()
    train, kept = [], []
    for pid, r in recs.items():
        t = _text(pid)
        if not t:
            continue
        train.append(t[:20000])
        kept.append(r["decision"] != "reject")
    rk = RelevanceRanker()
    if not rk.fit(train, kept):
        print(f"\nNot enough decisions to learn from "
              f"({len(train)} papers, need {rk.MIN_EXAMPLES}+ with "
              f"{rk.MIN_PER_CLASS}+ of each outcome).")
        return
    print(f"\nlearned from {rk.n_train} decisions. top signals:")
    print("  " + ", ".join(t for t, _ in rk.informative_terms(8)))
    pend = [(p.name.replace(".rawtext.txt", ""), p.name.replace(".rawtext.txt", ""),
             p.read_text(encoding="utf-8")[:20000])
            for p in sorted(PAPERS.glob("*.rawtext.txt"))
            if p.name.replace(".rawtext.txt", "") not in recs]
    if not pend:
        print("\nNo undecided papers in the queue.")
        return
    print(f"\n{len(pend)} undecided, most promising first:\n")
    for r in rk.rank(pend)[:a.limit]:
        print(f"  {r.probability:.3f}  {r.paper_id}")


def cmd_demo(a):
    """Show what the tool does, with no setup and no network.

    Value before configuration: someone should see a real verdict on a real
    paper before deciding whether to invest in writing a profile.
    """
    from paperfit.init_profile import DEMO_NOTE
    demo_dir = Path(__file__).resolve().parent / "demo_data"
    prof = Profile.load(a.profile)
    names = {"alphafold": "AlphaFold (Nature)",
             "sherry": "Sherry: 1.25-bit ternary quantization",
             "ternaryllm": "TernaryLLM"}
    print("\nThree real papers, judged against an example profile:")
    print("  one consumer GPU, 48-hour budget, post-training methods only.\n")
    for f in sorted(demo_dir.glob("*.txt")):
        text = f.read_text(encoding="utf-8")
        pf = extract(text, f.stem)
        ok, tot = verify_quotes(pf, text)
        v = evaluate(pf, prof, text)
        top = v.blocking[0] if v.blocking else None
        print(f"{v.decision.upper():7} {names.get(f.stem, f.stem)}")
        print(f"        {top.reason if top else 'nothing blocks this'}")
        if top:
            print(f'        > "{top.evidence[:82]}"')
        print()
    print("""Every verdict came from rules over quoted facts. No model, no API key.

The third one is the interesting case. It mentions 4-bit activation quantization,
which this profile rules out — but only while criticising prior work, and it says
it is weight-only itself. Simple keyword matching rejects exactly the paper that
fits.

Next:
  paperfit init          describe your own setup   (six questions)
  paperfit hunt          go find papers that fit
  paperfit <arxiv|DOI|title|file.pdf>""")


def cmd_init(a):
    from paperfit.init_profile import build, next_steps
    out = Path(a.out)
    if out.exists() and not a.force:
        sys.exit(f"{out} already exists (use --force to overwrite)")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build(non_interactive=a.defaults), encoding="utf-8")
    print(next_steps(str(out)))


def cmd_hunt(a):
    """Find papers on its own, using the profile as the search brief."""
    from paperfit.hunt import hunt

    prof = _profile_or_help(a.profile)
    led = Ledger(a.ledger)
    known = led.all()

    # If there is decision history, use it to rank what comes back.
    ledger_texts = None
    texts, kept = [], []
    for pid, rec in known.items():
        f = PAPERS / f"{pid}.rawtext.txt"
        if f.exists():
            texts.append(f.read_text(encoding="utf-8")[:20000])
            kept.append(rec["decision"] != "reject")
    # A ranker trained on a handful of decisions is noise, and it outranks
    # the topical score that is actually working. Require real history.
    if len(texts) >= 20 and 3 <= sum(kept) <= len(kept) - 3:
        ledger_texts = (texts, kept)

    print(f"\nprofile: {prof.name}")
    cands, hits, rejected, survivors = hunt(
        prof, a.query, a.limit, a.since, tuple(a.sources), ledger_texts,
        a.min_topical)

    # Drop anything already decided.
    fresh = [h for h in survivors if _slug(h.candidate.ident) not in known]
    seen_again = len(survivors) - len(fresh)

    print(f"{len(rejected)} blocked by your constraints, "
          f"{len(survivors)} relevant and runnable"
          + (f" ({seen_again} already in your ledger)" if seen_again else ""))
    if ledger_texts:
        print(f"ranked by what you have kept before ({len(texts)} decisions)")

    if a.show_rejected:
        print("\nREJECTED (abstract only — the blocking fact was already stated):")
        for h in rejected[:a.show_rejected]:
            print(f"  {h.candidate.title[:64]}")
            print(f"     {h.reason[:88]}")

    print(f"\nWORTH A LOOK — top {min(a.top, len(fresh))} of {len(fresh)}:\n")
    for h in fresh[:a.top]:
        c = h.candidate
        cite = f"{c.cited_by} cites" if c.cited_by else "new"
        print(f"  [{h.score:5.1f}] {c.ident:22} {c.year or '?'}  {cite}")
        print(f"          {c.title[:82]}")
        if h.matched:
            print(f"          matched: {', '.join(h.matched[:4])}")
    if not fresh:
        print("  nothing new — either the sweep found only known papers, or the "
              "profile is too narrow.")
    else:
        ids = " ".join(h.candidate.ident for h in fresh[:5])
        print(f"\nRead the promising ones in full:\n  paperfit triage {ids}")


def cmd_repro(a):
    """What would it take to reproduce this paper — and what will you guess at?"""
    from paperfit.registry import Registry, Reproduction
    from paperfit.repro import assess

    reg = Registry(a.registry)
    for ident in a.paper_ids:
        text, title, pid, meta = _load(ident)
        if not text:
            continue
        rep = assess(text, pid, title)
        print(f"\n{title or pid}")
        print(f"reproducible: {rep.verdict.upper()}\n")
        for s_ in rep.signals:
            mark = "yes" if s_.present else " NO"
            print(f"  {mark}  {s_.name.replace('_', ' '):16}"
                  + (f" {s_.evidence[:52]}" if s_.present else f" {s_.why_it_matters}"))
        if not meta.get("is_full_text", True):
            print("\n  (abstract only — many signals will look missing that are not)")

        prior = reg.for_paper(pid)
        if prior:
            print(f"\n  {len(prior)} reproduction attempt(s) on record:")
            for r in prior:
                print(f"    {r.get('outcome','?'):12} reported {r.get('reported','?')}"
                      f" -> got {r.get('got','?')}")
                if r.get("note"):
                    print(f"    {'':12} {str(r['note'])[:78]}")
        else:
            print("\n  No reproduction attempts on record.")
            print(f"  If you try it, add yours:  paperfit repro {pid} --record")

    if a.record:
        print("\nRecording an attempt. Blank to skip a field.")
        try:
            rep = Reproduction(
                paper=_slug(a.paper_ids[0]),
                outcome=input("  outcome (reproduced/partial/failed): ").strip() or "partial",
                reported=input("  number the paper reports: ").strip(),
                got=input("  number you measured: ").strip(),
                hardware=input("  your hardware: ").strip(),
                note=input("  the honest detail (what surprised you): ").strip(),
                by=input("  your name (optional): ").strip(),
                date=__import__("datetime").date.today().isoformat())
        except (EOFError, KeyboardInterrupt):
            print("\ncancelled")
            return
        reg.add(rep)
        print(f"\nRecorded in {a.registry}. Send it as a PR and it helps everyone "
              f"who reads this paper next.")


def cmd_check(a):
    probs = Ledger(a.ledger).check()
    print()
    if not probs:
        print("Ledger is clean.")
    else:
        print(f"{len(probs)} problem(s):")
        for p in probs[:20]:
            print(f"  - {p}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # Shared flags live on every subparser as well as the top level, so
    # `paperfit 2601.07892 --ledger x` and `paperfit --ledger x 2601.07892`
    # both work. Argument order should never be something to remember.
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--profile", default=str(DEFAULT_PROFILE),
                        help="your lab profile (see `paperfit init`)")
    shared.add_argument("--ledger", default=str(DEFAULT_LEDGER),
                        help="where decisions are recorded")
    sub = ap.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("triage", help="decide papers against your profile", parents=[shared])
    t.add_argument("paper_ids", nargs="+")
    t.add_argument("--force", action="store_true", help="re-decide known papers")
    t.add_argument("-v", "--verbose", action="store_true",
                   help="show ids, scores and rule names")
    t.set_defaults(fn=cmd_triage)

    r = sub.add_parser("reopen", help="what became viable after a constraint change", parents=[shared])
    r.add_argument("changed", nargs="+",
                   help="rule prefixes, e.g. hardware  budget  licence")
    r.set_defaults(fn=cmd_reopen)

    sub.add_parser("report", help="PRISMA-style screening summary", parents=[shared]).set_defaults(fn=cmd_report)

    k = sub.add_parser("rank", help="order the queue by learned relevance", parents=[shared])
    k.add_argument("--limit", type=int, default=15)
    k.set_defaults(fn=cmd_rank)

    sub.add_parser("check", help="ledger integrity", parents=[shared]).set_defaults(fn=cmd_check)

    r2 = sub.add_parser("repro", parents=[shared],
                        help="what is missing before this paper can be reproduced")
    r2.add_argument("paper_ids", nargs="+")
    r2.add_argument("--registry", default=str(ROOT / "registry" / "reproductions.yaml"))
    r2.add_argument("--record", action="store_true",
                    help="record your own reproduction attempt")
    r2.set_defaults(fn=cmd_repro)

    h = sub.add_parser("hunt", help="go and find papers matching your profile", parents=[shared])
    h.add_argument("--query", nargs="*", default=None,
                   help="extra search terms on top of those from the profile")
    h.add_argument("--limit", type=int, default=20, help="results per query per source")
    h.add_argument("--since", type=int, default=None, help="only papers from this year on")
    h.add_argument("--top", type=int, default=15)
    h.add_argument("--min-topical", type=float, default=4.0,
                   help="how strongly a paper must match your interests to count "
                        "as on-topic (4.0 = one strong term in the title)")
    h.add_argument("--show-rejected", type=int, default=0,
                   help="also list this many rejections, with reasons")
    h.add_argument("--sources", nargs="*",
                   default=["openalex", "arxiv", "europepmc"],
                   choices=["openalex", "arxiv", "europepmc"])
    h.set_defaults(fn=cmd_hunt)

    d = sub.add_parser("demo", help="see it work on real papers, no setup needed", parents=[shared])
    d.set_defaults(fn=cmd_demo)

    i = sub.add_parser("init", help="generate a profile for your field", parents=[shared])
    i.add_argument("--out", default="profiles/mine.yaml")
    i.add_argument("--force", action="store_true")
    i.add_argument("--defaults", action="store_true",
                   help="accept all defaults, no prompts")
    i.set_defaults(fn=cmd_init)

    # `paperfit 2601.07892` should work without remembering a subcommand name.
    # If the first argument is not a known command, treat it as a paper.
    # `paperfit 2601.07892` should work without remembering a subcommand.
    # The shared flags belong to the subparsers, so once `triage` is at the
    # front argparse accepts them in any position after it.
    # Argument order should never be something to remember. Two normalisations:
    #   `paperfit --profile x hunt`  -> move the command to the front
    #   `paperfit 2601.07892`        -> insert the default command
    argv = list(sys.argv[1:])
    commands = set(sub.choices)
    if argv and not ({"-h", "--help"} & set(argv)):
        found = next((i for i, x in enumerate(argv) if x in commands), None)
        if found is None:
            argv.insert(0, "triage")
        elif found > 0:
            argv.insert(0, argv.pop(found))


    a = ap.parse_args(argv)
    a.fn(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
