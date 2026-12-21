import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from hoops_core import ai  # noqa: E402

FACTS = ["Celtics 116, Pistons 114", "Jaylen Brown: 31 points, 7 rebounds, 4 assists.", "The Celtics are 9-1 over their last 10."]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for k in ("HOOPS_AI", "HOOPS_AI_KEY", "OPENAI_API_KEY", "HOOPS_AI_DAILY_LIMIT", "HOOPS_AI_VISITOR_LIMIT"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("HOOPS_AI", "on")
    monkeypatch.setenv("HOOPS_AI_KEY", "test-key")


def refused(w, visitor=None, **k):
    with pytest.raises(ai.AIUnavailable) as e:
        w.write("t", FACTS, visitor if visitor is not None else {}, **k)
    return str(e.value)


def test_off_without_both_the_switch_and_a_key(monkeypatch):
    assert not ai.available()
    monkeypatch.setenv("OPENAI_API_KEY", "suite-key")
    assert not ai.available()  # finding the Suite's key must not start spending
    monkeypatch.setenv("HOOPS_AI", "on")
    assert ai.available()
    monkeypatch.delenv("OPENAI_API_KEY")
    assert not ai.available()
    calls = []
    assert "turned off" in refused(ai.Writer(send=lambda *a: calls.append(1)))
    assert not calls


def test_grounded_answer_is_shown_once_paid_for_once(on):
    sent = []

    def send(cfg, messages):
        sent.append(messages)
        return "Jaylen Brown led the way with 31 points, and the Celtics are 9-1 in ten games."

    w, visitor = ai.Writer(send=send), {}
    first = w.write("t", FACTS, visitor)
    assert w.write("t", FACTS, {}) == first
    assert len(sent) == 1 and w.used_today() == 1 and visitor["hoops_ai_used"] == 1
    assert "Use ONLY the facts" in sent[0][0]["content"]


@pytest.mark.parametrize("bad", ["Jaylen Brown scored 33 points.", "Jayson Tatum was superb.", "They have won twelve straight.", ""])
def test_invented_numbers_and_names_are_thrown_away(on, bad):
    assert "did not match the facts" in refused(ai.Writer(send=lambda *a: bad))


def test_limits(on, monkeypatch, tmp_path):
    monkeypatch.setenv("HOOPS_AI_DAILY_LIMIT", "2")
    ledger = tmp_path / "use.json"
    w = ai.Writer(send=lambda *a: "Good win.", ledger=ledger)
    w.write("a", FACTS, {})
    w.write("b", FACTS, {})
    assert "limit for the app" in refused(w)
    assert "limit for the app" in refused(ai.Writer(send=lambda *a: "Good win.", ledger=ledger))  # survives a restart
    monkeypatch.setenv("HOOPS_AI_DAILY_LIMIT", "50")
    assert "for this visit" in refused(w, {"hoops_ai_used": 10})


def test_failures_never_leak_the_key(on):
    def send(cfg, messages):
        raise RuntimeError(f"boom {cfg.key}")

    assert "test-key" not in refused(ai.Writer(send=send))
