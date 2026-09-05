import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from paperfit.repro import assess
from paperfit.registry import Registry, Reproduction

FULL = """Abstract We present a method. Code is available at
https://github.com/example/repo under the Apache-2.0 licence. We train on
4 A100 GPUs for 3 epochs with a learning rate of 1e-4 and batch size of 32.
All results are averaged over 3 random seeds. We evaluate on WikiText-2 using
lm-eval-harness with log-likelihood scoring."""

BARE = "Abstract We present a method that improves accuracy substantially."


def test_full_paper_is_reproducible():
    r = assess(FULL, "x")
    assert r.verdict == "reproducible"
    assert not r.missing


def test_bare_paper_is_hard_to_reproduce():
    r = assess(BARE, "x")
    assert r.verdict == "hard"
    assert {"code", "hardware"} <= {s.name for s in r.missing}


def test_missing_signals_explain_why_it_matters():
    """A gap is only useful if the report says what it will cost you."""
    r = assess(BARE, "x")
    assert all(s.why_it_matters for s in r.missing)


def test_present_signals_carry_their_evidence():
    r = assess(FULL, "x")
    assert all(s.evidence for s in r.present)


def test_registry_roundtrip_and_lookup(tmp_path):
    reg = Registry(tmp_path / "r.yaml")
    reg.add(Reproduction(paper="2601.07892", outcome="partial",
                         reported="10.0", got="10.4",
                         note="baseline was off, not the method"))
    assert len(reg.all()) == 1
    assert reg.for_paper("2601.07892")[0]["outcome"] == "partial"
    assert reg.for_paper("nothing-here") == []


def test_registry_survives_a_missing_file(tmp_path):
    assert Registry(tmp_path / "nope.yaml").all() == []


def test_registry_summary_counts_outcomes(tmp_path):
    reg = Registry(tmp_path / "r.yaml")
    for o in ("reproduced", "failed", "failed"):
        reg.add(Reproduction(paper=f"p{o}{len(reg.all())}", outcome=o))
    assert reg.summary()["failed"] == 2
