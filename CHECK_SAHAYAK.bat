@echo off
setlocal
cd /d "%~dp0"
title SAHAYAK - System Check
echo ==================================================
echo             SAHAYAK SYSTEM CHECK
echo ==================================================
echo.
echo [Python]
py -3.11 --version
if errorlevel 1 echo Python 3.11 launcher not found.
echo.
echo [Virtual environment]
if exist ".venv\Scripts\python.exe" (echo OK) else (echo Missing - run SETUP_SAHAYAK.bat)
echo.
echo [SQL Server ODBC drivers]
if exist ".venv\Scripts\python.exe" .venv\Scripts\python.exe -c "import pyodbc; print(pyodbc.drivers())" 2>nul
if errorlevel 1 echo pyodbc not installed yet.
echo.
echo [Ollama]
where ollama
if errorlevel 1 (echo Ollama command not found.) else (ollama list)
echo.
echo [Ollama API]
curl -s -o nul -w "HTTP status: %%{http_code}\n" http://127.0.0.1:11434/api/tags
echo.
echo [Tesseract OCR - optional]
where tesseract
if errorlevel 1 echo Not installed. Scanned PDFs will need OCR setup.
echo.
echo [Project files]
if exist ".env" (echo .env: OK) else (echo .env: missing - setup_database.py creates it)
if exist "data\manuals\DEMO_MACHINE_MANUAL.txt" (echo Demo manual: OK) else (echo Demo manual: missing)
echo.
echo [Backend syntax]
if exist ".venv\Scripts\python.exe" .venv\Scripts\python.exe -m compileall -q backend\app && echo Python syntax: OK
echo.
pause
