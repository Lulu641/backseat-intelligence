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


def test_series_recall_survives_restart_and_excludes_later_episodes(tmp_path):
    a = Archive(tmp_path)
    ids = []
    for n, (sid, title) in enumerate([("s1", "Coast"), ("b", "Lake"), ("s2", "Coast")]):
        key = a.record(
            dict(
                kind="visual",
                summary="example",
                source="media:test",
                series=title,
                episode=f"Part {n}",
            ),
            sid,
        )
        ids.append(key)
        a.store.add_reflection(f"summary {sid}", [key], session_id=sid)
    a.store.close()
    a = Archive(tmp_path)
    assert [x["episode"] for x in a.store.sessions("Coast")] == ["Part 0", "Part 2"]
    assert [x["session_id"] for x in a.store.series_notes("Coast", ids[-1])] == ["s1"]
    assert [x["session_id"] for x in a.store.series_notes("Coast")] == ["s1", "s2"]
    a.delete(ids[0])
    assert [x["session_id"] for x in a.store.series_notes("Coast")] == ["s2"]
    a.store.close()


def test_transfer_size_and_stop_before_next_turn(tmp_path):
    from backseat.handoff import transfer_parts
    from backseat.sequence import estimate

    (tmp_path / "conversation.json").write_text(
        json.dumps({"turns": ["A" * 48000], "frames": []})
    )
    assert transfer_parts(tmp_path)[2] == 3
    assert "201 planned" in estimate(28800)
    assert "33.5 min" in estimate(28800)
    calls = []

    class Stub:
        def share_turn(self, *args):
            calls.append(args)
            return str(uuid.uuid4()), "ok"

    with pytest.raises(ProviderError):
        share_snapshot(tmp_path, Stub(), lambda: not calls, lambda *_: None)
    assert len(calls) == 1


def test_lazy_review_does_not_cross_sessions(tmp_path):
    from backseat.session import FrameSequence

    a = Archive(tmp_path)
    key = a.record(dict(kind="visual", summary="example", source="window"), "private")
    frames = FrameSequence(a, [("other", [key])])
    with pytest.raises(ProviderError):
        frames[:1]
    a.store.close()


def test_incomplete_transfer_cleanup(tmp_path):
    a = Archive(tmp_path)
    key = a.record(dict(kind="visual", summary="example", source="window"), "one")
    with pytest.raises(ValueError):
        export_session(a, "one", True, [("one", [key])], active=lambda: False)
    assert not list((a.root / "handoffs").iterdir())
    a.store.close()
