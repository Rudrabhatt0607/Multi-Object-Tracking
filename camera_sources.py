"""Source discovery and decoding, kept separate from the Tk interface."""

from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit
from urllib.parse import unquote
from urllib.request import Request, urlopen
from base64 import b64encode

import cv2
import numpy as np


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass(frozen=True)
class Source:
    kind: str  # camera, media, stream, snapshot
    value: int | str
    label: str


def safe_label(url: str) -> str:
    """Strip credentials and query strings from network addresses shown in UI/logs."""
    p = urlsplit(url)
    host = p.hostname or ""
    if p.port:
        host += f":{p.port}"
    return urlunsplit((p.scheme, host, p.path, "", ""))


def network_source(url: str, snapshot: bool = False) -> Source:
    url = url.strip()
    p = urlsplit(url)
    allowed = ("http", "https") if snapshot else ("rtsp", "rtsps", "http", "https")
    if p.scheme.lower() not in allowed or not p.hostname:
        raise ValueError("Enter a full RTSP or HTTP(S) URL. JPEG snapshot mode needs HTTP(S).")
    return Source("snapshot" if snapshot else "stream", url, safe_label(url))


def discover_cameras(max_index: int = 6) -> list[int]:
    found = []
    for index in range(max_index):
        cap = open_capture(Source("camera", index, f"Camera {index}"))
        if cap is not None:
            try:
                ok, frame = cap.read()
                if ok and frame is not None:
                    found.append(index)
            except cv2.error:
                pass
            finally:
                cap.release()
    return found


def open_capture(source: Source):
    if source.kind == "camera":
        backends = [cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY]
    else:
        backends = [cv2.CAP_FFMPEG, cv2.CAP_ANY] if source.kind == "stream" else [cv2.CAP_ANY]
    for backend in backends:
        try:
            if source.kind == "stream" and backend == cv2.CAP_FFMPEG:
                cap = cv2.VideoCapture(source.value, backend,
                    [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000])
            else:
                cap = cv2.VideoCapture(source.value, backend)
            if cap.isOpened():
                if source.kind == "camera":
                    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                return cap
            cap.release()
        except (cv2.error, TypeError):
            continue
    return None


def read_snapshot(url: str):
    parsed = urlsplit(url)
    host = parsed.hostname or ""
    if ":" in host:
        host = f"[{host}]"
    if parsed.port:
        host += f":{parsed.port}"
    clean_url = urlunsplit((parsed.scheme, host, parsed.path, parsed.query, parsed.fragment))
    headers = {"User-Agent": "SentinelLite/1.1"}
    if parsed.username is not None:
        credentials = f"{unquote(parsed.username)}:{unquote(parsed.password or '')}"
        headers["Authorization"] = "Basic " + b64encode(credentials.encode("utf-8")).decode("ascii")
    with urlopen(Request(clean_url, headers=headers), timeout=5) as response:
        data = response.read(8_000_001)
    if len(data) > 8_000_000:
        raise ValueError("JPEG response exceeds 8 MB")
    frame = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("URL did not return a readable JPEG/PNG image")
    return frame


def wait_or_stop(stop_event, seconds: float) -> bool:
    """Return True when cancellation interrupts a reconnect delay."""
    return stop_event.wait(seconds)
