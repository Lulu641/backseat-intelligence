"""Offline checks. All model adapters here are test doubles."""

import json
from pathlib import Path
import shutil
import subprocess
import uuid
import zipfile
from urllib.parse import unquote_plus

import pytest
from PIL import Image
from backseat.sequence import decode, request_count, review
from backseat.core import Archive
from backseat.provider import ProviderError
from backseat.handoff import draft_url, export_session, share_snapshot


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_decode_keeps_identical_frames_and_audio(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=64x64:r=24:d=2",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            "2",
            "-c:v",
            "mpeg4",
            str(clip),
        ],
        check=True,
    )
    rows = list(decode({"path": clip}, tmp_path, lambda: True))
    visuals = [r for r in rows if r["kind"] == "visual"]
    assert len(visuals) == 48
    assert len({r["image_path"] for r in visuals}) == 48
    for index, row in enumerate(visuals):
        assert row["evidence"]["frame_number"] == index + 1
        assert row["evidence"]["offset_seconds"] == pytest.approx(
            index / 24, abs=0.000001
        )
    assert [r["evidence"]["offset_seconds"] for r in rows if r["kind"] == "audio"][
        :2
    ] == [0, 1]


def test_multi_batch_and_cancellation(tmp_path):
    path = tmp_path / "pattern.jpg"
    Image.new("RGB", (128, 72), "blue").save(path)
    frames = [
        dict(id=i, image_path=str(path), evidence=[dict(offset_seconds=i / 24)])
        for i in range(321)
    ]

    class Model:
        def react(self, row, context, first):
            if row.get("_frames"):
                assert len(row["_frames"]) <= 10
                assert all(Path(x["image_path"]).exists() for x in row["_frames"])
                return "batch"
            assert len(context) == 3
            return "recap"

    calls = []
    seen = []

    def checkpoint(group, text):
        seen.extend(r["id"] for r in group)

    assert (
        review(
            Model(),
            {},
            [],
            True,
            frames,
            lambda: True,
            lambda i, n: calls.append((i, n)),
            checkpoint,
        )
        == "recap"
    )
    assert seen == list(range(321))
    assert calls == [(i, 4) for i in range(1, 5)]
    assert request_count(28800) == 201
    with pytest.raises(ProviderError):
        review(Model(), {}, [], True, frames, lambda: False, lambda *_: None)


def test_episode_handoff_and_isolation(tmp_path):
    a = Archive(tmp_path)
    for index, (sid, series) in enumerate(
        [("a", "River"), ("b", "Other"), ("c", "River")]
    ):
        for j in range(10):
            path = a.frames / (uuid.uuid4().hex + ".jpg")
            Image.new("RGB", (64, 64), "green").save(path)
            a.record(
                dict(
                    kind="visual",
                    image_path=str(path),
                    source="media:test",
                    summary="test",
                    series=series,
                ),
                sid,
            )
    selection = [
        (s["session_id"], a.store.visual_ids(s["session_id"]))
        for s in a.store.sessions("River")
    ]
    assert [sid for sid, _ in selection] == ["a", "c"]
    folder = export_session(a, "c", True, selection)
    assert str(folder / "conversation.json") in unquote_plus(draft_url(folder))
    with zipfile.ZipFile(folder / "Backseat.zip") as z:
        assert len(z.namelist()) == 21
        assert [r["id"] for r in json.loads(z.read("conversation.json"))["frames"]] == [
            *range(1, 11),
            *range(21, 31),
        ]

    class Stub:
        def share_turn(self, d, prompt, images, thread):
            assert len(images) == 2
            assert "Transfer 1/1" in prompt and thread is None
            return str(uuid.uuid4()), "verified"

    tid, text = share_snapshot(folder, Stub(), lambda: True, lambda *_: None)
    assert text == "verified" and tid == (folder / "codex-thread.txt").read_text()
    a.store.close()
