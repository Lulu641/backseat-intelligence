import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backseat.perception import (
    AdaptiveSampler,
    AudioCapture,
    CaptureError,
    MediaCapture,
    ScreenCapture,
    blocked_reason,
    pcm_rms,
)


class PerceptionTests(unittest.TestCase):
    def test_sampling(self):
        from PIL import Image

        black = Image.new("RGB", (32, 32))
        white = Image.new("RGB", (32, 32), "white")
        s = AdaptiveSampler(1, 5, 0.2)
        self.assertEqual(s.consider(black, 0), (True, 0.0, "initial"))
        self.assertFalse(s.consider(white, 0.5)[0])
        self.assertFalse(s.consider(black, 1)[0])
        self.assertEqual(s.consider(white, 2), (True, 1.0, "visual_change"))
        self.assertEqual(s.consider(white, 7), (True, 0.0, "periodic_checkpoint"))

    def test_rms(self):
        self.assertAlmostEqual(pcm_rms(b"\x00\x00"), 0)
        self.assertAlmostEqual(pcm_rms(b"\x00\x40\x00\xc0"), 0.5)

    def test_explicit_source_validation(self):
        with self.assertRaises(ValueError):
            ScreenCapture(0, ".")
        with self.assertRaises(ValueError):
            AudioCapture(-1)
        with self.assertRaises(CaptureError):
            MediaCapture("/does-not-exist", ".")

    def test_closed_sources_do_not_capture(self):
        screen = ScreenCapture(1, ".")
        screen.close()
        self.assertIsNone(screen.sample())
        audio = AudioCapture(0)
        audio.close()
        self.assertIsNone(audio.sample())

    def test_foreground_privacy_guard(self):
        with patch("backseat.perception.foreground_info", return_value=None):
            self.assertIn("unavailable", blocked_reason())
        with patch(
            "backseat.perception.foreground_info",
            return_value={"application": "Browser", "title": "Incognito"},
        ):
            self.assertIn("Sensitive", blocked_reason())
        with patch(
            "backseat.perception.foreground_info",
            return_value={"application": "Editor", "title": "Project"},
        ):
            self.assertIsNone(blocked_reason())
            self.assertIn("Excluded", blocked_reason(["editor"]))
        with patch("backseat.perception.foreground_info", return_value=None):
            with self.assertRaises(CaptureError):
                ScreenCapture(1, ".").sample()

    @unittest.skipUnless(
        shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg"
    )
    def test_real_authorized_local_media(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            # Synthetic visual test fixture, no external or copyrighted content.
            path = d / "sample.mp4"
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=64x64:r=5:d=2",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(path),
                ],
                check=True,
            )
            obs = list(
                MediaCapture(
                    path, d / "evidence", min_interval=0.5, max_interval=1
                ).observations()
            )
            self.assertGreaterEqual(len(obs), 2)
            self.assertEqual(obs[0]["kind"], "visual")
            self.assertEqual(obs[0]["evidence"]["offset_seconds"], 0)
            self.assertTrue(Path(obs[0]["image_path"]).is_file())
            self.assertEqual(
                obs[1]["evidence"]["selection_reason"], "periodic_checkpoint"
            )


if __name__ == "__main__":
    unittest.main()
