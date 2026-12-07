@echo off
setlocal
for /f "tokens=5" %%P in ('netstat -ano ^| findstr /R /C:":8000 .*LISTENING"') do (
  echo Stopping SAHAYAK server process %%P...
  taskkill /PID %%P /F >nul 2>nul
)
echo SAHAYAK server stopped if it was running.
echo Ollama is left running because other applications may use it.
pause
