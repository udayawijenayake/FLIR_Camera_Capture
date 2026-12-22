# FLIR stereo capture

Shows both cameras live and saves a matching left/right pair when you press SPACE.

## Setup (once)

1. Install the Spinnaker SDK (full version) and check in SpinView that both cameras appear.
2. Download PySpin of the **same version** for Windows 64-bit, Python 3.12 (`cp312`).
   Leave it in Downloads or put it in this folder.
3. Double-click `install.bat`.

## Run

Close SpinView first (only one program can use a camera), then double-click `run.bat`.
Click the preview window so it receives the keys.

| Key | Action |
|---|---|
| SPACE | Save the pair on screen: `left/left_0001.png`, `right/right_0001.png` |
| S | Swap left and right (remembered in `cameras.json`) |
| Q / ESC | Quit |

Numbering continues from the last saved pair. Exposure, gain and pixel format are
not changed by the program; set them in SpinView. Images are saved as 8-bit.

## Synchronisation

Both cameras are software-triggered back to back; the gap between the two trigger
commands is printed with each saved pair. That suits still scenes, such as
calibration boards. For moving objects, use a hardware trigger cable between the
cameras, which needs a change to the trigger settings in `Camera.start()`.
