import sys, pathlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pytest
from paperfit.ledger import Ledger, Entry


@pytest.fixture
def led(tmp_path):
    return Ledger(tmp_path / "l.jsonl")


def _e(pid, decision="reject", rules=None, title="t"):
    return Entry(pid, title, decision, "because", rules or [], ["c=1"])


def test_roundtrip(led):
    led.add(_e("1"))
    assert led.get("1")["decision"] == "reject"


def test_latest_decision_wins(led):
    led.add(_e("1", "reject", ["hardware.gpu_count"]))
    led.add(_e("1", "review", []))
    assert led.get("1")["decision"] == "review"


def test_reopen_returns_papers_blocked_only_by_changed_constraint(led):
    led.add(_e("gpu_only", rules=["hardware.gpu_count"]))
    led.add(_e("also_licence", rules=["hardware.gpu_count", "licence.forbidden"]))
    ids = [r["paper_id"] for r in led.reopen(["hardware"])]
    assert ids == ["gpu_only"], "must not reopen papers with another live blocker"


def test_reopen_matches_by_prefix(led):
    led.add(_e("p", rules=["hardware.gpu_count"]))
    assert led.reopen(["hardware"]) and led.reopen(["hardware.gpu_count"])
    assert not led.reopen(["licence"])


def test_reopen_ignores_accepted_papers(led):
    led.add(_e("kept", "review", []))
    assert led.reopen(["hardware"]) == []


def test_malformed_line_does_not_crash_the_ledger(led):
    led.add(_e("good"))
    with led.path.open("a") as f:
        f.write("{not json\n")
    assert "good" in led.all()
    assert any("not valid JSON" in p for p in led.check())


def test_check_flags_a_rejection_with_no_blocking_rule(led):
    """Such a rejection can never be re-opened — it is a dead end."""
    led.add(_e("p", "reject", rules=[]))
    assert any("cannot be re-opened" in p for p in led.check())


def test_check_passes_on_a_healthy_ledger(led):
    led.add(_e("p", "reject", rules=["hardware.gpu_count"]))
    assert led.check() == []


def test_prisma_counts_exclusions_by_reason(led):
    led.add(_e("a", rules=["hardware.gpu_count"]))
    led.add(_e("b", rules=["licence.forbidden"]))
    led.add(_e("c", "review", []))
    p = led.prisma()
    assert p["screened"] == 3 and p["excluded"] == 2 and p["included"] == 1
    assert p["excluded_by_reason"]["hardware"] == 1
