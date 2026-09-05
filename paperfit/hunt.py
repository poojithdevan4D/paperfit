# paperfit/hunt.py — go and find papers, instead of waiting to be handed one.
#
# The profile already says what this lab cares about and what it can run. That
# is enough to search on its own behalf. The cascade matters: abstracts are
# cheap and full texts are not, so everything is gated on the abstract first and
# only survivors are fetched in full.
from __future__ import annotations

from dataclasses import dataclass

from .constraints import Profile, evaluate
from .facts import extract
from .sources import Candidate, discover


def queries_from_profile(profile: Profile, extra: list[str] | None = None) -> list[str]:
    """Derive search queries from the profile, so nobody has to invent them.

    Strong interests are the signal — they are the terms the lab already said
    matter. The field name alone is usually too broad to be useful.
    """
    qs: list[str] = []
    strong = profile.g("interests", "strong", default=[]) or []
    field = (profile.g("field", default="") or "").strip()

    qs.extend(t for t in strong if len(t) > 2)
    # Pair the field with each strong term: narrower and far higher precision
    # than either alone.
    if field:
        qs.extend(f"{field} {t}" for t in strong[:3])
        qs.append(field)
    qs.extend(extra or [])

    seen, out = set(), []
    for q in qs:
        k = q.lower().strip()
        if k and k not in seen:
            seen.add(k)
            out.append(q.strip())
    return out


def topical_score(cand, profile: Profile) -> tuple[float, list[str]]:
    """How on-topic is this, judged only by the profile's stated interests?

    Constraint rules answer "can I run it", not "is it about my field". A
    dermatology paper is not rejected by a GPU budget — it is simply irrelevant,
    and without a topical gate it ranks alongside real hits. Title matches count
    far more than abstract matches: a paper about your topic says so in its title.
    """
    strong = [t.lower() for t in (profile.g("interests", "strong", default=[]) or [])]
    weak = [t.lower() for t in (profile.g("interests", "weak", default=[]) or [])]
    title = (cand.title or "").lower()
    abstract = (cand.abstract or "").lower()

    def specificity(term: str) -> float:
        """Multi-word phrases discriminate; single common words do not.

        "post-training quantization" identifies a field. "calibration" matches
        EEG studies and impact mechanics equally well. Weighting by specificity
        is what stops a generic term from dominating the ranking.
        """
        words = term.split()
        if len(words) >= 3:
            return 1.6
        if len(words) == 2:
            return 1.3
        return 0.55 if len(term) <= 12 else 0.85

    score, matched, distinct = 0.0, [], 0
    for t in strong:
        w = specificity(t)
        if t in title:
            score += 4.0 * w
            matched.append(f"title:{t}")
            distinct += 1
        elif t in abstract:
            score += 1.5 * w
            matched.append(t)
            distinct += 1
    for t in weak:
        w = specificity(t)
        if t in title:
            score += 1.0 * w
            matched.append(f"title:{t}")
        elif t in abstract:
            score += 0.3 * w

    # Several independent matches is much stronger evidence of topic than one
    # ambiguous word appearing in a title.
    if distinct >= 2:
        score *= 1.4
    return score, matched


@dataclass
class Hit:
    candidate: Candidate
    decision: str
    reason: str
    score: float
    blocking_rules: list
    matched: list = None


def screen_abstracts(cands: list[Candidate], profile: Profile,
                     min_topical: float = 4.0) -> list[Hit]:
    """Judge on the abstract alone. Cheap, and enough to reject.

    A rejection here is trustworthy — the blocking facts (GPU counts, token
    budgets, licences) are nearly always stated in the abstract when they are
    disqualifying. A survivor is only a maybe, and gets read in full.
    """
    hits = []
    for c in cands:
        text = c.blob
        topic, matched = topical_score(c, profile)
        if topic < min_topical:
            hits.append(Hit(c, "off-topic",
                            f"no strong interest term matched (topical {topic:.1f})",
                            topic, []))
            continue
        v = evaluate(extract(text, c.ident, c.title), profile, text)
        top = v.blocking[0] if v.blocking else None
        hits.append(Hit(c, v.decision,
                        top.reason if top else "nothing blocking in the abstract",
                        topic + v.score, v.blocking_rules, matched))
    return hits


def rank_hits(hits: list[Hit], ledger_texts=None) -> list[Hit]:
    """Order survivors: learned relevance if there is history, else rule score."""
    survivors = [h for h in hits if h.decision not in ("reject", "off-topic")]
    if ledger_texts:
        from .rank import RelevanceRanker
        texts, kept = ledger_texts
        rk = RelevanceRanker()
        if rk.fit(texts, kept):
            order = rk.rank([(h.candidate.ident, h.candidate.title, h.candidate.blob)
                             for h in survivors])
            pos = {r.paper_id: (i, r.probability) for i, r in enumerate(order)}
            survivors.sort(key=lambda h: pos.get(h.candidate.ident, (999, 0))[0])
            for h in survivors:
                h.score = pos.get(h.candidate.ident, (999, h.score))[1] * 10
            return survivors
    survivors.sort(key=lambda h: (-h.score, -(h.candidate.cited_by or 0)))
    return survivors


def hunt(profile: Profile, extra_queries=None, limit_per_query: int = 20,
         since_year: int | None = None, sources=("openalex", "arxiv", "europepmc"),
         ledger_texts=None, min_topical: float = 4.0, log=print):
    queries = queries_from_profile(profile, extra_queries)
    log(f"\nsearching {len(sources)} sources with {len(queries)} queries "
        f"derived from the profile\n")
    cands = discover(queries, limit_per_query, since_year, sources, log)
    log(f"\n{len(cands)} unique candidates")
    hits = screen_abstracts(cands, profile, min_topical)
    rejected = [h for h in hits if h.decision == "reject"]
    offtopic = [h for h in hits if h.decision == "off-topic"]
    survivors = rank_hits(hits, ledger_texts)
    log(f"   {len(offtopic)} off-topic, {len(rejected)} blocked by constraints, "
        f"{len(survivors)} relevant and runnable")
    return cands, hits, rejected, survivors
