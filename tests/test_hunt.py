import sys, pathlib, textwrap
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import yaml
from paperfit.constraints import Profile
from paperfit.hunt import queries_from_profile, screen_abstracts, topical_score
from paperfit.sources import Candidate

PROFILE = Profile(yaml.safe_load(textwrap.dedent("""
    name: test
    field: LLM quantization
    hardware: {gpus: 1, train_tokens_per_sec: 3000}
    budgets: {max_wall_clock_hours: 48, max_gpu_count: 1}
    interests:
      strong: ["post-training quantization", "calibration", "low-bit"]
      weak: ["kernel"]
""")))


def C(title, abstract=""):
    return Candidate(ident="x", title=title, abstract=abstract, year=2026,
                     source="test")


def test_queries_come_from_the_profile():
    qs = queries_from_profile(PROFILE)
    assert "post-training quantization" in qs
    assert any("LLM quantization" in q for q in qs)


def test_multi_word_terms_outweigh_generic_ones():
    """'calibration' matches EEG studies; 'post-training quantization' does not.
    Without specificity weighting, generic words dominate the ranking."""
    specific, _ = topical_score(C("Post-training quantization of LLMs"), PROFILE)
    generic, _ = topical_score(C("Spatial calibration of EEG sensors"), PROFILE)
    assert specific > generic


def test_title_matches_beat_abstract_matches():
    in_title, _ = topical_score(C("Low-bit inference"), PROFILE)
    in_abs, _ = topical_score(C("A study of sensors", "we mention low-bit once"),
                              PROFILE)
    assert in_title > in_abs


def test_several_distinct_matches_score_higher():
    one, _ = topical_score(C("Low-bit methods"), PROFILE)
    many, _ = topical_score(C("Low-bit post-training quantization with calibration"),
                            PROFILE)
    assert many > one * 2


def test_off_topic_papers_are_separated_from_constraint_rejections():
    """A dermatology paper is not 'too expensive' — it is irrelevant. Conflating
    the two puts noise at the top of the results."""
    hits = screen_abstracts([
        C("Deep learning for dermatology triage"),
        C("Post-training quantization for edge LLMs"),
    ], PROFILE, min_topical=4.0)
    by_title = {h.candidate.title: h.decision for h in hits}
    assert by_title["Deep learning for dermatology triage"] == "off-topic"
    assert by_title["Post-training quantization for edge LLMs"] != "off-topic"


def test_constraint_rejection_still_applies_to_on_topic_papers():
    hits = screen_abstracts(
        [C("Post-training quantization at scale",
           "Abstract We train our method on 64 H100 GPUs.")],
        PROFILE, min_topical=1.0)
    assert hits[0].decision == "reject"
    assert "hardware.gpu_count" in hits[0].blocking_rules
