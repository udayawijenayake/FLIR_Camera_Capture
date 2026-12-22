@echo off
cd /d "%~dp0"
set "PYEXE=%LOCALAPPDATA%\flir-stereo-capture\venv\Scripts\python.exe"
if not exist "%PYEXE%" (
  echo Please run install.bat first.
  pause
  exit /b 1
)
"%PYEXE%" stereo_capture.py
pause
