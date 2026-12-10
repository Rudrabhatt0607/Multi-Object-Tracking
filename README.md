# Multi Object Tracking (Sentinel Lite)

Local desktop object detection for a low-end Windows PC. Uses a pretrained YOLO26 nano model with 80 COCO object categories. No training dataset is needed for inference; the pretrained weights are downloaded by `install.ps1` into `models/`.

The **Everyday** preset detects phone, watch, bottle, bag and laptop. Phone maps to COCO `cell phone`; bag expands to `backpack`, `handbag`, and `suitcase`. Watch uses an additional YOLO-World model with a `wristwatch` prompt, since watches are not one of COCO's 80 classes. Watch detection is experimental and substantially slower on a CPU. Leave `watch` out of the class filter for the fastest workflow. Both pretrained models download during setup; no dataset training is required.

## Group Members

- Rudra Bhatt

## Technologies Used

- **Language & Runtime:** Python 3.10–3.13 (Python 3.12 recommended)
- **Object Detection Models:** Ultralytics (`YOLO` with `yolo26n.pt` and `YOLOWorld` with `yolov8s-worldv2.pt`)
- **Deep Learning:** PyTorch & Torchvision
- **Computer Vision & Image Processing:** OpenCV (`cv2`), Pillow (`PIL`)
- **Desktop GUI:** Tkinter (`tkinter` / `ttk`)
- **Setup & Automation:** PowerShell (`install.ps1`), Windows Batch (`launch.bat`)

## Steps to Run the Project

1. **Install Python 3.10–3.13** (Python 3.12 recommended, with `venv` support).
2. **Clone or download the repository:**
   ```powershell
   git clone https://github.com/Rudrabhatt0607/Multi-Object-Tracking.git
   cd Multi-Object-Tracking
   ```
3. **Run the setup script** (creates `.venv`, installs dependencies from `requirements.txt`, and downloads pretrained models into `models/`):
   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\install.ps1
   ```
4. **Launch the application** by double-clicking `launch.bat` or running:
   ```powershell
   .\launch.bat
   ```
5. *(Optional)* **Run unit tests:**
   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -p "test_*.py"
   ```

## Usage Notes

Choose **Scan cameras** to discover built-in and USB cameras, then choose an index and **Open camera**. **Upload media** handles local images and video. For an IP camera, select **RTSP / IP video stream** for an RTSP URL or HTTP MJPEG/video URL, or **HTTP JPEG snapshots** for a URL that returns a fresh JPEG frame on every request. Enter the full camera URL, including its credentials if required, and click **Connect IP camera**. Credentials and query parameters are hidden from the UI status and event log. Network streams retry after interrupted reads; files stop at their end.

Drag on the preview to set a zone and restart the source to apply it. Change object classes using exact COCO labels (for example `person, car, dog`); leave blank to detect all classes. Restart the source after changing filters or performance options. Snapshots, recordings, and a throttled event CSV are stored in `outputs/`. The UI can switch sources while running; it waits for the prior capture to release. Some camera drivers may take several seconds to close after a network timeout.

For slow CPUs select input size **256**, process every **3–5** frames, and enable motion gating. Input size **416** or **640** can improve small-object detection at a performance cost. The model is general-purpose; detection scores are estimates, and missed or false detections are possible. Keep a person in the loop for any safety-critical use.

This project works locally and does not upload camera footage. Use cameras you are authorized to access. Ultralytics model and package licensing applies; review it before commercial redistribution.

## Troubleshooting

- If a local camera is missing, allow desktop camera access in Windows Settings, close other camera apps, and scan again. Camera indexes may change after reconnection.
- For an IP camera, confirm the URL in its own viewer. An IP camera's web dashboard URL is usually different from its RTSP or MJPEG stream URL. Both devices must be on reachable networks.
- Run `install.ps1` on a machine with internet access. It downloads Python packages and the pretrained model. The project zip does not contain those large binaries.
- If the app says a class is unknown, enter the exact COCO category label or leave the filter empty.
