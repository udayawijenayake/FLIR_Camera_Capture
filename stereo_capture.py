"""
Stereo image capture from two FLIR (Teledyne) machine vision cameras.

    SPACE     save the current pair to left/ and right/
    S         swap the left and right cameras (remembered for next time)
    Q or ESC  quit

Requires the Spinnaker SDK, its matching PySpin wheel, and:
    pip install "numpy<2" "opencv-python<4.12"
"""

import json
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np

try:
    import PySpin
except ImportError as exc:
    sys.exit(f"Could not load PySpin ({exc}).\n"
             "Install the Spinnaker SDK and the matching PySpin wheel. See README.md.")

# ---------------------------------------------------------------- settings
BASE_DIR = Path(__file__).resolve().parent
LEFT_DIR = BASE_DIR / "left"
RIGHT_DIR = BASE_DIR / "right"
CONFIG_FILE = BASE_DIR / "cameras.json"   # which serial number is left / right
IMAGE_EXT = ".png"                        # lossless; ".bmp" or ".tiff" also work
PREVIEW_WIDTH = 720                       # width of each preview in pixels
TIMEOUT_MS = 3000                         # must be longer than the exposure time
WINDOW = "Stereo capture - SPACE: save | S: swap | Q: quit"


# ------------------------------------------------------------------ camera
class Camera:
    """One camera, set up so that it takes a picture only when triggered."""

    def __init__(self, cam):
        self.cam = cam
        self.serial = cam.TLDevice.DeviceSerialNumber.GetValue()
        self.model = cam.TLDevice.DeviceModelName.GetValue()
        self.processor = None
        if hasattr(PySpin, "ImageProcessor"):          # Spinnaker 3 and later
            self.processor = PySpin.ImageProcessor()
            self.processor.SetColorProcessing(
                PySpin.SPINNAKER_COLOR_PROCESSING_ALGORITHM_HQ_LINEAR)

    def start(self):
        cam = self.cam
        cam.Init()
        cam.AcquisitionMode.SetValue(PySpin.AcquisitionMode_Continuous)
        cam.TriggerMode.SetValue(PySpin.TriggerMode_Off)   # must be off to edit
        cam.TriggerSelector.SetValue(PySpin.TriggerSelector_FrameStart)
        cam.TriggerSource.SetValue(PySpin.TriggerSource_Software)
        cam.TriggerMode.SetValue(PySpin.TriggerMode_On)
        cam.TLStream.StreamBufferHandlingMode.SetValue(
            PySpin.StreamBufferHandlingMode_NewestOnly)
        cam.BeginAcquisition()

    def restart(self):
        """Throw away any late frame, so left and right cannot get out of step."""
        if self.cam.IsStreaming():
            self.cam.EndAcquisition()
        self.cam.BeginAcquisition()

    def trigger(self):
        self.cam.TriggerSoftware.Execute()

    def read(self):
        """Return the triggered image as a numpy array (grey, or BGR if colour)."""
        image = self.cam.GetNextImage(TIMEOUT_MS)
        try:
            if image.IsIncomplete():
                raise RuntimeError(f"camera {self.serial}: incomplete image "
                                   "(check the cable, port and bandwidth)")
            mono = image.GetPixelFormatName().startswith("Mono")
            fmt = PySpin.PixelFormat_Mono8 if mono else PySpin.PixelFormat_BGR8
            if self.processor is not None:
                converted = self.processor.Convert(image, fmt)
            else:
                converted = image.Convert(fmt, PySpin.HQ_LINEAR)
            return converted.GetNDArray().copy()
        finally:
            image.Release()

    def stop(self):
        """Stop, and put the camera back in free-running mode for SpinView."""
        try:
            if self.cam.IsStreaming():
                self.cam.EndAcquisition()
            if self.cam.IsInitialized():
                self.cam.TriggerMode.SetValue(PySpin.TriggerMode_Off)
                self.cam.DeInit()
        except PySpin.SpinnakerException as exc:
            print(f"Warning while closing camera {self.serial}: {exc}")
        self.cam = None        # PySpin needs every reference gone before exit


def grab_pair(left, right):
    """Trigger both cameras back to back. Returns images and trigger gap (ms)."""
    t0 = time.perf_counter()
    left.trigger()
    right.trigger()
    gap_ms = (time.perf_counter() - t0) * 1000
    return left.read(), right.read(), gap_ms


# -------------------------------------------------------- left/right choice
def save_config(left, right):
    CONFIG_FILE.write_text(json.dumps(
        {"left_serial": left.serial, "right_serial": right.serial}, indent=2))


def assign_left_right(cameras):
    """Use the serial numbers in cameras.json; otherwise pick an order."""
    by_serial = {c.serial: c for c in cameras}
    if CONFIG_FILE.exists():
        cfg = json.loads(CONFIG_FILE.read_text())
        wanted = str(cfg["left_serial"]), str(cfg["right_serial"])
        if wanted[0] != wanted[1] and all(s in by_serial for s in wanted):
            return by_serial[wanted[0]], by_serial[wanted[1]]
        raise RuntimeError(
            f"{CONFIG_FILE.name} asks for cameras {wanted}, but the connected ones "
            f"are {sorted(by_serial)}. Connect those cameras, or delete the file.")
    if len(cameras) != 2:
        raise RuntimeError(f"Exactly 2 cameras are needed, but {len(cameras)} found: "
                           f"{sorted(by_serial)}")
    left, right = (by_serial[s] for s in sorted(by_serial))
    save_config(left, right)
    print("First run: left/right was picked by serial number. "
          "Cover one lens to check, and press S if they are swapped.")
    return left, right


# ------------------------------------------------------------------ saving
def next_index():
    """Continue numbering after the highest number already in either folder."""
    numbers = [0]
    for folder in (LEFT_DIR, RIGHT_DIR):
        for path in folder.iterdir():
            match = re.fullmatch(r"(?:left|right)_(\d+)", path.stem)
            if match:
                numbers.append(int(match.group(1)))
    return max(numbers) + 1


def save_pair(left_img, right_img, index):
    """Save both images, or neither."""
    files = [(LEFT_DIR / f"left_{index:04d}{IMAGE_EXT}", left_img),
             (RIGHT_DIR / f"right_{index:04d}{IMAGE_EXT}", right_img)]
    try:
        for path, img in files:
            ok, data = cv2.imencode(IMAGE_EXT, img)
            if not ok:
                raise OSError(f"could not encode {path.name}")
            path.write_bytes(data.tobytes())
    except OSError:
        for path, _ in files:
            path.unlink(missing_ok=True)
        raise


# ----------------------------------------------------------------- preview
def preview_panel(img, label):
    height = round(img.shape[0] * PREVIEW_WIDTH / img.shape[1])
    img = cv2.resize(img, (PREVIEW_WIDTH, height), interpolation=cv2.INTER_AREA)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    cv2.putText(img, label, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 4)
    cv2.putText(img, label, (12, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
    return img


def make_preview(left_img, right_img, left, right, saved):
    a = preview_panel(left_img, f"LEFT {left.serial}   saved: {saved}")
    b = preview_panel(right_img, f"RIGHT {right.serial}")
    height = max(a.shape[0], b.shape[0])
    a, b = (cv2.copyMakeBorder(p, 0, height - p.shape[0], 0, 0,
                               cv2.BORDER_CONSTANT) for p in (a, b))
    return np.hstack([a, b])


# -------------------------------------------------------------------- main
def capture_loop(left, right):
    index, saved, failures = next_index(), 0, 0
    cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)

    while True:
        try:
            left_img, right_img, gap_ms = grab_pair(left, right)
            failures = 0
        except (PySpin.SpinnakerException, RuntimeError) as exc:
            failures += 1
            print(f"Pair skipped: {exc}")
            if failures >= 5:
                raise RuntimeError("5 failed pairs in a row, stopping.") from exc
            left.restart()
            right.restart()
            continue

        cv2.imshow(WINDOW, make_preview(left_img, right_img, left, right, saved))
        key = cv2.waitKey(30) & 0xFF

        if key == ord(" "):                 # saves exactly the pair on screen
            save_pair(left_img, right_img, index)
            print(f"Saved pair {index:04d}  (triggers {gap_ms:.2f} ms apart)")
            index += 1
            saved += 1
        elif key in (ord("s"), ord("S")):
            left, right = right, left
            save_config(left, right)
            print(f"Swapped: left = {left.serial}, right = {right.serial}. "
                  "Pairs already saved are not changed.")
        elif key in (ord("q"), ord("Q"), 27):
            break
        elif cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
            break                           # window closed with the X button
    print(f"Done. {saved} pair(s) saved in {BASE_DIR}")


def main():
    LEFT_DIR.mkdir(exist_ok=True)
    RIGHT_DIR.mkdir(exist_ok=True)

    system = PySpin.System.GetInstance()
    cam_list = system.GetCameras()
    cameras = []
    left = right = None
    status = 0
    try:
        for i in range(cam_list.GetSize()):
            cameras.append(Camera(cam_list.GetByIndex(i)))
        left, right = assign_left_right(cameras)
        for name, camera in (("Left ", left), ("Right", right)):
            print(f"{name}: {camera.model}  serial {camera.serial}")
            camera.start()
        capture_loop(left, right)
    except KeyboardInterrupt:
        pass
    except (PySpin.SpinnakerException, RuntimeError, OSError,
            KeyError, ValueError) as exc:
        print(f"ERROR: {exc}")
        status = 1
    finally:
        cv2.destroyAllWindows()
        for camera in cameras:
            camera.stop()
        cam_list.Clear()
        system.ReleaseInstance()
    return status


if __name__ == "__main__":
    sys.exit(main())
