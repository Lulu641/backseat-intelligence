"""Session-level privacy checks without external services or personal devices."""

from backseat.core import Archive
from backseat.session import Session


def test_mixed_context_has_separate_scope(tmp_path, monkeypatch):
    archive = Archive(tmp_path)
    for scope in ("first", "second"):
        archive.record(dict(kind="visual", summary="sample", source="window"), scope)

    class Stub:
        def react(self, row, context, first):
            assert row["session_id"] != context[0]["session_id"]
            return "mixed"

    monkeypatch.setattr("backseat.session.provider", lambda config: Stub())
    session = Session(archive)
    session.react(dict(first=True, model="stub"), question="sample")
    kind, (_, text, ids, destination, _) = session.events.get(timeout=3)
    assert kind == "answer" and text == "mixed"
    assert len(ids) == 2 and destination not in ("first", "second")
    archive.store.close()


def test_stop_invalidates_pending_work(tmp_path):
    archive = Archive(tmp_path)
    s = Session(archive)
    initial = s.generation
    s.pause()
    assert s.paused.is_set() and s.generation > initial
    s.resume()
    assert s.gate()
    s.stop()
    assert not s.gate()
    archive.store.close()
