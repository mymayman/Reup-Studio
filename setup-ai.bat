@echo off
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Run start.bat first, then close Reup Studio.
  pause
  exit /b 1
)
"%PY%" -m pip install -r requirements-ai.txt || goto fail
"%PY%" setup_models.py || goto fail
where ollama >nul 2>&1 || goto missing
ollama pull qwen2.5:1.5b || goto fail
echo AI ready. Run start.bat.
pause
exit /b 0
:missing
echo Install Ollama from https://ollama.com/download/windows then run ollama pull qwen2.5:1.5b
pause
exit /b 1
:fail
echo Setup incomplete. Check the error above.
pause
exit /b 1
