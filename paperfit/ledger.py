# paperfit/ledger.py — machine-readable decision store.
#
# The markdown-table ledger was regex-parsed and broke on a stray pipe. More
# importantly it recorded only the verdict, not WHICH constraint produced it —
# so when a lab's constraints change (a second GPU, a licence policy relaxed),
# nothing could tell them which past rejections just became viable. That is the
# capability no other screening tool has, and it needs the attribution stored.
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass
class Entry:
    paper_id: str
    title: str
    decision: str                 # reject | review | adopt | test-later
    reason: str
    blocking_rules: list          # e.g. ["hardware.gpu_count"]
    constraints: list             # e.g. ["budgets.max_gpu_count=1"]
    evidence: str = ""
    score: float = 0.0
    profile: str = ""
    decided_on: str = ""
    source: str = "rules"         # rules | human | model

    def to_dict(self):
        d = self.__dict__.copy()
        d["decided_on"] = d["decided_on"] or date.today().isoformat()
        return d


class Ledger:
    """Append-only JSONL. One decision per line, latest wins."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def all(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        if not self.path.exists():
            return out
        for i, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                print(f"  ledger: skipping malformed line {i}")
                continue
            out[rec["paper_id"]] = rec
        return out

    def get(self, paper_id: str) -> dict | None:
        return self.all().get(paper_id)

    def add(self, entry: Entry) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry.to_dict()) + "\n")

    # ---------------------------------------------------------------- audit
    def check(self) -> list[str]:
        """Integrity problems, as fixable messages."""
        problems, seen = [], {}
        if not self.path.exists():
            return ["ledger file does not exist yet"]
        for i, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError as e:
                problems.append(f"line {i}: not valid JSON ({e.msg})")
                continue
            for req in ("paper_id", "decision", "reason"):
                if not r.get(req):
                    problems.append(f"line {i}: missing '{req}'")
            if r.get("decision") == "reject" and not r.get("blocking_rules"):
                problems.append(
                    f"line {i} ({r.get('paper_id')}): rejected with no blocking rule — "
                    f"cannot be re-opened when constraints change")
            seen.setdefault(r.get("paper_id"), []).append(i)
        for pid, lines in seen.items():
            if len(lines) > 3:
                problems.append(f"{pid}: {len(lines)} decisions recorded (lines {lines})")
        return problems

    # ---------------------------------------------------------------- reopen
    def reopen(self, changed: list[str]) -> list[dict]:
        """Which past rejections were caused ONLY by constraints that changed?

        Matching is prefix-based, so 'hardware' re-opens everything blocked by
        any hardware rule, and 'hardware.gpu_count' re-opens only that.
        """
        out = []
        for rec in self.all().values():
            if rec.get("decision") != "reject":
                continue
            rules = rec.get("blocking_rules") or []
            if not rules:
                continue
            if all(any(r == c or r.startswith(c + ".") for c in changed) for r in rules):
                out.append(rec)
        return out

    # ---------------------------------------------------------------- report
    def prisma(self) -> dict:
        """Counts in the shape a systematic-review flow diagram needs."""
        recs = list(self.all().values())
        excluded: dict[str, int] = {}
        for r in recs:
            if r.get("decision") != "reject":
                continue
            for rule in (r.get("blocking_rules") or ["unspecified"]):
                excluded[rule.split(".")[0]] = excluded.get(rule.split(".")[0], 0) + 1
        return {
            "screened": len(recs),
            "excluded": sum(1 for r in recs if r.get("decision") == "reject"),
            "included": sum(1 for r in recs if r.get("decision") in
                            ("review", "adopt", "test-later")),
            "excluded_by_reason": dict(sorted(excluded.items(),
                                              key=lambda kv: -kv[1])),
        }
