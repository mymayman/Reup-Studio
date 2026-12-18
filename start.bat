@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  py -3 -m venv .venv || python -m venv .venv || goto fail
)
.venv\Scripts\python.exe -c "import imageio_ffmpeg" 2>nul || .venv\Scripts\python.exe -m pip install -r requirements.txt || goto fail
.venv\Scripts\python.exe app.py && exit /b 0
:fail
echo Check Python 3, tkinter and internet for initial setup.
pause
