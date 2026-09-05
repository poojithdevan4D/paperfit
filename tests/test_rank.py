import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from paperfit.rank import RelevanceRanker


def test_refuses_to_train_on_too_few_examples():
    r = RelevanceRanker()
    assert r.fit(["a", "b"], [True, False]) is False


def test_refuses_when_one_class_is_missing():
    r = RelevanceRanker()
    assert r.fit(["x"] * 8, [True] * 8) is False


def test_untrained_ranker_does_not_invent_an_ordering():
    r = RelevanceRanker()
    out = r.rank([("1", "a", "x"), ("2", "b", "y")])
    assert [o.paper_id for o in out] == ["1", "2"]
    assert all(o.probability == 0.5 for o in out)


def test_learns_a_separable_signal():
    keep = ["ternary quantization of weights " * 20] * 4
    drop = ["binary neural network pruning " * 20] * 4
    r = RelevanceRanker()
    assert r.fit(keep + drop, [True] * 4 + [False] * 4)
    ranked = r.rank([("hi", "hi", "ternary quantization weights"),
                     ("lo", "lo", "binary neural network pruning")])
    assert ranked[0].paper_id == "hi"
    assert ranked[0].probability > ranked[1].probability


def test_exposes_what_it_learned():
    r = RelevanceRanker()
    r.fit(["ternary quantization " * 20] * 4 + ["binary pruning " * 20] * 4,
          [True] * 4 + [False] * 4)
    assert any("ternary" in t for t, _ in r.informative_terms(5))
