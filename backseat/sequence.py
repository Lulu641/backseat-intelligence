"""Full local video decoding and ordered, bounded visual review."""

from pathlib import Path
import shutil
from . import perception as px
from .provider import ProviderError

import tempfile
from PIL import Image, ImageDraw, ImageOps

BATCH = 160
FANIN = 10


def sheets(group, folder):
    if len(group) <= 10:
        return group
    tiles = []
    for i in range(0, len(group), 16):
        block = group[i : i + 16]
        canvas = Image.new("RGB", (1536, 960), "#111827")
        draw = ImageDraw.Draw(canvas)
        for j, r in enumerate(block):
            x, y = (j % 4) * 384, (j // 4) * 240
            with Image.open(r["image_path"]) as im:
                fitted = ImageOps.contain(im, (384, 216))
                canvas.paste(fitted, (x + (384 - fitted.width) // 2, y))
            seconds = (r["evidence"] or [{}])[0].get("offset_seconds", 0)
            draw.text(
                (x + 4, y + 217),
                f"E{r.get('_episode', 1)}  #{r['id']}  {seconds:.3f}s",
                font_size=17,
                fill="white",
            )
        path = folder / f"sheet-{i}.jpg"
        canvas.save(path, quality=91)
        tiles.append(dict(block[0], image_path=str(path)))
    return tiles


def request_count(count):
    n = max(1, (count + BATCH - 1) // BATCH)
    total = n
    while n > 1:
        n = (n + FANIN - 1) // FANIN
        total += n
    return total


def estimate(count, requests=None, hosted=True):
    """Planning range, not a provider price or latency guarantee."""
    requests = request_count(count) if requests is None else requests

    def duration(s):
        if s < 60:
            return f"{s}s"
        if s < 3600:
            return f"{s / 60:.1f} min"
        return f"{s / 3600:.1f} h"

    cost = (
        "Uses your ChatGPT allowance. No API key or separate API billing. "
        "Remaining quota and provider pricing are unavailable."
        if hosted
        else "Uses the selected local model and this computer's resources."
    )
    return (
        f"{count:,} frames · {requests:,} planned request(s)\n"
        f"Allow roughly {duration(requests * 10)} to {duration(requests * 60)} "
        "(assuming 10–60 seconds per call, plus local processing).\n" + cost
    )


def review(backend, row, context, first, frames, active, progress, checkpoint=None):
    total = request_count(len(frames))
    sent = 0

    def ask(data, ctx):
        nonlocal sent
        if not active():
            raise ProviderError("Review stopped.")
        sent += 1
        progress(sent, total)
        return backend.react(data, ctx, first)

    if len(frames) <= 10:
        return ask(row, context)
    question = row.get("_question", "")
    notes = []
    for offset in range(0, len(frames), BATCH):
        if not active():
            raise ProviderError("Review stopped.")
        group = frames[offset : offset + BATCH]
        with tempfile.TemporaryDirectory(prefix="backseat-review-") as tmp:
            images = sheets(group, Path(tmp))
            detail = (
                "Each grid shows consecutive frames left to right, top to bottom. "
                "Read the episode, ID and time beneath each tile. IDs are archive references, not sequential frame numbers. Gaps can be audio or other records. Ignore blank tiles. "
                if len(group) > 10
                else ""
            )
            part = dict(
                group[-1],
                _frames=images,
                image_path=images[-1]["image_path"],
                _question=detail
                + "Examine every image in order. Preserve short events, scene transitions, actions, "
                "uncertainty and frame references relevant to the question. "
                + question,
            )
            earlier = notes[-1:] if notes else []
            text = ask(part, context[:8] + earlier)
        if total == 1:
            return text
        if checkpoint:
            checkpoint(group, text)
        notes.append(
            dict(
                kind="visual_batch",
                text=f"#{group[0]['id']} to #{group[-1]['id']} " + text[:2350],
            )
        )
    while len(notes) > 1:
        merged = []
        for i in range(0, len(notes), FANIN):
            group = notes[i : i + FANIN]
            synthesis = dict(
                kind="review",
                _question=question,
                text=(
                    "Synthesize these chronological reports from calls that reviewed every supplied "
                    "image grid. Retain episode boundaries, frame IDs, major events, brief changes and "
                    "uncertainties. Distinguish reports from directly viewing the images."
                ),
            )
            merged.append(dict(kind="visual_review", text=ask(synthesis, group)))
        notes = merged
    return notes[0]["text"]


def space(folder):
    if shutil.disk_usage(folder).free < 1024**3:
        raise px.CaptureError(
            "Less than 1 GiB free. Capture stopped. Earlier frames are saved."
        )


def decode(config, folder, gate):
    import av

    path = Path(config["path"]).resolve(strict=True)
    source = "media:" + path.name
    with av.open(str(path), options={"protocol_whitelist": "file,pipe"}) as container:
        video = next(
            (
                s
                for s in container.streams.video
                if not s.disposition & av.stream.Disposition.attached_pic
            ),
            None,
        )
        audio = next(iter(container.streams.audio), None)
        if video is None:
            yield from px.MediaCapture(
                path, folder, transcriber=config.get("transcriber")
            ).observations()
            return
        start = (container.start_time or 0) / av.time_base
        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        pcm = bytearray()
        audio_time = None

        def segment(length):
            nonlocal audio_time
            data = bytes(pcm[:length])
            del pcm[:length]
            details = px._audio_evidence(data, 16000)
            details.update(
                offset_seconds=round(audio_time, 6), duration_seconds=len(data) / 32000
            )
            audio_time += len(data) / 32000
            result = px._observe(
                source,
                "audio",
                f"Audio RMS {details['rms']:.4f} at {details['offset_seconds']}s",
                details,
            )
            if config.get("transcriber"):
                result["transcript"] = config["transcriber"].transcribe(data)
            return result

        count = 0
        for frame in container.decode(*([video, audio] if audio else [video])):
            if not gate():
                return
            if isinstance(frame, av.VideoFrame):
                if count % 60 == 0:
                    space(folder)
                t = (
                    float(frame.time) - start
                    if frame.time is not None
                    else count / float(video.average_rate or 30)
                )
                count += 1
                yield px._observe(
                    source,
                    "visual",
                    f"Frame {count} at {t:.4f}s",
                    dict(
                        offset_seconds=round(t, 6),
                        frame_number=count,
                        selection_reason="every_frame",
                    ),
                    image_path=px._save_image(frame.to_image(), folder),
                )
            else:
                if audio_time is None:
                    audio_time = (
                        float(frame.time) - start if frame.time is not None else 0
                    )
                for sample in resampler.resample(frame):
                    pcm.extend(sample.to_ndarray().tobytes())
                    while len(pcm) >= 32000:
                        yield segment(32000)
        if audio_time is not None and gate():
            for sample in resampler.resample(None):
                pcm.extend(sample.to_ndarray().tobytes())
            while pcm:
                yield segment(min(len(pcm), 32000))
        if not count:
            raise px.CaptureError("No video frames decoded.")
