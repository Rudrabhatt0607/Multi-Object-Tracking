"""Download and verify the two pretrained model weights during installation."""

from pathlib import Path
import shutil

from ultralytics import YOLO, YOLOWorld


root = Path(__file__).resolve().parent
target_dir = root / "models"
target_dir.mkdir(exist_ok=True)

for filename, constructor in (("yolo26n.pt", YOLO), ("yolov8s-worldv2.pt", YOLOWorld)):
    target = target_dir / filename
    if target.exists():
        constructor(str(target))
    else:
        source = root / filename
        constructor(str(source))  # Ultralytics downloads official weights if absent.
        if not source.exists():
            raise FileNotFoundError(f"Download did not create {source}")
        shutil.move(str(source), str(target))
    print(f"Ready: {target.name} ({target.stat().st_size / 1_000_000:.1f} MB)")
