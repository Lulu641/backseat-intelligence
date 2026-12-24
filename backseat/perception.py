"""Explicit, local perception primitives. No capture starts on import.

Screen capture is monitor-only via mss. Audio devices are OS-provided inputs,
including loopback/virtual devices only when the host exposes them. Local files
are decoded with FFmpeg; this does not bypass protected playback.
"""

from __future__ import annotations

import array
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import uuid
import wave
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path


class CaptureError(RuntimeError):
    """Capture could not be performed on the selected source."""


def _utc() -> str:
    return datetime.now(UTC).isoformat()


def _run(args: list[str], timeout: float = 30) -> bytes:
    try:
        result = subprocess.run(
            args,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
        return result.stdout
    except FileNotFoundError as exc:
        raise CaptureError(f"Required executable unavailable: {args[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise CaptureError(f"{Path(args[0]).name} timed out") from exc
    except subprocess.CalledProcessError as exc:
        # Don't expose filenames or possible private media metadata in logs.
        raise CaptureError(
            f"{Path(args[0]).name} failed (exit {exc.returncode})"
        ) from exc


def _pillow():
    try:
        from PIL import Image

        return Image
    except ImportError as exc:
        raise CaptureError("Visual sampling requires Pillow") from exc


def _observe(
    source: str,
    kind: str,
    summary: str,
    evidence: dict,
    confidence: float = 1.0,
    **extra,
) -> dict:
    return {
        "timestamp": _utc(),
        "source": source,
        "kind": kind,
        "summary": summary,
        "confidence": confidence,
        "evidence": evidence,
        **extra,
    }


def pcm_rms(data: bytes) -> float:
    """RMS of little-endian signed 16-bit PCM, normalized to [0, 1]."""
    samples = array.array("h")
    samples.frombytes(data[: len(data) - len(data) % 2])
    if sys.byteorder != "little":
        samples.byteswap()
    if not samples:
        return 0.0
    return math.sqrt(sum((v / 32768.0) ** 2 for v in samples) / len(samples))


def _audio_evidence(data: bytes, sample_rate: int) -> dict:
    samples = array.array("h")
    samples.frombytes(data[: len(data) // 2 * 2])
    if sys.byteorder != "little":
        samples.byteswap()
    energy = pcm_rms(data)
    return {
        "rms": round(energy, 6),
        "peak": round(max(map(abs, samples), default=0) / 32768, 6),
        "level": "quiet" if energy < 0.005 else "high" if energy > 0.25 else "active",
        "sample_rate": sample_rate,
        "sample_count": len(data) // 2,
        "analysis": "signal-energy only, not event recognition",
    }


class AdaptiveSampler:
    """Select changed frames and periodic checkpoints using pixel differences."""

    def __init__(self, min_interval=1.0, max_interval=10.0, threshold=0.12):
        if not (0 < min_interval <= max_interval) or not 0 <= threshold <= 1:
            raise ValueError("Invalid sampling intervals or threshold")
        self.min_interval = float(min_interval)
        self.max_interval = float(max_interval)
        self.threshold = float(threshold)
        self.last_at: float | None = None
        self.last_attempt: float | None = None
        self.last_pixels: bytes | None = None

    def due(self, now: float) -> bool:
        return self.last_attempt is None or now - self.last_attempt >= self.min_interval

    def consider(self, image, now: float) -> tuple[bool, float, str]:
        if not self.due(now):
            return False, 0.0, "too_soon"
        self.last_attempt = now
        pixels = image.convert("RGB").resize((48, 27)).tobytes()
        score = (
            (
                sum(abs(a - b) for a, b in zip(pixels, self.last_pixels))
                / (255 * len(pixels))
            )
            if self.last_pixels is not None
            else 0.0
        )
        if self.last_at is None:
            reason = "initial"
        elif score >= self.threshold:
            reason = "visual_change"
        elif now - self.last_at >= self.max_interval:
            reason = "periodic_checkpoint"
        else:
            return False, score, "stable"
        self.last_at = now
        self.last_pixels = pixels
        return True, score, reason


def _save_image(image, directory: Path) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        directory.chmod(0o700)
    target = directory / f"{uuid.uuid4().hex}.jpg"
    image = image.convert("RGB")
    image.thumbnail((1280, 720))
    image.save(target, format="JPEG", quality=85, optimize=False)
    if os.name != "nt":
        target.chmod(0o600)
    return str(target.resolve())


def list_monitors() -> list[dict]:
    """Return individual monitor choices, never the combined desktop."""
    try:
        import mss

        with mss.mss() as capture:
            return [
                {
                    "id": index,
                    "label": f"Display {index} ({m['width']} x {m['height']})",
                    "width": m["width"],
                    "height": m["height"],
                }
                for index, m in enumerate(capture.monitors)
                if index > 0
            ]
    except Exception as exc:
        raise CaptureError(
            "Screen capture unavailable; install mss and grant OS permission"
        ) from exc


def foreground_info() -> dict | None:
    """Best-effort foreground app and title without recording them.

    Windows uses Win32; macOS uses optional PyObjC AppKit/Quartz. No title
    can be assumed safe just because this API returned a value.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            user32.GetForegroundWindow.restype = wintypes.HWND
            user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
            user32.GetWindowTextLengthW.restype = ctypes.c_int
            user32.GetWindowTextW.argtypes = [
                wintypes.HWND,
                wintypes.LPWSTR,
                ctypes.c_int,
            ]
            user32.GetWindowThreadProcessId.argtypes = [
                wintypes.HWND,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.OpenProcess.argtypes = [
                wintypes.DWORD,
                wintypes.BOOL,
                wintypes.DWORD,
            ]
            kernel32.QueryFullProcessImageNameW.argtypes = [
                wintypes.HANDLE,
                wintypes.DWORD,
                wintypes.LPWSTR,
                ctypes.POINTER(wintypes.DWORD),
            ]
            kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
            kernel32.OpenProcess.restype = wintypes.HANDLE
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return None
            count = user32.GetWindowTextLengthW(hwnd)
            title = ctypes.create_unicode_buffer(count + 1)
            user32.GetWindowTextW(hwnd, title, count + 1)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            app = ""
            handle = kernel32.OpenProcess(0x1000, False, pid.value)
            if handle:
                try:
                    path = ctypes.create_unicode_buffer(32768)
                    length = wintypes.DWORD(len(path))
                    if kernel32.QueryFullProcessImageNameW(
                        handle, 0, path, ctypes.byref(length)
                    ):
                        app = Path(path.value).name
                finally:
                    kernel32.CloseHandle(handle)
            return (
                {"application": app, "title": title.value}
                if app or title.value
                else None
            )
        except Exception:
            return None
    if sys.platform == "darwin":
        try:
            import Quartz
            from AppKit import NSWorkspace

            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None:
                return None
            name = str(app.localizedName() or "")
            pid = int(app.processIdentifier())
            windows = Quartz.CGWindowListCopyWindowInfo(
                Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID
            )
            title = ""
            for window in windows or []:
                if (
                    window.get(Quartz.kCGWindowOwnerPID) == pid
                    and window.get(Quartz.kCGWindowLayer) == 0
                ):
                    title = str(window.get(Quartz.kCGWindowName) or "")
                    if title:
                        break
            return {"application": name, "title": title} if name or title else None
        except Exception:
            return None
    return None


def blocked_reason(excluded: list[str] | None = None) -> str | None:
    """Reject recognizable sensitive foreground UI, failing closed if unknown.

    This is a supplementary guard, not complete redaction or privacy isolation.
    Sensitive UI may be visible outside the foreground window, or under a title
    that doesn't identify it. Users must stop capture before opening it.
    """
    info = foreground_info()
    if info is None or not info.get("title") or not info.get("application"):
        return "Foreground app/title unavailable; screen capture paused for privacy"
    haystack = f"{info['application']} {info['title']}".casefold()
    sensitive = (
        "incognito",
        "private browsing",
        "inprivate",
        "private window",
        "password",
        "credential",
        "sign in",
        "sign-in",
        "log in",
        "login",
        "authenticator",
        "authentication",
        "verification code",
        "1password",
        "bitwarden",
        "keychain access",
        "keepass",
    )
    if any(term in haystack for term in sensitive):
        return "Sensitive foreground UI detected; screen capture paused"
    if any(
        str(term).strip().casefold() in haystack
        for term in excluded or []
        if str(term).strip()
    ):
        return "Excluded application or title; screen capture paused"
    return None


class ScreenCapture:
    """Caller-controlled sampling of one explicitly selected monitor.

    Caller must show a visible capture indicator and stop/pause controls.
    Supplementary foreground guard rejects known sensitive or excluded titles,
    but private windows and secrets are not reliably detectable. Stop before
    accessing sensitive content and select a dedicated monitor.
    """

    def __init__(
        self,
        monitor: int,
        evidence_dir,
        min_interval=1.0,
        max_interval=10.0,
        threshold=0.12,
        excluded=None,
    ):
        if not isinstance(monitor, int) or monitor <= 0:
            raise ValueError("Select an individual display (monitor ID > 0)")
        self.monitor = monitor
        self.excluded = list(excluded or [])
        self.evidence_dir = Path(evidence_dir)
        self.sampler = AdaptiveSampler(min_interval, max_interval, threshold)
        self._closed = False

    def sample(self) -> dict | None:
        if self._closed:
            return None
        now = time.monotonic()
        if not self.sampler.due(now):
            return None
        before = foreground_info()
        reason_blocked = blocked_reason(self.excluded)
        if reason_blocked or not before:
            raise CaptureError(reason_blocked or "Unknown foreground.")
        try:
            import mss

            Image = _pillow()
            with mss.mss() as capture:
                if self.monitor >= len(capture.monitors):
                    raise CaptureError("Selected display no longer exists")
                shot = capture.grab(capture.monitors[self.monitor])
                image = Image.frombytes("RGB", shot.size, shot.rgb)
        except CaptureError:
            raise
        except Exception as exc:
            raise CaptureError(
                "Screen sampling failed; check permission and selected monitor"
            ) from exc
        # Drop a frame if the focus changed during capture or a second check
        # now identifies sensitive UI. No image is persisted in that case.
        if before != foreground_info() or blocked_reason(self.excluded):
            raise CaptureError("Foreground changed. Capture stopped.")
        accepted, change, reason = self.sampler.consider(image, now)
        if not accepted:
            return None
        path = _save_image(image, self.evidence_dir)
        return _observe(
            f"display:{self.monitor}",
            "visual",
            f"Visual sample ({reason.replace('_', ' ')}); no semantic recognition performed.",
            {
                "change_score": round(change, 6),
                "selection_reason": reason,
                "width": image.width,
                "height": image.height,
                "analysis": "pixel-difference heuristic",
            },
            application=before["application"],
            image_path=path,
        )

    def close(self):
        self._closed = True


class WhisperCppTranscriber:
    """Optional local transcription with an existing explicit binary and model."""

    def __init__(self, executable, model):
        executable, model = Path(executable), Path(model)
        if not executable.is_file() or not model.is_file():
            raise CaptureError(
                "Select existing whisper.cpp binary and model; no model downloads performed"
            )
        self.executable, self.model = str(executable.resolve()), str(model.resolve())

    def transcribe(self, pcm: bytes, sample_rate=16000) -> str:
        with tempfile.TemporaryDirectory(prefix="backseat-whisper-") as directory:
            wav_path = Path(directory) / "segment.wav"
            with wave.open(str(wav_path), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(sample_rate)
                wav.writeframes(pcm)
            output = Path(directory) / "transcript"
            _run(
                [
                    self.executable,
                    "-m",
                    self.model,
                    "-f",
                    str(wav_path),
                    "-otxt",
                    "-of",
                    str(output),
                ],
                timeout=120,
            )
            text_path = output.with_suffix(".txt")
            if not text_path.exists():
                raise CaptureError("Local transcription did not return a transcript")
            return text_path.read_text(encoding="utf-8").strip()


class MediaCapture:
    """Process an explicitly authorized, finite, local media file."""

    def __init__(
        self,
        path,
        evidence_dir,
        min_interval=1.0,
        max_interval=10.0,
        threshold=0.12,
        transcriber=None,
        ffmpeg="ffmpeg",
        ffprobe="ffprobe",
    ):
        self.path = Path(path).expanduser().resolve()
        if not self.path.is_file():
            raise CaptureError("Select an existing local media file")
        self.evidence_dir = Path(evidence_dir)
        self.sampler = AdaptiveSampler(min_interval, max_interval, threshold)
        self.transcriber = transcriber
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self._closed = False

    def close(self):
        self._closed = True

    def observations(self) -> Iterator[dict]:
        try:
            metadata = json.loads(
                _run(
                    [
                        self.ffprobe,
                        "-v",
                        "error",
                        "-protocol_whitelist",
                        "file,pipe",
                        "-show_streams",
                        "-show_format",
                        "-of",
                        "json",
                        str(self.path),
                    ]
                )
            )
            duration = float(metadata["format"]["duration"])
        except (ValueError, KeyError, TypeError) as exc:
            raise CaptureError("Unsupported media or unknown duration") from exc
        if not math.isfinite(duration) or duration <= 0:
            raise CaptureError("Media duration must be positive and finite")
        streams = metadata.get("streams", [])
        video = any(
            s.get("codec_type") == "video"
            and not s.get("disposition", {}).get("attached_pic")
            for s in streams
        )
        audio = any(s.get("codec_type") == "audio" for s in streams)
        if not (video or audio):
            raise CaptureError("Selected file has no supported audiovisual stream")
        source = f"media:{self.path.name}"
        position = 0.0
        while not self._closed and position < duration - 1e-6:
            if video:
                data = _run(
                    [
                        self.ffmpeg,
                        "-v",
                        "error",
                        "-ss",
                        str(position),
                        "-protocol_whitelist",
                        "file,pipe",
                        "-i",
                        str(self.path),
                        "-map",
                        "0:V:0",
                        "-frames:v",
                        "1",
                        "-vf",
                        "scale=1280:720:force_original_aspect_ratio=decrease",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "png",
                        "-",
                    ]
                )
                if data:
                    Image = _pillow()
                    with Image.open(io.BytesIO(data)) as image:
                        accepted, score, reason = self.sampler.consider(image, position)
                        if accepted:
                            path = _save_image(image, self.evidence_dir)
                            yield _observe(
                                source,
                                "visual",
                                f"Media frame at {position:.2f}s ({reason.replace('_', ' ')}).",
                                {
                                    "offset_seconds": round(position, 6),
                                    "change_score": round(score, 6),
                                    "selection_reason": reason,
                                    "analysis": "pixel-difference heuristic, not semantic recognition",
                                },
                                image_path=path,
                            )
            if audio and not self._closed:
                segment = min(self.sampler.min_interval, duration - position)
                pcm = _run(
                    [
                        self.ffmpeg,
                        "-v",
                        "error",
                        "-ss",
                        str(position),
                        "-protocol_whitelist",
                        "file,pipe",
                        "-i",
                        str(self.path),
                        "-t",
                        str(segment),
                        "-map",
                        "0:a:0",
                        "-ac",
                        "1",
                        "-ar",
                        "16000",
                        "-f",
                        "s16le",
                        "-",
                    ]
                )
                evidence = _audio_evidence(pcm, 16000)
                evidence.update(
                    {"offset_seconds": round(position, 6), "duration_seconds": segment}
                )
                extra = {}
                summary = (
                    f"Media audio energy RMS {evidence['rms']:.4f} at {position:.2f}s."
                )
                if self.transcriber and pcm:
                    extra["transcript"] = self.transcriber.transcribe(pcm)
                    evidence["transcription"] = "local whisper.cpp"
                yield _observe(source, "audio", summary, evidence, **extra)
            position += self.sampler.min_interval


def list_audio_devices() -> list[dict]:
    try:
        import sounddevice as sd

        return [
            {"id": i, "label": str(d["name"]), "channels": int(d["max_input_channels"])}
            for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0
        ]
    except Exception as exc:
        raise CaptureError(
            "Audio inputs unavailable; install sounddevice and PortAudio"
        ) from exc


class AudioCapture:
    """Capture one explicitly chosen input device for a bounded time."""

    def __init__(self, device: int, sample_rate=16000, transcriber=None):
        if not isinstance(device, int) or device < 0 or sample_rate <= 0:
            raise ValueError("Select a valid audio input")
        self.device, self.sample_rate = device, sample_rate
        self.transcriber = transcriber
        self._closed = False

    def sample(self, seconds=1.0, *, include_pcm=False):
        if self._closed:
            return None
        if not 0 < seconds <= 30:
            raise ValueError("Audio sample must be between 0 and 30 seconds")
        try:
            import sounddevice as sd

            frames = max(1, round(seconds * self.sample_rate))
            with sd.RawInputStream(
                device=self.device,
                samplerate=self.sample_rate,
                channels=1,
                dtype="int16",
            ) as stream:
                data, overflow = stream.read(frames)
                pcm = bytes(data)
        except Exception as exc:
            raise CaptureError(
                "Audio capture failed; check permission and selected input"
            ) from exc
        if sys.byteorder != "little":
            samples = array.array("h")
            samples.frombytes(pcm)
            samples.byteswap()
            pcm = samples.tobytes()
        evidence = _audio_evidence(pcm, self.sample_rate)
        evidence["overflow"] = bool(overflow)
        extra = {"_pcm": pcm} if include_pcm else {}
        if self.transcriber:
            extra["transcript"] = self.transcriber.transcribe(pcm, self.sample_rate)
            evidence["transcription"] = "local whisper.cpp"
        return _observe(
            f"audio-device:{self.device}",
            "audio",
            f"Audio input energy RMS {evidence['rms']:.4f}.",
            evidence,
            confidence=0.9 if overflow else 1.0,
            **extra,
        )

    def close(self):
        self._closed = True
