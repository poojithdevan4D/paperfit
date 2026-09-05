# paperfit/sections.py — decide whether a match describes THIS paper's method.
#
# The naive version of constraint matching searches the whole document and
# rejects on any hit. That silently discards good papers: "binary" in a
# bibliography entry, "4T tokens" in a sentence about a competitor's model,
# "activation quantization" in a table of contents. Every one of those was a
# false reject in testing.
from __future__ import annotations

import re

# Everything from here on is citations, not claims.
# Fetched text is whitespace-flattened, so newline anchors never match. Anchor on
# word boundaries instead, and require the heading to sit late in the document.
_REF_HEAD = re.compile(
    r"\b(References|Bibliography|Acknowledgements|Acknowledgments)\b")

# A window that cites is describing someone else's work.
_CITATION = re.compile(
    r"\[\s*\d+\s*(,\s*\d+\s*)*\]|et al\.|\(\d{4}\)|\b(19|20|26)\d{2}[a-z]?\)", re.I)

# Table-of-contents lines: many short numbered fragments, no verbs.
_TOC = re.compile(r"(\d+(\.\d+)*\s+[A-Z][\w-]*(\s+[\w-]+){0,5}\s+){3,}")

# First-person method language — a strong signal the sentence is the authors'.
_OWN = re.compile(
    r"\b(we|our|this (paper|work|method)|the proposed|ours)\b", re.IGNORECASE)

# Contrastive framing. Abstracts routinely name a technique in order to say it
# is a LIMITATION of prior work, immediately before proposing something else.
# Counting those as the paper's own method rejects exactly the papers that
# agree with the reader's constraints.
_CONTRAST = re.compile(
    r"\b(unlike|in contrast|rather than|instead of|whereas|however|"
    r"has been (constrained|limited|restricted)|limits?\b|limitation|"
    r"prior (work|methods?)|previous (work|methods?)|existing (work|methods?|approaches)|"
    r"struggles?|fails? to|cannot|difficult to obtain|hard to obtain|"
    r"requires? expensive|suffers? from)\b", re.IGNORECASE)

# Explicit ownership of the technique, which overrides contrastive framing.
_OWN_STRONG = re.compile(
    r"\b(we (use|used|adopt|employ|apply|propose|introduce|train|collect)|"
    r"our (method|approach|model|system|framework) (uses|employs|adopts|is)|"
    r"we (also )?(leverage|utilis|utiliz))", re.IGNORECASE)


def strip_references(text: str) -> str:
    """Drop the bibliography. Matches there are other people's papers."""
    best = None
    for m in _REF_HEAD.finditer(text):
        # Citation density after the heading is the reliable signal; position is
        # not. A 35% floor kept a real bibliography that happened to start at
        # 33%, which then produced a false reject. Keep only a small guard so a
        # first-paragraph use of the word cannot truncate the paper.
        if m.start() < len(text) * 0.12:
            continue
        tail = text[m.end():m.end() + 3000]
        if len(_CITATION.findall(tail)) >= 8:
            best = m
            break
    return text[:best.start()] if best else text


def abstract_region(text: str, span: int = 1600) -> str:
    """Roughly the abstract+intro, where a paper states what IT does."""
    m = re.search(r"\bAbstract\b", text)
    start = m.end() if m and m.end() < len(text) * 0.5 else 0
    return text[start:start + span]


def _sentence_around(text: str, start: int, end: int) -> str:
    """The sentence containing a match — the right unit for judging framing."""
    left = max(text.rfind(". ", 0, start), text.rfind("? ", 0, start)) + 1
    right = text.find(". ", end)
    right = right if right != -1 else min(len(text), end + 300)
    return text[max(left, start - 400):right + 1]


def classify_match(text: str, start: int, end: int, pad: int = 200) -> str:
    """own | contrast | cited | toc — whose claim is this, and is it endorsed?"""
    window = text[max(0, start - pad):end + pad]
    if _TOC.search(window) and not _OWN.search(window):
        return "toc"
    if _CITATION.search(window) and not _OWN.search(window):
        return "cited"
    sentence = _sentence_around(text, start, end)
    if _CONTRAST.search(sentence) and not _OWN_STRONG.search(sentence):
        return "contrast"
    return "own"


def find_own_matches(text: str, pattern: str) -> list[tuple[int, int, str]]:
    """All occurrences of `pattern`, tagged by whose claim they are.

    References are stripped first, so anything returned is at least in the body.
    """
    body = strip_references(text)
    out = []
    for m in re.finditer(re.escape(pattern), body, re.IGNORECASE):
        out.append((m.start(), m.end(), classify_match(body, m.start(), m.end())))
    return out


def evidence_strength(text: str, pattern: str) -> tuple[int, int, bool]:
    """(own_hits, total_hits, in_abstract) for a term.

    A single mention buried in related work is not grounds for rejecting a paper.
    Several first-person mentions, or one in the abstract, is.
    """
    body = strip_references(text)
    hits = find_own_matches(body, pattern)
    own = sum(1 for _, _, k in hits if k == "own")
    # The abstract is measured on the BODY. Reading it from the raw text let the
    # region run past a short body into the bibliography, marking terms as
    # "in the abstract" when they appeared only in citations.
    # Presence in the abstract only counts if it is not contrastive there.
    abs_txt = abstract_region(body)
    in_abs = False
    for m in re.finditer(re.escape(pattern), abs_txt, re.IGNORECASE):
        if classify_match(abs_txt, m.start(), m.end()) == "own":
            in_abs = True
            break
    return own, len(hits), in_abs
