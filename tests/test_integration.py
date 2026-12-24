"""Run with temporary archives and generated, silent test patterns only."""

import asyncio
import json
import shutil
import subprocess
import sys
import zipfile

import pytest
from PIL import Image
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from backseat.core import Archive
from backseat.perception import (
    MediaCapture,
    ScreenCapture,
    CaptureError,
    _audio_evidence,
)


def sample(text="blue square"):
    return dict(
        kind="visual",
        source="media:synthetic",
        summary=text,
        confidence=1.0,
        evidence={"offset_seconds": 1.0},
        application="Studio",
    )


@pytest.mark.skipif(
    not all(map(shutil.which, ["ffmpeg", "ffprobe"])), reason="needs ffmpeg and ffprobe"
)
def test_synchronized_memory_lifecycle(tmp_path):
    for n, color in enumerate(["blue", "blue", "red", "red"]):
        Image.new("RGB", (160, 90), color).save(tmp_path / f"{n}.png")
    clip = tmp_path / "pattern.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-framerate",
            "1",
            "-i",
            str(tmp_path / "%d.png"),
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            "4",
            "-c:v",
            "mpeg4",
            "-pix_fmt",
            "yuv420p",
            str(clip),
        ],
        check=True,
    )
    root = tmp_path / "data"
    archive = Archive(root)
    rows = list(MediaCapture(clip, archive.frames).observations())
    for kind, expected in [("visual", [0, 2]), ("audio", [0, 1, 2, 3])]:
        assert [
            r["evidence"]["offset_seconds"] for r in rows if r["kind"] == kind
        ] == expected
    assert all(r["evidence"]["rms"] == 0 for r in rows if r["kind"] == "audio")
    ids = [archive.record(r, "session") for r in rows]
    archive.store.close()
    archive = Archive(root)
    assert len(archive.store.search("Media", session_id="session")) == 6
    assert archive.recall("visual", "session")
    dest = tmp_path / "archive.zip"
    archive.export(dest)
    with zipfile.ZipFile(dest) as z:
        assert len(z.namelist()) == 3
        data = json.loads(z.read("memories.json"))
        assert len(data["memories"]) == 6
        assert str(root) not in str(data)
    with pytest.raises(FileExistsError):
        archive.export(dest)
    archive.delete(ids[0])
    assert len(list(archive.frames.glob("*.jpg"))) == 1
    archive.delete()
    assert clip.exists() and dest.exists()
    assert not archive.store.timeline()
    assert not list(archive.frames.glob("*.jpg"))
    archive.store.close()


def test_owned_frame_boundary(tmp_path):
    archive = Archive(tmp_path)
    external = tmp_path / "source.jpg"
    external.write_bytes(b"private")
    with pytest.raises(ValueError):
        archive.record(dict(sample(), image_path=str(external)), "a")
    archive.delete()
    assert external.read_bytes() == b"private"
    archive.store.close()


def test_stdio_agent_scope(tmp_path):
    archive = Archive(tmp_path)
    allowed = archive.record(sample(), "a")
    forbidden = archive.record(sample("confidential"), "b")
    archive.store.close()

    async def check():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-c", "from backseat.agent import main; main()", "--session", "a"],
            env={"BACKSEAT_DATA": str(tmp_path)},
        )
        async with (
            stdio_client(params) as (reader, writer),
            ClientSession(reader, writer) as client,
        ):
            await client.initialize()
            names = {x.name for x in (await client.list_tools()).tools}
            assert names == {
                "search_memories",
                "experience",
                "evidence",
                "timeline",
                "theories",
            }
            for name, args in [
                ("experience", {"memory_id": allowed}),
                ("search_memories", {"query": "blue", "application": "Studio"}),
                ("timeline", {}),
            ]:
                res = await client.call_tool(name, args)
                assert not res.isError
                assert "blue square" in str(res.content)
                assert "confidential" not in str(res.content)
                assert "image_path" not in str(res.content)
            denied = await client.call_tool("experience", {"memory_id": forbidden})
            assert denied.isError and "confidential" not in str(denied.content)

    asyncio.run(check())


def test_fail_closed_unknown_display(tmp_path, monkeypatch):
    monkeypatch.setattr("backseat.perception.foreground_info", lambda: None)
    with pytest.raises(CaptureError):
        ScreenCapture(1, tmp_path).sample()
    assert not list(tmp_path.iterdir())


def test_energy_bands():
    assert _audio_evidence(bytes(32000), 16000)["level"] == "quiet"
    high = _audio_evidence(b"\x00\x80" * 50, 16000)
    assert high["level"] == "high" and high["peak"] == 1
