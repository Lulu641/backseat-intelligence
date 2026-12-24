"""Explicit sources. All capture here runs synchronously on one worker."""

import ctypes
import sys
import time

from PIL import ImageGrab

from . import perception as px


def browser_frame(handle):
    """Read one compositor frame from the selected HWND. Never grab the desktop."""
    import threading
    from PIL import Image

    try:
        from windows_capture import WindowsCapture
    except ImportError as exc:
        raise px.CaptureError(
            "Browser capture requires windows-capture on 64-bit Windows."
        ) from exc
    capture = WindowsCapture(window_hwnd=handle, cursor_capture=False)
    ready = threading.Event()
    images = []

    @capture.event
    def on_frame_arrived(frame, control):
        try:
            images.append(
                Image.frombytes(
                    "RGB",
                    (frame.width, frame.height),
                    frame.frame_buffer.tobytes(),
                    "raw",
                    "BGRX",
                )
            )
        finally:
            control.stop()
            ready.set()

    @capture.event
    def on_closed():
        ready.set()

    worker = capture.start_free_threaded()
    if ready.wait(3):
        worker.wait()
    else:
        worker.stop()
    if not images:
        raise px.CaptureError("Windows could not supply a browser frame.")
    return images[0]


class WindowCapture:
    """Lock to the foreground Windows handle after the visible countdown."""

    def __init__(self, folder, excluded):
        if sys.platform != "win32":
            raise px.CaptureError("Window selection requires Windows.")
        self.folder = folder
        self.excluded = excluded
        self.sampler = px.AdaptiveSampler()
        self.active = ctypes.windll.user32.GetForegroundWindow
        self.active.restype = ctypes.c_void_p
        self.handle = self.active()
        self.info = px.foreground_info()
        self.check()

    def check(self):
        if (
            not self.handle
            or self.active() != self.handle
            or not self.info
            or px.blocked_reason(self.excluded)
            or self.info != px.foreground_info()
        ):
            raise px.CaptureError(
                "Window changed or sensitive foreground. Capture stopped."
            )

    def sample(self):
        self.check()
        if not self.sampler.due(time.monotonic()):
            return None
        browser = self.info["application"].casefold() in {
            "chrome.exe",
            "msedge.exe",
            "brave.exe",
            "firefox.exe",
            "opera.exe",
            "vivaldi.exe",
        }
        image = (
            browser_frame(self.handle)
            if browser
            else ImageGrab.grab(window=self.handle)
        )
        self.check()
        use, score, reason = self.sampler.consider(image, time.monotonic())
        if use:
            return px._observe(
                "window",
                "visual",
                "Window sample · " + reason.replace("_", " "),
                {"change_score": score, "selection_reason": reason},
                application=self.info["application"],
                image_path=px._save_image(image, self.folder),
            )


def loopback():
    import soundcard

    speaker = soundcard.default_speaker()
    mic = soundcard.get_microphone(speaker.id, include_loopback=True)
    if not mic.isloopback:
        raise px.CaptureError("No system loopback. Select a specific input.")
    return mic


def live(settings, folder, gate):
    excluded = settings["excluded"].split(",")
    screen = None
    if settings["source"] == "Window":
        for _ in range(40):
            if not gate():
                return
            time.sleep(0.1)
        screen = WindowCapture(folder, excluded)
    if settings["source"] == "Display":
        screen = px.ScreenCapture(settings["monitor"], folder, excluded=excluded)
    audio = settings["audio"]
    mic = None
    if audio == "System output":
        mic = loopback()
    elif isinstance(audio, int):
        mic = px.AudioCapture(audio)
    if screen is None and mic is None:
        raise px.CaptureError("Select an audio input.")
    start = time.monotonic()
    while gate():
        reason = px.blocked_reason(excluded)
        if reason:
            raise px.CaptureError(reason)
        before = px.foreground_info()
        if not before:
            raise px.CaptureError("Unknown foreground.")
        if screen:
            obs = screen.sample()
            if obs:
                obs["evidence"]["offset_seconds"] = time.monotonic() - start
                yield obs
        if mic is None:
            time.sleep(0.18)
            continue
        if not gate():
            return
        if isinstance(screen, WindowCapture):
            screen.check()
        if px.blocked_reason(excluded) or before != px.foreground_info():
            raise px.CaptureError("Foreground changed before audio capture.")
        offset = time.monotonic() - start
        if audio == "System output":
            frames = mic.record(samplerate=16000, numframes=16000)
            pcm = (frames.mean(axis=1).clip(-1, 1) * 32767).astype("<i2").tobytes()
            evidence = px._audio_evidence(pcm, 16000)
            obs = px._observe(
                "audio:loopback",
                "audio",
                f"System output · RMS {evidence['rms']:.4f}",
                evidence,
            )
        else:
            obs = mic.sample(include_pcm=True)
            pcm = obs.pop("_pcm")
        if px.blocked_reason(excluded) or before != px.foreground_info():
            raise px.CaptureError("Foreground changed. Audio discarded.")
        if not gate():
            return
        if settings.get("transcriber"):
            obs["transcript"] = settings["transcriber"].transcribe(pcm)
        obs["evidence"].update(offset_seconds=offset, duration_seconds=1)
        yield obs


def observe(config, folder, gate):
    if config["source"] == "Media":
        media = px.MediaCapture(
            config["path"], folder, transcriber=config.get("transcriber")
        )
        iterator = media.observations()
        try:
            while gate():
                item = next(iterator, None)
                if item is None:
                    return
                yield item
        finally:
            media.close()
    else:
        yield from live(config, folder, gate)
