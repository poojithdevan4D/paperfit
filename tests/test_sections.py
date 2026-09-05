import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from paperfit.sections import strip_references, classify_match, evidence_strength

BODY = "We propose a ternary method. " * 40
REFS = " References " + " ".join(
    f"[{i}] A Author et al. Some Paper Title. In Proc, {2000+i}." for i in range(1, 30))


def test_strips_bibliography():
    full = BODY + REFS
    assert len(strip_references(full)) < len(full) * 0.8


def test_keeps_text_when_no_bibliography():
    assert strip_references(BODY) == BODY


def test_ignores_an_early_references_mention():
    """A body sentence saying 'references' must not truncate the paper."""
    txt = "References to prior work are common. " + BODY
    assert strip_references(txt) == txt


def test_distinguishes_own_claim_from_citation():
    own = "We use ternary quantization in our method."
    assert classify_match(own, own.index("ternary"), own.index("ternary") + 7) == "own"
    cited = "Ternary quantization was introduced by Li et al. (2016) [12]."
    assert classify_match(cited, 0, 7) == "cited"


def test_evidence_strength_reports_abstract_presence():
    txt = "Abstract We present a ternary quantizer. " + BODY
    own, total, in_abs = evidence_strength(txt, "ternary")
    assert in_abs is True and own >= 2


def test_contrastive_framing_is_not_the_papers_own_claim():
    """Abstracts name a technique to criticise it, then propose something else.
    Counting that as the paper's method rejects papers that AGREE with you.
    Real case: ManiWAV was rejected for teleoperation it explicitly avoids."""
    txt = ("Abstract Prior work has been constrained to teleoperated "
           "demonstrations, which significantly limits usage. We instead "
           "collect in-the-wild data with a handheld gripper. " + BODY)
    own, total, in_abs = evidence_strength(txt, "teleoperated demonstrations")
    assert own == 0 and in_abs is False and total >= 1


def test_explicit_ownership_overrides_contrastive_words():
    """'However, we use X' is still the authors using X."""
    txt = ("Abstract However, we use teleoperated demonstrations to collect "
           "our training set. " + BODY)
    own, _, in_abs = evidence_strength(txt, "teleoperated demonstrations")
    assert own >= 1 and in_abs is True
