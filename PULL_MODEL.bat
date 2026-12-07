@echo off
setlocal
cd /d "%~dp0"
title SAHAYAK - Download AI Model
where ollama >nul 2>nul
if errorlevel 1 (
  echo Ollama is not installed. Install it from https://ollama.com/download/windows
  pause
  exit /b 1
)
curl -fsS http://127.0.0.1:11434/api/tags >nul 2>nul
if errorlevel 1 (
  echo Starting Ollama service...
  start "Ollama" /min cmd /c "ollama serve"
  timeout /t 8 /nobreak >nul
)
echo Downloading llama3.2:1b. Keep this window open until it finishes.
ollama pull llama3.2:1b
if errorlevel 1 (
  echo Model download failed. Check internet access and try again.
  pause
  exit /b 1
)
echo Model is ready.
pause
