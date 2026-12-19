@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "from importlib.metadata import version; from pathlib import Path; import sys; sys.exit(any(version(name) != ver for name,ver in (s.split('==') for s in Path('requirements.txt').read_text().splitlines() if s.strip())))" 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements.txt || goto fail
)
.venv\Scripts\python.exe -c "import tkinter, imageio_ffmpeg, requests, yt_dlp, PIL.ImageTk" || goto fail
.venv\Scripts\python.exe app.py && exit /b 0
:fail
echo Kiem tra Python 3.11+, Tkinter va ket noi mang khi cai thu vien.
pause
