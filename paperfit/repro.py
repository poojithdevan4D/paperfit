# paperfit/repro.py — what is missing before this paper can be reproduced?
#
# "Can I run it" is the cheap question. "Can I reproduce it, and what will I have
# to guess?" is the one that costs people weeks. The extraction machinery is the
# same; only the question changes.
from __future__ import annotations

import re
from dataclasses import dataclass

from .sections import strip_references

# Each signal: (label, patterns, why it matters when missing)
SIGNALS = [
    ("code", [r"github\.com/[\w.-]+/[\w.-]+", r"gitlab\.com/[\w.-]+/[\w.-]+",
              r"code (is )?(publicly )?available", r"we release our code",
              r"huggingface\.co/[\w.-]+/[\w.-]+"],
     "no code — expect to reimplement from the text"),
    ("licence", [r"Apache[- ]?2", r"MIT Licen[sc]e", r"BSD[- ]3", r"CC[- ]BY[A-Z-]*"],
     "licence unstated — you may not be able to ship what you build on it"),
    ("hardware", [r"\d{1,4}\s*[x×]?\s*(A100|H100|H200|V100|B200|A6000|L40S?|TPU\s*v\d|RTX\s*\d{4})",
                  r"on (a|an|one|two|four|eight) [\w-]* ?GPUs?"],
     "hardware unstated — you cannot tell whether it fits your machine"),
    ("budget", [r"\d+(\.\d+)?\s*[KMBT]\s+(training |calibration )?tokens",
                r"\d+\s+epochs?", r"\d+\s+(training )?steps", r"\d+\s+GPU[- ]hours"],
     "training budget unstated — cost is unknowable before you run it"),
    ("learning_rate", [r"learning rate of\s*[\d.]+", r"\blr\b\s*[=:]\s*[\d.e-]+",
                       r"learning rate\s*[=:]\s*[\d.e-]+"],
     "learning rate never given — the single most common thing you must guess"),
    ("batch_size", [r"batch size (of )?\d+", r"batch[- ]size\s*[=:]\s*\d+"],
     "batch size unstated — affects results and memory"),
    ("seeds", [r"random seed", r"\bseed[s]?\s*[=:]?\s*\d+", r"averaged over \d+ runs",
               r"\d+ random seeds"],
     "no seeds or repeats — you cannot tell signal from variance"),
    ("data", [r"WikiText-?2", r"\bC4\b", r"Pile", r"RedPajama", r"UltraFineWeb",
              r"ImageNet", r"train(ing)? split", r"validation split",
              r"huggingface\.co/datasets"],
     "dataset unspecified — the commonest silent source of mismatched numbers"),
    ("eval_protocol", [r"lm[- ]eval", r"EleutherAI", r"zero-shot accuracy",
                       r"log[- ]likelihood", r"continuation", r"perplexity is computed"],
     "eval protocol unstated — numbers will not be comparable to yours"),
]


@dataclass
class Signal:
    name: str
    present: bool
    evidence: str
    why_it_matters: str


@dataclass
class ReproReport:
    paper_id: str
    title: str
    signals: list
    cost_note: str = ""

    @property
    def present(self):
        return [s for s in self.signals if s.present]

    @property
    def missing(self):
        return [s for s in self.signals if not s.present]

    @property
    def verdict(self) -> str:
        n = len(self.missing)
        critical = {"code", "hardware", "budget", "data"}
        blocked = [s.name for s in self.missing if s.name in critical]
        if n == 0:
            return "reproducible"
        if len(blocked) >= 2:
            return "hard"
        return "partial"


def assess(text: str, paper_id: str, title: str = "") -> ReproReport:
    body = strip_references(text)
    sigs = []
    for name, patterns, why in SIGNALS:
        hit = None
        for pat in patterns:
            m = re.search(pat, body, re.IGNORECASE)
            if m:
                s, e = m.span()
                hit = " ".join(body[max(0, s - 60):e + 60].split())
                break
        sigs.append(Signal(name, hit is not None, hit or "", why))
    return ReproReport(paper_id, title, sigs)
