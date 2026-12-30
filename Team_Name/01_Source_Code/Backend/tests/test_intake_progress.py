from app.agents.intake import progress


def test_progress_is_private_and_expires(monkeypatch):
    monkeypatch.setattr(progress, "monotonic", lambda: 100)
    progress.publish("u1", "turn1", "extract", intent=225)
    assert not progress.snapshot("u2", "turn1")
    assert not progress.snapshot("u1", "turn2")
    monkeypatch.setattr(progress, "monotonic", lambda: 101)
    assert progress.snapshot("u1", "turn1") == {
        "stage": "extract", "elapsed_ms": 1000, "durations": {"intent": 225},
    }
    progress.publish("u1", "turn1", "catalog", intent=225, extract=1000)
    assert progress.snapshot("u1", "turn1")["stage"] == "catalog"
    monkeypatch.setattr(progress, "monotonic", lambda: 300)
    assert not progress.snapshot("u1", "turn1")
