# paperfit/registry.py — a shared record of who reproduced what, and what happened.
#
# The most expensive thing in empirical research is rediscovering privately that
# something does not reproduce. Papers report successes; nobody reports the six
# weeks that went nowhere. A registry entry costs a paragraph and can save a
# stranger a month.
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

import yaml


@dataclass
class Reproduction:
    paper: str                  # arXiv id or DOI
    outcome: str                # reproduced | partial | failed | not-attempted
    reported: str = ""          # the paper's number
    got: str = ""               # what you measured
    hardware: str = ""
    note: str = ""              # the honest detail — often the useful part
    by: str = ""                # who, if they want credit
    date: str = ""

    def to_dict(self):
        return {k: v for k, v in asdict(self).items() if v}


class Registry:
    def __init__(self, path):
        self.path = Path(path)

    def all(self) -> list[dict]:
        if not self.path.exists():
            return []
        data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        return data.get("reproductions", [])

    def for_paper(self, paper: str) -> list[dict]:
        key = paper.lower().strip()
        return [r for r in self.all()
                if key in str(r.get("paper", "")).lower()]

    def add(self, rep: Reproduction) -> None:
        recs = self.all()
        recs.append(rep.to_dict())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            "# Reproduction registry — what actually happened when people tried.\n"
            "# Add yours with `paperfit repro <paper> --record`, or by hand.\n"
            "# Negative results are the most valuable entries here.\n\n"
            + yaml.safe_dump({"reproductions": recs}, sort_keys=False,
                             allow_unicode=True, width=88),
            encoding="utf-8")

    def summary(self) -> dict:
        out = {}
        for r in self.all():
            out[r.get("outcome", "?")] = out.get(r.get("outcome", "?"), 0) + 1
        return out
