import sys, pathlib, textwrap
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import yaml
from paperfit.facts import extract
from paperfit.constraints import Profile, evaluate

PROFILE = Profile(yaml.safe_load(textwrap.dedent("""
    name: test lab
    hardware: {gpus: 1, vram_gb: 12, train_tokens_per_sec: 3000, cloud_available: false}
    budgets: {max_wall_clock_hours: 48, max_gpu_count: 1}
    licences: {forbidden: ["CC-BY-NC", "non-commercial"], reason: "must ship"}
    regime:
      forbidden:
        - id: pretraining
          match: ["trained from scratch"]
          reason: "too expensive"
        - id: large_qat
          match: ["quantization-aware training"]
          only_if_tokens_above: 1000000000
          reason: "over a day of training"
    closed_questions:
      - id: act_quant
        match: ["W2A4", "4-bit activation"]
        exclude_if: ["W1.58A16", "weight-only"]
        verdict: "fails here"
        evidence: "collapsed at every scale"
    interests: {strong: ["ternary"], weak: ["low-bit"]}
""")))


def verdict(text):
    return evaluate(extract(text, "t"), PROFILE, text)


def test_rejects_when_gpu_count_exceeds_budget():
    v = verdict("Abstract We train our method on 8 A100-80GB GPUs.")
    assert v.decision == "reject"
    assert "hardware.gpu_count" in v.blocking_rules


def test_rejects_on_forbidden_licence():
    v = verdict("Abstract Released under CC-BY-NC 4.0.")
    assert "licence.forbidden" in v.blocking_rules


def test_converts_token_budget_to_local_wall_clock():
    v = verdict("Abstract We use quantization-aware training with 10B tokens.")
    assert "budget.wall_clock" in v.blocking_rules
    assert "days" in " ".join(h.reason for h in v.blocking)


def test_small_scale_qat_is_allowed():
    """QAT is only forbidden ABOVE a token threshold — a gate, not a ban."""
    v = verdict("Abstract We apply quantization-aware training with 4M tokens.")
    assert "regime.large_qat" not in v.blocking_rules


def test_accepts_a_paper_with_no_blocking_constraint():
    v = verdict("Abstract We present a ternary post-training quantizer.")
    assert v.decision == "review" and v.score > 0


def test_negative_evidence_prevents_a_false_reject():
    """A paper that MENTIONS a closed technique but states it does the opposite
    must not be rejected. This was a real false reject on TernaryLLM."""
    v = verdict("Abstract We propose W2A4-free compression. Our method is "
                "W1.58A16, weight-only. We use 4-bit activation quantization "
                "nowhere in our pipeline.")
    assert v.decision == "review", f"false reject: {v.blocking_rules}"


def test_closed_question_still_fires_without_the_override():
    v = verdict("Abstract We propose W2A4 quantization for LLMs, "
                "quantizing both weights and activations.")
    assert "closed.act_quant" in v.blocking_rules


def test_bibliography_mention_does_not_reject():
    """The single most damaging false positive: a term appearing only in refs."""
    body = "Abstract We present a ternary post-training method. " * 20
    refs = " References " + " ".join(
        f"[{i}] B Author et al. Study of 4-bit activation quantization. Proc {2000+i}."
        for i in range(1, 30))
    v = verdict(body + refs)
    assert v.decision == "review", f"false reject: {v.blocking_rules}"


def test_interest_scoring_ranks_but_never_rejects():
    a = verdict("Abstract A ternary low-bit method.")
    b = verdict("Abstract An unrelated method.")
    assert a.score > b.score and a.decision == "review" and b.decision == "review"


def test_blocking_rules_are_recorded_for_reopening():
    v = verdict("Abstract We train on 8 A100 GPUs.")
    assert v.blocking_rules and all(h.constraint for h in v.blocking)
