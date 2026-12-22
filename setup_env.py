"""Creates a private Python environment and installs everything into it.
Run it through install.bat."""
import os
import re
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Kept outside OneDrive, so thousands of library files are not synced.
ENV_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "flir-stereo-capture" / "venv"
PY_TAG = f"cp{sys.version_info.major}{sys.version_info.minor}"
PLATFORM = "win_amd64"


def version_of(path):
    match = re.search(r"spinnaker_python-(\d+(?:\.\d+)*)", path.name)
    return tuple(int(n) for n in match.group(1).split(".")) if match else ()


def find_package():
    """Newest PySpin .whl or .zip for this Python, here or in Downloads."""
    found = []
    for folder in (HERE, Path.home() / "Downloads"):
        if folder.is_dir():
            found += [p for p in folder.rglob("spinnaker_python-*")
                      if p.suffix in (".whl", ".zip")
                      and PY_TAG in p.name and PLATFORM in p.name]
    return max(found, key=version_of, default=None)


def main():
    package = find_package()
    if package is None:
        print(f"PySpin was not found. Download the PySpin file for Windows 64-bit and\n"
              f"Python {sys.version_info.major}.{sys.version_info.minor} (its name contains "
              f"'{PY_TAG}' and '{PLATFORM}'), leave it in\nDownloads or put it in this "
              "folder, then run install.bat again.")
        return 1
    print(f"Using {package}")

    python = ENV_DIR / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Creating the Python environment...")
        venv.create(ENV_DIR, with_pip=True)

    with tempfile.TemporaryDirectory() as tmp:
        wheel = package
        if package.suffix == ".zip":
            with zipfile.ZipFile(package) as archive:
                names = [n for n in archive.namelist() if n.endswith(".whl")]
                if not names:
                    print("That zip contains no .whl file.")
                    return 1
                wheel = Path(archive.extract(names[0], tmp))
        pip = [str(python), "-m", "pip", "install"]
        print("Installing the libraries...")
        if subprocess.call(pip + ["numpy<2", "opencv-python<4.12", str(wheel)]):
            print("Retrying with the library versions this PySpin asks for...")
            if subprocess.call(pip + ["opencv-python", str(wheel)]):
                print("Installation failed. See the messages above.")
                return 1

    print("Checking...")
    check = ("import cv2, numpy, PySpin; s = PySpin.System.GetInstance(); "
             "c = s.GetCameras(); print('Cameras found:', c.GetSize()); "
             "c.Clear(); s.ReleaseInstance()")
    if subprocess.call([str(python), "-c", check]):
        print("\nPySpin does not load. Install the Spinnaker SDK of the SAME version as\n"
              f"{package.name}, restart the PC, and run install.bat again.")
        return 1
    print("\nAll set. Double-click run.bat to start.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
