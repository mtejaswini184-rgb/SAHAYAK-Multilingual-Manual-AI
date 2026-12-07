@echo off
setlocal
cd /d "%~dp0"
title SAHAYAK - First Time Setup

echo ==================================================
echo          SAHAYAK - FIRST TIME SETUP
echo ==================================================
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python Launcher was not found.
  echo Install Python 3.11 x64 and select "Add Python to PATH".
  echo https://www.python.org/downloads/windows/
  goto :fail
)

py -3.11 --version >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python 3.11 was not found.
  echo Install Python 3.11 and run this file again.
  goto :fail
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/5] Creating Python virtual environment...
  py -3.11 -m venv .venv
  if errorlevel 1 goto :fail
) else (
  echo [1/5] Existing Python environment found.
)

call ".venv\Scripts\activate.bat"
echo.
echo [2/5] Installing Python dependencies...
python -m pip install --upgrade pip
if errorlevel 1 goto :fail
python -m pip install -r backend\requirements.txt
if errorlevel 1 goto :fail

echo.
echo [3/5] Creating SQL Server database and demo account...
python setup_database.py
if errorlevel 1 goto :fail

echo.
echo [4/5] Checking Ollama and the language model...
where ollama >nul 2>nul
if errorlevel 1 (
  echo WARNING: Ollama is not installed or not in PATH.
  echo Install Ollama from https://ollama.com/download/windows
  echo Then run PULL_MODEL.bat after installation.
) else (
  curl -fsS http://127.0.0.1:11434/api/tags >nul 2>nul
  if errorlevel 1 (
    echo Starting Ollama service...
    start "Ollama" /min cmd /c "ollama serve"
    timeout /t 8 /nobreak >nul
  )
  ollama list | findstr /I /C:"llama3.2:1b" >nul 2>nul
  if errorlevel 1 (
    echo Downloading llama3.2:1b. This may take several minutes...
    ollama pull llama3.2:1b
    if errorlevel 1 echo WARNING: Model download failed. Run PULL_MODEL.bat later.
  ) else (
    echo llama3.2:1b is already installed.
  )
)

echo.
echo [5/5] Checking optional OCR support...
where tesseract >nul 2>nul
if errorlevel 1 (
  echo Tesseract was not found. Normal text PDFs, DOC, DOCX and TXT still work.
  echo Scanned/image-only PDFs need Tesseract OCR.
  echo Install: https://github.com/UB-Mannheim/tesseract/wiki
) else (
  echo Tesseract OCR is available.
)

echo.
echo ==================================================
echo              SETUP COMPLETED
echo ==================================================
echo.
echo Demo login: admin@sahayak.com
echo Password : Admin@123
echo.
echo Next: double-click RUN_SAHAYAK.bat
echo.
pause
exit /b 0

:fail
echo.
echo SETUP FAILED. Read the error above, fix it, then rerun this file.
echo.
pause
exit /b 1
