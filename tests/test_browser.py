"""Never read a user's actual browser during automated tests."""

from unittest.mock import Mock
import pytest
from PIL import Image
from backseat import capture


def test_browser_hwnd_only(tmp_path, monkeypatch):
    source = capture.WindowCapture.__new__(capture.WindowCapture)
    source.folder = tmp_path
    source.sampler = capture.px.AdaptiveSampler()
    source.handle = 41
    source.check = Mock()
    source.info = {"application": "chrome.exe"}
    native = Mock(return_value=Image.new("RGB", (160, 90), "blue"))
    monkeypatch.setattr(capture, "browser_frame", native)
    monkeypatch.setattr(
        capture.ImageGrab, "grab", lambda **kw: pytest.fail("Unexpected capture")
    )
    row = source.sample()
    native.assert_called_once_with(41)
    assert row["application"] == "chrome.exe"
    assert source.check.call_count == 2
    assert source.sample() is None
    assert native.call_count == 1


def test_browser_focus_change_discards_frame(tmp_path, monkeypatch):
    source = capture.WindowCapture.__new__(capture.WindowCapture)
    source.folder = tmp_path
    source.sampler = capture.px.AdaptiveSampler()
    source.handle = 88
    source.check = Mock(side_effect=[None, capture.px.CaptureError("changed")])
    source.info = {"application": "msedge.exe"}
    monkeypatch.setattr(
        capture, "browser_frame", lambda hwnd: Image.new("RGB", (64, 64))
    )
    with pytest.raises(capture.px.CaptureError):
        source.sample()
    assert not list(tmp_path.iterdir())
