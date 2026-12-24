import uuid
from urllib.parse import urlparse, parse_qs
import json
from PIL import Image
from backseat.core import Archive
from backseat.handoff import export_session, draft_url
from backseat.session import Session
from backseat.provider import build_prompt, _samples


def fixture(tmp_path):
    archive = Archive(tmp_path)
    for i in range(10):
        path = archive.frames / (uuid.uuid4().hex + ".jpg")
        Image.new("RGB", (80, 80), "blue").save(path)
        archive.record(
            dict(
                kind="visual",
                summary=f"test {i}",
                source="window",
                image_path=str(path),
                evidence={"offset_seconds": i},
            ),
            "one" if i < 9 else "other",
        )
    archive.store.add_reflection(
        "old note", [9], session_id="one", question="sample question"
    )
    archive.store.add_reflection("unrelated", [10], session_id="other")
    return archive


def test_followup_uses_pixels_after_reply(tmp_path, monkeypatch):
    a = fixture(tmp_path)
    turns = []

    class Stub:
        def react(self, row, context, first):
            turns.append((row, context))
            return "ok"

    monkeypatch.setattr("backseat.session.provider", lambda _: Stub())
    for enabled, key, ids in [
        (True, None, list(range(1, 10))),
        (True, 3, [1, 2, 3]),
        (False, None, []),
    ]:
        s = Session(a)
        s.session = "one"
        s.react(
            dict(images=enabled, first=True, model="stub"),
            question="did you see the ball?",
            key=key,
            scope="one",
        )
        kind, data = s.events.get(timeout=3)
        assert kind == "answer" and s.frame_ids == ids
        row, context = turns[-1]
        assert len(_samples(row, enabled)) == len(ids)
        prompt = build_prompt(row, context)
        assert "did you see the ball?" in prompt and str(tmp_path) not in prompt
        assert "unrelated" not in prompt
        if key:
            assert "old note" not in prompt
            assert all(x["id"] < key for x in context)
    a.store.close()


def test_handoff_scope_and_no_content_in_link(tmp_path):
    a = fixture(tmp_path)
    for flag in [False, True]:
        d = export_session(a, "one", flag)
        data = json.loads((d / "conversation.json").read_text())
        assert len(data["turns"]) == 1
        assert data["turns"][0]["user"] == "sample question"
        assert len(list(d.glob("*.jpg"))) == (9 if flag else 0)
        url = urlparse(draft_url(d))
        assert url.scheme == "codex" and url.netloc == "threads" and url.path == "/new"
        params = parse_qs(url.query)
        assert params["path"] == [str(d)]
        assert "sample question" not in params["prompt"][0]
    a.store.close()
