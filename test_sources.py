"""Source workflow checks without requiring a physical camera."""

import sys
import types
import unittest
from unittest.mock import patch


if "cv2" not in sys.modules:
    try:
        import cv2
    except ImportError:
        cv2 = types.ModuleType("cv2")
        cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY, cv2.CAP_FFMPEG = 1, 2, 0, 3
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, cv2.CAP_PROP_READ_TIMEOUT_MSEC = 53, 54
        cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_BUFFERSIZE = 10, 11, 12
        cv2.error = RuntimeError
        cv2.VideoCapture = lambda *_: None
        cv2.IMREAD_COLOR = 1
        cv2.imdecode = lambda *_: object()
        sys.modules["cv2"] = cv2

import camera_sources as cs


class Capture:
    def __init__(self, opened=True, readable=True):
        self.opened = opened
        self.readable = readable
        self.released = False

    def isOpened(self):
        return self.opened

    def read(self):
        return (True, object()) if self.readable else (False, None)

    def set(self, *_):
        return True

    def release(self):
        self.released = True


class SourceTests(unittest.TestCase):
    def test_valid_network_modes_and_secret_redaction(self):
        a = cs.network_source("rtsp://user:secret@192.168.1.10:554/live?token=xyz")
        self.assertEqual(a.kind, "stream")
        self.assertEqual(a.label, "rtsp://192.168.1.10:554/live")
        self.assertEqual(cs.network_source("http://cam/snapshot.jpg", True).kind, "snapshot")
        for bad in ("", "192.168.1.10", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                cs.network_source(bad)
        with self.assertRaises(ValueError):
            cs.network_source("rtsp://cam/live", True)

    def test_fallback_camera_backend_and_release(self):
        failed = Capture(False)
        working = Capture(True)
        with patch.object(cs.cv2, "VideoCapture", side_effect=[failed, working]) as make:
            got = cs.open_capture(cs.Source("camera", 2, "Camera 2"))
        self.assertIs(got, working)
        self.assertTrue(failed.released)
        self.assertEqual(make.call_count, 2)

    def test_discovery_checks_frames_and_releases_devices(self):
        bad = Capture(True, False)
        good = Capture(True)
        with patch.object(cs, "open_capture", side_effect=[None, good, bad]):
            self.assertEqual(cs.discover_cameras(3), [1])
        self.assertTrue(good.released)
        self.assertTrue(bad.released)

    def test_snapshot_auth_header_without_url_credentials(self):
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *_):
                pass
            def read(self, _):
                return b"image"
        with patch.object(cs, "urlopen", return_value=Response()) as request, patch.object(cs.cv2, "imdecode", return_value=object(), create=True):
            cs.read_snapshot("http://user:password@cam.local/frame.jpg?size=1")
        req = request.call_args.args[0]
        self.assertEqual(req.full_url, "http://cam.local/frame.jpg?size=1")
        self.assertTrue(req.get_header("Authorization").startswith("Basic "))


if __name__ == "__main__":
    unittest.main()
