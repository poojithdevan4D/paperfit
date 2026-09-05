# paperfit/facts.py — typed facts extracted from a paper, each with its quote.
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

# Units seen in the wild, normalised to a token count.
_TOKEN_UNITS = {"k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12}
# The separator is OPTIONAL. Requiring "8 x A100" missed "8 A100-80GB GPUs" and
# "64 H100 GPUs" — by far the commoner phrasings — so papers that stated their
# GPU count in plain prose passed the hardware gate unchecked. The accelerator
# name is constrained instead, which is what makes the match specific.
_ACCEL = r"(?:A100|H100|H200|V100|B200|GB200|A6000|A40|L40S?|RTX\s*\d{4}|TPU\s*v\d)"
_GPU_RE = re.compile(
    r"(\d{1,4})\s*(?:[x×*]\s*)?(" + _ACCEL + r"(?:[-\s]?\d{2,3}\s*GB)?)",
    re.IGNORECASE)
_TOKENS_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*([KMBT])\s*(?:training\s+|calibration\s+)?tokens?\b",
    re.IGNORECASE)
_HOURS_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:to\s*(\d+(?:\.\d+)?)\s*)?(hour|hr|day|GPU[- ]hour)s?\b",
    re.IGNORECASE)
_LICENCE_RE = re.compile(
    r"(Apache[- ]?2(?:\.0)?|MIT\s+Licen[sc]e|CC[- ]BY[- ]NC(?:[- ]ND|[- ]SA)?(?:\s*4\.0)?"
    r"|CC[- ]BY(?:[- ]SA)?\s*4\.0|GPL[- ]?3|BSD[- ]3)", re.IGNORECASE)


@dataclass
class Fact:
    kind: str          # gpus | tokens | hours | licence | regime | closed | repo
    value: object      # normalised, machine-comparable
    quote: str         # verbatim source text
    verified: bool = False   # quote confirmed present in the source

    def to_dict(self):
        return asdict(self)


@dataclass
class PaperFacts:
    paper_id: str
    title: str = ""
    facts: list[Fact] = field(default_factory=list)

    def of(self, kind: str) -> list[Fact]:
        return [f for f in self.facts if f.kind == kind]

    def max_of(self, kind: str, default=None):
        vals = [f.value for f in self.of(kind) if isinstance(f.value, (int, float))]
        return max(vals) if vals else default

    def to_dict(self):
        return {"paper_id": self.paper_id, "title": self.title,
                "facts": [f.to_dict() for f in self.facts]}


def _window(text: str, start: int, end: int, pad: int = 110) -> str:
    return " ".join(text[max(0, start - pad):end + pad].split())


def extract(text: str, paper_id: str, title: str = "") -> PaperFacts:
    """Deterministic extraction of the facts a feasibility rule needs.

    No model. These are the quantities that decide whether a method can run:
    how many GPUs, how many tokens, how long, under what licence. A regex that
    finds them is more reliable than a small model that paraphrases them.
    """
    pf = PaperFacts(paper_id=paper_id, title=title)

    for m in _GPU_RE.finditer(text):
        n = int(m.group(1))
        if 1 <= n <= 4096:
            pf.facts.append(Fact("gpus", n, _window(text, m.start(), m.end())))

    for m in _TOKENS_RE.finditer(text):
        n = float(m.group(1)) * _TOKEN_UNITS[m.group(2).lower()]
        pf.facts.append(Fact("tokens", n, _window(text, m.start(), m.end())))

    for m in _HOURS_RE.finditer(text):
        hi = float(m.group(2) or m.group(1))
        unit = m.group(3).lower()
        hours = hi * (24 if unit.startswith("day") else 1)
        pf.facts.append(Fact("hours", hours, _window(text, m.start(), m.end())))

    seen_lic = set()
    for m in _LICENCE_RE.finditer(text):
        lic = " ".join(m.group(1).split())
        if lic.lower() in seen_lic:
            continue
        seen_lic.add(lic.lower())
        pf.facts.append(Fact("licence", lic, _window(text, m.start(), m.end())))

    for m in re.finditer(r"github\.com/[\w.-]+/[\w.-]+", text, re.IGNORECASE):
        pf.facts.append(Fact("repo", m.group(0).rstrip("."),
                             _window(text, m.start(), m.end(), 40)))
        break
    return pf


def verify_quotes(pf: PaperFacts, source: str) -> tuple[int, int]:
    """Confirm every quote actually appears in the source.

    The tool's central promise is that a claim can be checked in ten seconds.
    That promise is worthless if nothing ever checks the quotes — so this does,
    on normalised whitespace, and marks each fact accordingly.
    """
    norm = " ".join(source.split())
    ok = 0
    for f in pf.facts:
        q = " ".join(f.quote.split())
        f.verified = q in norm
        ok += f.verified
    return ok, len(pf.facts)
