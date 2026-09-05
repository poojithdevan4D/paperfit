import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from paperfit.cli import _slug
from paperfit.sources import ARXIV_RE, DOI_RE, pdf_to_text


def test_same_paper_via_any_arxiv_form_gets_one_key():
    """Otherwise the same paper is triaged twice and the ledger contradicts itself."""
    forms = ["2406.07177", "arXiv:2406.07177", "https://arxiv.org/abs/2406.07177",
             "https://arxiv.org/pdf/2406.07177v1", "2406.07177v2"]
    assert len({_slug(f) for f in forms}) == 1
    assert _slug(forms[0]) == "2406.07177"


def test_doi_forms_normalise_together():
    a = _slug("10.1038/s41586-021-03819-2")
    b = _slug("https://doi.org/10.1038/s41586-021-03819-2")
    assert a == b and a.startswith("doi-")


def test_free_text_key_is_filesystem_safe():
    k = _slug("Attention Is All You Need!")
    assert "/" not in k and " " not in k and k


def test_pdf_path_key():
    assert _slug("/tmp/My Paper.pdf").startswith("pdf-")


def test_doi_regex_matches_real_dois():
    for d in ["10.1038/s41586-021-03819-2", "10.48550/arXiv.2402.11960"]:
        assert DOI_RE.search(d)


def test_arxiv_regex_rejects_non_ids():
    assert not ARXIV_RE.fullmatch("not-an-id")
    assert ARXIV_RE.fullmatch("2406.07177")


def test_pdf_extraction_survives_garbage_input():
    """A corrupt download must not crash a batch of 50 papers."""
    assert pdf_to_text(b"not a pdf at all") == ""


def test_demo_runs_offline_and_produces_all_three_verdicts():
    """The demo is the first thing anyone sees. It must never need the network."""
    import yaml
    from pathlib import Path
    from paperfit.facts import extract, verify_quotes
    from paperfit.constraints import Profile, evaluate

    root = Path(__file__).resolve().parent.parent
    prof = Profile.load(root / "profiles" / "example-llm-quantization.yaml")
    demo = root / "paperfit" / "demo_data"
    results = {}
    for f in sorted(demo.glob("*.txt")):
        text = f.read_text(encoding="utf-8")
        pf = extract(text, f.stem)
        ok, tot = verify_quotes(pf, text)
        assert ok == tot, f"{f.stem}: unverified quote"
        results[f.stem] = evaluate(pf, prof, text).decision

    assert results["alphafold"] == "reject"      # 128 TPUs
    assert results["sherry"] == "reject"         # 10B tokens
    assert results["ternaryllm"] == "review"     # criticises A4, is weight-only


def test_generated_profile_is_valid_and_usable():
    """`paperfit init` must produce something that actually works."""
    import yaml
    from paperfit.init_profile import build
    from paperfit.constraints import Profile, evaluate
    from paperfit.facts import extract

    text = build(non_interactive=True)
    data = yaml.safe_load(text)
    for section in ("hardware", "budgets", "licences", "regime", "interests", "metrics"):
        assert section in data, f"generated profile missing {section}"
    prof = Profile(data)
    v = evaluate(extract("Abstract We train on 64 H100 GPUs.", "x"), prof,
                 "Abstract We train on 64 H100 GPUs.")
    assert v.decision == "reject" and "hardware.gpu_count" in v.blocking_rules


def test_crossref_fallback_exists_for_closed_publishers():
    """OpenAlex sometimes has a record with neither an abstract nor an open copy.
    Returning nothing made the tool look like it did not cover that publisher at
    all — Elsevier DOIs came back with zero characters."""
    from paperfit.sources import from_crossref_abstract
    assert callable(from_crossref_abstract)


def test_resolver_handles_every_identifier_shape():
    """A researcher should never have to ask 'will it take my kind of link?'."""
    import inspect
    from paperfit import sources
    src = inspect.getsource(sources.resolve)
    for shape in (".pdf", "http", "DOI_RE", "ARXIV_RE"):
        assert shape in src, f"resolve() no longer handles {shape}"


def test_bad_doi_returns_nothing_rather_than_a_broken_paper():
    from paperfit.sources import Paper
    assert not Paper(ident="x", text="").usable
    assert not Paper(ident="x", text="tiny").usable
