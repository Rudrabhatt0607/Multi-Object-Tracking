"""Sentinel Lite: local, CPU-friendly object detection dashboard."""

from __future__ import annotations

import csv
import queue
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk
from ultralytics import YOLO, YOLOWorld
from camera_sources import Source, IMAGE_EXT, discover_cameras, network_source, open_capture, read_snapshot, wait_or_stop
from detection_classes import resolve_filters


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "models" / "yolo26n.pt"
WATCH_MODEL = ROOT / "models" / "yolov8s-worldv2.pt"
OUTPUT = ROOT / "outputs"
SNAPSHOTS = OUTPUT / "snapshots"
RECORDINGS = OUTPUT / "recordings"
EVENTS = OUTPUT / "events.csv"
for folder in (SNAPSHOTS, RECORDINGS):
    folder.mkdir(parents=True, exist_ok=True)

COLOURS = {"bg": "#0b1220", "panel": "#142033", "field": "#1d2b40", "text": "#e6edf7", "muted": "#91a4be", "accent": "#30c7b4", "warn": "#ffba5c"}


class Sentinel(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Sentinel Lite | Object Detection")
        self.geometry("1320x810")
        self.minsize(950, 660)
        self.configure(bg=COLOURS["bg"])
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.messages = queue.Queue(maxsize=8)
        self.stop_flag = threading.Event()
        self.worker = None
        self.model = None
        self.watch_model = None
        self.latest = None
        self.frame_size = (640, 360)
        self.zone = None  # Normalized coordinates, independent of display size.
        self.drag_start = None
        self.source = None
        self.generation = 0
        self.pending = None
        self.camera_indices = []
        self.camera_choice = tk.StringVar(value="Camera 0")
        self.network_mode = tk.StringVar(value="RTSP / IP video stream")
        self.started = 0
        self.conf = tk.DoubleVar(value=0.35)
        self.size = tk.StringVar(value="320")
        self.skip = tk.StringVar(value="2")
        self.classes = tk.StringVar(value="person, car, phone, bottle, bag, laptop")
        self.zone_only = tk.BooleanVar(value=False)
        self.motion_only = tk.BooleanVar(value=False)
        self.record = tk.BooleanVar(value=False)
        self.alert = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="Ready · choose a source")
        self.counts = tk.StringVar(value="No detections yet")
        self.fps = tk.StringVar(value="0.0 FPS")
        self._build()
        self.after(80, self._drain)

    def _build(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background=COLOURS["bg"])
        style.configure("Panel.TFrame", background=COLOURS["panel"])
        style.configure("TLabel", background=COLOURS["bg"], foreground=COLOURS["text"], font=("Segoe UI", 10))
        style.configure("Panel.TLabel", background=COLOURS["panel"], foreground=COLOURS["text"], font=("Segoe UI", 10))
        style.configure("TButton", background=COLOURS["field"], foreground=COLOURS["text"], padding=8, font=("Segoe UI", 10))
        style.map("TButton", background=[("active", "#284761")])
        style.configure("TCheckbutton", background=COLOURS["panel"], foreground=COLOURS["text"], font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", COLOURS["panel"])], foreground=[("active", COLOURS["text"])])
        style.configure("TEntry", fieldbackground=COLOURS["field"], foreground=COLOURS["text"], insertcolor=COLOURS["text"])
        style.configure("TCombobox", fieldbackground=COLOURS["field"], foreground=COLOURS["text"])
        top = ttk.Frame(self)
        top.pack(fill="x", padx=20, pady=(17, 12))
        tk.Label(top, text="◉  SENTINEL LITE", bg=COLOURS["bg"], fg=COLOURS["accent"], font=("Segoe UI", 22, "bold")).pack(side="left")
        tk.Label(top, text="LOCAL OBJECT DETECTION", bg=COLOURS["bg"], fg=COLOURS["muted"], font=("Segoe UI", 10)).pack(side="left", padx=18, pady=10)
        ttk.Label(top, textvariable=self.fps).pack(side="right")
        main = ttk.Frame(self)
        main.pack(fill="both", expand=True, padx=20)
        main.columnconfigure(0, weight=4)
        main.columnconfigure(1, weight=1, minsize=295)
        main.rowconfigure(0, weight=1)
        left = ttk.Frame(main, style="Panel.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.canvas = tk.Canvas(left, bg="#07101b", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True, padx=10, pady=10)
        self.canvas.create_text(470, 280, text="CHOOSE A SOURCE TO START", fill=COLOURS["muted"], font=("Segoe UI", 18), tags="placeholder")
        self.canvas.bind("<ButtonPress-1>", self._zone_start)
        self.canvas.bind("<ButtonRelease-1>", self._zone_end)
        self.canvas.bind("<Configure>", lambda _: self._show_frame())
        sidebar = ttk.Frame(main, style="Panel.TFrame")
        sidebar.grid(row=0, column=1, sticky="nsew")
        sidebar_canvas = tk.Canvas(sidebar, bg=COLOURS["panel"], highlightthickness=0)
        sidebar_scroll = ttk.Scrollbar(sidebar, orient="vertical", command=sidebar_canvas.yview)
        sidebar_canvas.configure(yscrollcommand=sidebar_scroll.set)
        sidebar_scroll.pack(side="right", fill="y")
        sidebar_canvas.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(sidebar_canvas, style="Panel.TFrame", padding=17)
        window = sidebar_canvas.create_window((0, 0), window=right, anchor="nw")
        right.bind("<Configure>", lambda _: sidebar_canvas.configure(scrollregion=sidebar_canvas.bbox("all")))
        sidebar_canvas.bind("<Configure>", lambda e: sidebar_canvas.itemconfigure(window, width=e.width))
        def heading(s):
            tk.Label(right, text=s, bg=COLOURS["panel"], fg=COLOURS["accent"], font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(14, 8))
        heading("SOURCE")
        row = ttk.Frame(right, style="Panel.TFrame")
        row.pack(fill="x")
        ttk.Button(row, text="Scan cameras", command=self.scan_cameras).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(row, text="Upload media", command=self.pick_file).pack(side="left", expand=True, fill="x")
        camera_row = ttk.Frame(right, style="Panel.TFrame")
        camera_row.pack(fill="x", pady=(8, 0))
        self.camera_picker = ttk.Combobox(camera_row, textvariable=self.camera_choice, values=("Camera 0",), width=15)
        self.camera_picker.pack(side="left", expand=True, fill="x", padx=(0, 4))
        ttk.Button(camera_row, text="Open camera", command=self.start_camera).pack(side="left")
        ttk.Combobox(right, textvariable=self.network_mode, values=("RTSP / IP video stream", "HTTP JPEG snapshots"), state="readonly").pack(fill="x", pady=(8, 0))
        self.url = ttk.Entry(right)
        self.url.pack(fill="x", pady=(9, 5))
        self.url.insert(0, "rtsp:// or http:// camera address")
        ttk.Button(right, text="Connect IP camera", command=self.start_url).pack(fill="x")
        heading("DETECTION FILTERS")
        ttk.Label(right, text="Classes (phone, watch, bottle, bag, laptop…)", style="Panel.TLabel").pack(anchor="w")
        ttk.Entry(right, textvariable=self.classes).pack(fill="x", pady=(4, 9))
        presets = ttk.Frame(right, style="Panel.TFrame")
        presets.pack(fill="x", pady=(0, 5))
        ttk.Button(presets, text="Everyday", command=lambda: self.classes.set("phone, watch, bottle, bag, laptop")).pack(side="left", expand=True, fill="x")
        ttk.Button(presets, text="Security", command=lambda: self.classes.set("person, car, bicycle, motorcycle, bus, truck")).pack(side="left", expand=True, fill="x", padx=4)
        ttk.Button(presets, text="All", command=lambda: self.classes.set("")).pack(side="left", expand=True, fill="x")
        ttk.Label(right, text="Watch uses a separate, slower model", style="Panel.TLabel").pack(anchor="w")
        ttk.Label(right, text="Confidence", style="Panel.TLabel").pack(anchor="w")
        tk.Scale(right, from_=0.1, to=0.9, resolution=0.05, orient="horizontal", variable=self.conf, bg=COLOURS["panel"], fg=COLOURS["text"], highlightthickness=0, troughcolor=COLOURS["field"], activebackground=COLOURS["accent"]).pack(fill="x")
        ttk.Checkbutton(right, text="Only detect inside drawn zone", variable=self.zone_only).pack(anchor="w", pady=3)
        ttk.Checkbutton(right, text="Only run inference when motion is present", variable=self.motion_only).pack(anchor="w", pady=3)
        ttk.Button(right, text="Clear detection zone", command=self.clear_zone).pack(fill="x", pady=(5, 0))
        heading("PERFORMANCE")
        r = ttk.Frame(right, style="Panel.TFrame")
        r.pack(fill="x")
        ttk.Label(r, text="Input size", style="Panel.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self.size, values=("256", "320", "416", "640"), state="readonly", width=6).pack(side="right")
        r = ttk.Frame(right, style="Panel.TFrame")
        r.pack(fill="x", pady=8)
        ttk.Label(r, text="Process every N frames", style="Panel.TLabel").pack(side="left")
        ttk.Combobox(r, textvariable=self.skip, values=("1", "2", "3", "5", "10"), state="readonly", width=6).pack(side="right")
        heading("EVIDENCE & ALERTS")
        ttk.Checkbutton(right, text="Record annotated video", variable=self.record).pack(anchor="w")
        ttk.Checkbutton(right, text="Log detections and alert", variable=self.alert).pack(anchor="w", pady=4)
        ttk.Button(right, text="Save snapshot", command=self.snapshot).pack(fill="x", pady=(7, 0))
        ttk.Button(right, text="Open output folder", command=lambda: __import__("os").startfile(OUTPUT)).pack(fill="x", pady=4)
        heading("LIVE SUMMARY")
        ttk.Label(right, textvariable=self.counts, style="Panel.TLabel", wraplength=270).pack(anchor="w")
        ttk.Button(right, text="■  Stop", command=self.stop).pack(side="bottom", fill="x", pady=(10, 0))
        foot = ttk.Frame(self)
        foot.pack(fill="x", padx=22, pady=12)
        ttk.Label(foot, textvariable=self.status).pack(side="left")
        ttk.Label(foot, text="Drag on video to define a detection zone  •  Processing stays on this PC").pack(side="right")

    def pick_file(self):
        path = filedialog.askopenfilename(filetypes=[("Media", "*.mp4 *.avi *.mov *.mkv *.webm *.jpg *.jpeg *.png *.bmp *.webp"), ("All files", "*.*")])
        if path:
            self.start(Source("media", path, Path(path).name))

    def scan_cameras(self):
        if self.worker and self.worker.is_alive():
            self.status.set("Stop the current source before scanning cameras")
            return
        self.status.set("Scanning built-in and USB cameras…")
        generation = self.generation
        threading.Thread(target=lambda: self._emit(generation, "cameras", discover_cameras()), daemon=True).start()

    def start_camera(self):
        try:
            index = int(self.camera_choice.get().split()[-1])
        except ValueError:
            messagebox.showerror("Camera", "Select a camera index.")
            return
        self.start(Source("camera", index, f"Camera {index}"))

    def start_url(self):
        url = self.url.get().strip()
        if not url or url == "rtsp:// or http:// camera address":
            messagebox.showinfo("Stream URL", "Enter an RTSP or HTTP stream URL first.")
            return
        try:
            self.start(network_source(url, self.network_mode.get() == "HTTP JPEG snapshots"))
        except ValueError as exc:
            messagebox.showerror("Stream URL", str(exc))

    def start(self, source: Source):
        if self.worker and self.worker.is_alive():
            self.stop_flag.set()
            self.pending = source
            self.status.set("Switching source…")
            self.after(100, self._start_pending)
            return
        self._launch(source)

    def _start_pending(self):
        if self.pending is None:
            return
        if self.worker and self.worker.is_alive():
            self.after(100, self._start_pending)
            return
        source, self.pending = self.pending, None
        self._launch(source)

    def _launch(self, source):
        self.generation += 1
        self.source = source
        self.stop_flag = threading.Event()
        self.started = time.monotonic()
        self.latest = None
        self.canvas.delete("all")
        self.counts.set("Waiting for frames…")
        self.status.set("Loading model and opening source…")
        settings = {"requested": [x.strip().lower() for x in self.classes.get().split(",") if x.strip()],
                    "conf": float(self.conf.get()), "imgsz": int(self.size.get()),
                    "skip": int(self.skip.get()), "zone": self.zone if self.zone_only.get() else None,
                    "motion": self.motion_only.get(), "record": self.record.get(), "alert": self.alert.get()}
        self.worker = threading.Thread(target=self._run, args=(source, self.stop_flag, settings, self.generation), daemon=True)
        self.worker.start()

    def stop(self):
        self.pending = None
        if self.worker and self.worker.is_alive():
            self.stop_flag.set()
            self.status.set("Stopping…")

    def _settings(self, config):
        requested = config.pop("requested")
        classes, watch, unknown = resolve_filters(requested, self.model.names)
        if unknown:
            raise ValueError("Unknown class: " + ", ".join(unknown) + ". Use a listed COCO class, or leave blank for all.")
        config["classes"] = classes
        config["watch"] = watch
        return config

    def _emit(self, generation, kind, *args):
        item = (generation, kind, *args)
        try:
            self.messages.put_nowait(item)
        except queue.Full:
            try:
                self.messages.get_nowait()
            except queue.Empty:
                pass
            try:
                self.messages.put_nowait(item)
            except queue.Full:
                pass

    def _run(self, source, stopped, settings, generation):
        capture = None
        writer = None
        last_alert = {}
        try:
            if self.model is None:
                if not MODEL.exists():
                    raise FileNotFoundError(f"Model missing: {MODEL}. Run install.ps1 first.")
                self.model = YOLO(str(MODEL))
            self.model.to("cpu")
            config = self._settings(settings)
            if config["watch"]:
                if not WATCH_MODEL.exists():
                    raise FileNotFoundError("Watch model missing. Run install.ps1 to download it.")
                if self.watch_model is None:
                    self.watch_model = YOLOWorld(str(WATCH_MODEL))
                    self.watch_model.to("cpu")
                    self.watch_model.set_classes(["wristwatch"])
            is_image = source.kind == "media" and Path(source.value).suffix.lower() in IMAGE_EXT
            if is_image:
                img = cv2.imread(source.value)
                if img is None:
                    raise RuntimeError("Image could not be opened")
                frames = [img]
            else:
                if source.kind != "snapshot":
                    capture = open_capture(source)
                    if capture is None:
                        raise RuntimeError("Could not open source. Check camera permissions, URL, credentials, and network connection.")
                def read_frames():
                    nonlocal capture
                    failures = 0
                    while not stopped.is_set():
                        try:
                            if source.kind == "snapshot":
                                frame = read_snapshot(source.value)
                                ok = True
                            else:
                                ok, frame = capture.read()
                        except Exception:
                            ok, frame = False, None
                        if not ok or frame is None:
                            if source.kind == "media":
                                break
                            failures += 1
                            if failures > 5:
                                raise RuntimeError("Camera disconnected after repeated reconnect attempts")
                            self._emit(generation, "status", f"Connection lost; retry {failures}/5…")
                            if capture is not None:
                                capture.release()
                                capture = None
                            if wait_or_stop(stopped, min(failures * 2, 8)):
                                break
                            if source.kind != "snapshot":
                                capture = open_capture(source)
                            continue
                        failures = 0
                        yield frame
                        if source.kind == "snapshot" and wait_or_stop(stopped, .5):
                            break
                frames = read_frames()
            previous_gray = None
            last_boxes = []
            watch_boxes = []
            frame_no = 0
            window_start = time.monotonic()
            for item in frames:
                if stopped.is_set():
                    break
                frame = item
                frame_no += 1
                h, w = frame.shape[:2]
                display = frame.copy()
                moving = True
                if config["motion"]:
                    gray = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
                    gray = cv2.GaussianBlur(gray, (7, 7), 0)
                    if previous_gray is not None:
                        moving = cv2.countNonZero(cv2.threshold(cv2.absdiff(gray, previous_gray), 22, 255, cv2.THRESH_BINARY)[1]) > 90
                    previous_gray = gray
                should_detect = (is_image or (frame_no - 1) % config["skip"] == 0) and moving
                if should_detect and config["classes"] != []:
                    result = self.model.predict(frame, imgsz=config["imgsz"], conf=config["conf"], classes=config["classes"], device="cpu", verbose=False)[0]
                    last_boxes = []
                    for box in result.boxes:
                        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                        if config["zone"]:
                            zx1, zy1, zx2, zy2 = config["zone"]
                            cx, cy = (x1 + x2) / (2 * w), (y1 + y2) / (2 * h)
                            if not (zx1 <= cx <= zx2 and zy1 <= cy <= zy2):
                                continue
                        name = self.model.names[int(box.cls[0])]
                        last_boxes.append((x1, y1, x2, y2, name, float(box.conf[0])))
                elif config["motion"] and not moving:
                    last_boxes = []
                if config["watch"] and should_detect and (is_image or (frame_no - 1) % max(8, config["skip"] * 3) == 0):
                    watch_boxes = []
                    watch_result = self.watch_model.predict(frame, imgsz=max(320, config["imgsz"]), conf=config["conf"], device="cpu", verbose=False)[0]
                    for box in watch_result.boxes:
                        x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                        if config["zone"]:
                            a, b, c, d = config["zone"]
                            if not (a <= (x1+x2)/(2*w) <= c and b <= (y1+y2)/(2*h) <= d):
                                continue
                        watch_boxes.append((x1, y1, x2, y2, "watch", float(box.conf[0])))
                elif config["motion"] and not moving:
                    watch_boxes = []
                boxes = last_boxes + watch_boxes
                counts = Counter(b[4] for b in boxes)
                for x1, y1, x2, y2, name, score in boxes:
                    colour = (180, 199, 48) if name == "person" else (240, 184, 88)
                    cv2.rectangle(display, (x1, y1), (x2, y2), colour, 2)
                    label = f"{name} {score:.0%}"
                    cv2.rectangle(display, (x1, max(0, y1 - 25)), (x1 + max(90, 11 * len(label)), y1), colour, -1)
                    cv2.putText(display, label, (x1 + 4, max(14, y1 - 7)), cv2.FONT_HERSHEY_SIMPLEX, .52, (8, 16, 28), 2)
                if config["zone"]:
                    a, b, c, d = config["zone"]
                    cv2.rectangle(display, (int(a*w), int(b*h)), (int(c*w), int(d*h)), (220, 170, 80), 2)
                cv2.putText(display, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), (12, h - 14), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 2)
                if config["record"] and not is_image:
                    if writer is None:
                        target = RECORDINGS / f"recording_{datetime.now():%Y%m%d_%H%M%S}.mp4"
                        fps = capture.get(cv2.CAP_PROP_FPS) if capture is not None else 2
                        fps = fps if 5 <= fps <= 60 else 20
                        writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
                        if not writer.isOpened():
                            raise RuntimeError("Video encoder unavailable; turn recording off")
                    writer.write(display)
                if config["alert"]:
                    now = time.monotonic()
                    for name, count in counts.items():
                        if now - last_alert.get(name, -100) >= 10:
                            last_alert[name] = now
                            self._log(name, count, source.label)
                rgb = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
                rate = frame_no / max(0.01, time.monotonic() - window_start)
                self._emit(generation, "frame", rgb, counts, rate)
                if is_image:
                    break
            self._emit(generation, "status", "Image processed" if is_image else "Source stopped / video finished")
        except Exception as exc:
            self._emit(generation, "error", str(exc))
        finally:
            if capture is not None:
                capture.release()
            if writer is not None:
                writer.release()

    def _log(self, name, count, source):
        new = not EVENTS.exists()
        with EVENTS.open("a", newline="", encoding="utf-8") as file:
            out = csv.writer(file)
            if new:
                out.writerow(["timestamp", "source", "object", "count"])
            out.writerow([datetime.now().isoformat(timespec="seconds"), str(source), name, count])

    def _drain(self):
        try:
            while True:
                msg = self.messages.get_nowait()
                if msg[0] != self.generation:
                    continue
                if self.pending is not None and msg[1] != "cameras":
                    continue
                if msg[1] == "cameras":
                    self.camera_indices = msg[2]
                    choices = [f"Camera {i}" for i in self.camera_indices]
                    self.camera_picker.configure(values=choices or ("Camera 0",))
                    self.camera_choice.set(choices[0] if choices else "Camera 0")
                    self.status.set(f"Found {len(choices)} camera(s)" if choices else "No local camera found; check Windows camera permissions")
                elif msg[1] == "frame":
                    self.latest = msg[2]
                    self.frame_size = (self.latest.shape[1], self.latest.shape[0])
                    self.counts.set(", ".join(f"{n}: {v}" for n, v in msg[3].most_common()) or "No objects in current frame")
                    self.fps.set(f"{msg[4]:.1f} processed FPS")
                    self.status.set("Monitoring · " + self.source.label)
                    self._show_frame()
                elif msg[1] == "error":
                    self.status.set("Error · " + msg[2])
                    messagebox.showerror("Sentinel Lite", msg[2])
                else:
                    self.status.set(msg[2])
        except queue.Empty:
            pass
        self.after(80, self._drain)

    def _show_frame(self):
        if self.latest is None:
            return
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        w, h = self.frame_size
        factor = min(cw / w, ch / h)
        dw, dh = max(1, int(w * factor)), max(1, int(h * factor))
        self.offset = ((cw - dw) // 2, (ch - dh) // 2, dw, dh)
        image = Image.fromarray(self.latest).resize((dw, dh), Image.Resampling.BILINEAR)
        self.photo = ImageTk.PhotoImage(image)
        self.canvas.delete("all")
        self.canvas.create_image(self.offset[0], self.offset[1], image=self.photo, anchor="nw")
        if self.zone:
            a, b, c, d = self.zone
            x, y, width, height = self.offset
            self.canvas.create_rectangle(x+a*width, y+b*height, x+c*width, y+d*height, outline="#30c7b4", width=2, dash=(6, 4))

    def _norm(self, event):
        x, y, w, h = self.offset
        return (max(0, min(1, (event.x-x)/w)), max(0, min(1, (event.y-y)/h)))

    def _zone_start(self, event):
        if self.latest is not None:
            self.drag_start = self._norm(event)

    def _zone_end(self, event):
        if self.drag_start is None:
            return
        p = self.drag_start
        q = self._norm(event)
        self.drag_start = None
        if abs(p[0]-q[0]) > .02 and abs(p[1]-q[1]) > .02:
            self.zone = (min(p[0], q[0]), min(p[1], q[1]), max(p[0], q[0]), max(p[1], q[1]))
            self.zone_only.set(True)
            self._show_frame()
            if self.worker and self.worker.is_alive():
                self.status.set("Zone changed · restart source to apply detection filter")

    def clear_zone(self):
        self.zone = None
        self.zone_only.set(False)
        self._show_frame()

    def snapshot(self):
        if self.latest is None:
            messagebox.showinfo("Snapshot", "Open a source first.")
            return
        target = SNAPSHOTS / f"snapshot_{datetime.now():%Y%m%d_%H%M%S}.jpg"
        Image.fromarray(self.latest).save(target, quality=94)
        self.status.set(f"Saved {target.name}")

    def close(self):
        self.stop_flag.set()
        self.destroy()


if __name__ == "__main__":
    Sentinel().mainloop()
