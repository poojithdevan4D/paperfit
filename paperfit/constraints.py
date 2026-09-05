# paperfit/constraints.py — evaluate a paper's facts against a lab profile.
#
# This is the part no other tool does. Search engines find papers; screening
# tools rank them by topical relevance. Neither answers "can I run it?".
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

import yaml

from .sections import abstract_region, evidence_strength, strip_references


@dataclass
class RuleHit:
    rule: str          # stable id, e.g. "licence.forbidden" - drives re-opening
    decision: str      # reject | flag | boost
    reason: str        # human sentence, with the arithmetic where relevant
    evidence: str      # verbatim quote from the paper
    constraint: str    # the profile value that caused it, so a change can reopen

    def to_dict(self):
        return asdict(self)


@dataclass
class Verdict:
    paper_id: str
    decision: str      # reject | review
    hits: list[RuleHit] = field(default_factory=list)
    score: float = 0.0

    @property
    def blocking(self) -> list[RuleHit]:
        return [h for h in self.hits if h.decision == "reject"]

    @property
    def blocking_rules(self) -> list[str]:
        return sorted({h.rule for h in self.blocking})

    def to_dict(self):
        return {"paper_id": self.paper_id, "decision": self.decision,
                "score": round(self.score, 3),
                "blocking_rules": self.blocking_rules,
                "hits": [h.to_dict() for h in self.hits]}


class Profile:
    def __init__(self, data: dict, path: str = ""):
        self.d = data
        self.path = path

    @classmethod
    def load(cls, path: str | Path) -> "Profile":
        p = Path(path)
        return cls(yaml.safe_load(p.read_text(encoding="utf-8")), str(p))

    # ---- convenience accessors, all optional in the YAML ----
    def g(self, *keys, default=None):
        cur = self.d
        for k in keys:
            if not isinstance(cur, dict) or k not in cur:
                return default
            cur = cur[k]
        return cur

    @property
    def name(self):
        return self.d.get("name", "unnamed profile")


def _hours_from_tokens(tokens: float, tok_per_sec: float) -> float:
    return tokens / max(tok_per_sec, 1) / 3600


def _term_verdict(text: str, patterns: list[str]) -> tuple[str, str, str]:
    """How strongly does the paper claim this for ITSELF?

    Returns (strength, matched_term, quote). Matching anywhere in the document
    produced false rejects — a bibliography entry, a competitor's token budget,
    a table-of-contents line. Strength is decided by first-person usage and
    presence in the abstract, not raw frequency.
    """
    best = ("none", "", "")
    for pat in patterns:
        own, total, in_abs = evidence_strength(text, pat)
        if own == 0 and not in_abs:
            continue
        strength = "strong" if (in_abs or own >= 2) else "weak"
        body = strip_references(text)
        m = re.search(re.escape(pat), body, re.IGNORECASE)
        quote = " ".join(body[max(0, m.start()-110):m.end()+110].split()) if m else pat
        if strength == "strong":
            return strength, pat, quote
        if best[0] == "none":
            best = (strength, pat, quote)
    return best


def evaluate(pf, profile: Profile, text: str = "") -> Verdict:
    """Apply the profile's rules to one paper's facts. Deterministic."""
    v = Verdict(paper_id=pf.paper_id, decision="review")
    body = strip_references(text)
    low = body.lower()

    # ---------- licence ----------
    forbidden = [s.lower() for s in profile.g("licences", "forbidden", default=[])]
    for f in pf.of("licence"):
        if any(bad in str(f.value).lower() for bad in forbidden):
            v.hits.append(RuleHit(
                "licence.forbidden", "reject",
                f"licence '{f.value}' is disallowed: "
                f"{profile.g('licences', 'reason', default='policy')}",
                f.quote, f"licences.forbidden={forbidden}"))

    # ---------- GPU count ----------
    max_gpus = profile.g("budgets", "max_gpu_count", default=None)
    have = profile.g("hardware", "gpus", default=1)
    if max_gpus is not None:
        for f in pf.of("gpus"):
            if f.value > max_gpus:
                v.hits.append(RuleHit(
                    "hardware.gpu_count", "reject",
                    f"needs {f.value} GPUs; this lab has {have}"
                    + ("" if profile.g("hardware", "cloud_available")
                       else " and no cloud"),
                    f.quote, f"budgets.max_gpu_count={max_gpus}"))
                break

    # ---------- training budget converted to LOCAL wall-clock ----------
    tps = profile.g("hardware", "train_tokens_per_sec", default=None)
    max_h = profile.g("budgets", "max_wall_clock_hours", default=None)
    biggest = pf.max_of("tokens")
    if tps and max_h and biggest:
        hours = _hours_from_tokens(biggest, tps)
        if hours > max_h:
            q = next((f.quote for f in pf.of("tokens") if f.value == biggest), "")
            v.hits.append(RuleHit(
                "budget.wall_clock", "reject",
                f"{biggest/1e9:.2f}B tokens at {tps:,.0f} tok/s is "
                f"~{hours/24:.1f} days here; budget is {max_h}h",
                q, f"budgets.max_wall_clock_hours={max_h}"))

    # ---------- regime ----------
    for rule in profile.g("regime", "forbidden", default=[]):
        strength, term, quote = _term_verdict(text, rule.get("match", []))
        if strength == "none":
            continue
        gate_tokens = rule.get("only_if_tokens_above")
        if gate_tokens and (biggest or 0) < gate_tokens:
            continue   # small-scale version of this regime is affordable
        v.hits.append(RuleHit(
            f"regime.{rule.get('id', 'forbidden')}",
            "reject" if strength == "strong" else "flag",
            rule.get("reason", "outside this lab's regime")
            + ("" if strength == "strong"
               else " [WEAK: mentioned once, not in abstract - verify by hand]"),
            quote, f"regime.forbidden[{rule.get('id')}]"))

    # ---------- closed questions ----------
    for cq in profile.g("closed_questions", default=[]):
        strength, term, quote = _term_verdict(text, cq.get("match", []))
        if strength == "none":
            continue
        # Negative evidence. A paper that MENTIONS a technique as motivation is
        # not using it: TernaryLLM discusses activation quantization in its
        # abstract and is itself W1.58A16, weight-only. Without this the tool
        # rejects exactly the papers that agree with the lab's constraints.
        exclude = cq.get("exclude_if", [])
        contra = _term_verdict(text, exclude) if exclude else ("none", "", "")
        if contra[0] == "strong":
            v.hits.append(RuleHit(
                f"closed.{cq.get('id')}.overridden", "flag",
                f"mentions '{term}' but states '{contra[1]}' — treated as "
                f"discussion, not method",
                contra[2], f"closed_questions[{cq.get('id')}].exclude_if"))
            continue
        v.hits.append(RuleHit(
            f"closed.{cq.get('id')}",
            "reject" if strength == "strong" else "flag",
            f"re-opens a settled question ({cq.get('verdict','settled')}): "
            f"{cq.get('evidence','')}"
            + ("" if strength == "strong"
               else " [WEAK: mentioned once, not in abstract - verify by hand]"),
            quote, f"closed_questions[{cq.get('id')}]"))

    # ---------- interest scoring (ranks survivors, never rejects) ----------
    for term in profile.g("interests", "strong", default=[]):
        if term.lower() in low:
            v.score += 2.0
    for term in profile.g("interests", "weak", default=[]):
        if term.lower() in low:
            v.score += 0.5

    # ---------- metric warning ----------
    for dm in profile.g("metrics", "distrusted", default=[]):
        name = str(dm.get("metric", "")).lower()
        decides = str(profile.g("metrics", "decides", default="")).lower()
        # An unfinished profile should say so, not leak its own placeholder text
        # into every verdict.
        if "placeholder" in decides or "replace" in decides:
            continue
        if name and name in low and decides and decides.split(",")[0] not in low:
            v.hits.append(RuleHit(
                "metrics.distrusted", "flag",
                f"reports '{dm.get('metric')}' but not '{profile.g('metrics','decides')}'"
                f" — {dm.get('reason','')}", "", f"metrics.distrusted[{name}]"))

    v.decision = "reject" if v.blocking else "review"
    return v
