@echo off
setlocal
cd /d "%~dp0"
title SAHAYAK - Running

if not exist ".venv\Scripts\python.exe" (
  echo SAHAYAK is not set up yet. Run SETUP_SAHAYAK.bat first.
  pause
  exit /b 1
)

call ".venv\Scripts\activate.bat"

where ollama >nul 2>nul
if errorlevel 1 (
  echo WARNING: Ollama is not installed. AI answers and translation will be unavailable.
) else (
  curl -fsS http://127.0.0.1:11434/api/tags >nul 2>nul
  if errorlevel 1 (
    echo Starting Ollama...
    start "Ollama" /min cmd /c "ollama serve"
    timeout /t 8 /nobreak >nul
  )
  ollama list | findstr /I /C:"llama3.2:1b" >nul 2>nul
  if errorlevel 1 echo WARNING: llama3.2:1b is missing. Run PULL_MODEL.bat in another window.
)

echo.
echo Starting SAHAYAK at http://127.0.0.1:8000/login.html
echo Keep this window open while using SAHAYAK.
echo Press CTRL+C here to stop the server.
echo.
start "SAHAYAK Browser" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8000/login.html"
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
pause
