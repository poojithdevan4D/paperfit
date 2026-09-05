import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from paperfit.facts import extract, verify_quotes


def test_extracts_gpu_count():
    pf = extract("we train on a server with 8 A100-80GB GPUs for two days", "x")
    assert pf.max_of("gpus") == 8


def test_extracts_token_budget_normalised():
    pf = extract("using 10B tokens sampled from UltraFineWeb", "x")
    assert pf.max_of("tokens") == 10e9


def test_token_units_scale_correctly():
    for txt, want in [("4M calibration tokens", 4e6), ("4T tokens", 4e12),
                      ("256K tokens", 256e3), ("1.35B training tokens", 1.35e9)]:
        assert extract(txt, "x").max_of("tokens") == want


def test_hours_and_days_both_become_hours():
    assert extract("takes 4 to 240 hours", "x").max_of("hours") == 240.0
    assert extract("runs for 2 days", "x").max_of("hours") == 48.0


def test_detects_noncommercial_licence():
    pf = extract("Licensed under CC-BY-NC 4.0 for research", "x")
    assert any("nc" in str(f.value).lower() for f in pf.of("licence"))


def test_quote_verification_catches_a_fabricated_quote():
    """The tool's promise is that a claim can be checked. Prove it can fail."""
    src = "we train on 8 A100-80GB GPUs"
    pf = extract(src, "x")
    ok, tot = verify_quotes(pf, src)
    assert ok == tot and tot > 0
    pf.facts[0].quote = "we train on 512 H100 GPUs"      # fabricated
    ok2, tot2 = verify_quotes(pf, src)
    assert ok2 < tot2 and pf.facts[0].verified is False


def test_quote_verification_survives_whitespace_differences():
    src = "we  train\non   8 A100-80GB   GPUs"
    pf = extract(src, "x")
    ok, tot = verify_quotes(pf, src)
    assert ok == tot


def test_no_facts_on_empty_input():
    assert extract("", "x").facts == []
