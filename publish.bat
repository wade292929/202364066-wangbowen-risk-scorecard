@echo off
chcp 65001 >nul
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found in PATH. Install Python 3 and retry.
  pause
  exit /b 1
)
python publish_to_github.py %*
echo.
echo ---- Done. Copy the links shown above into the submission form. ----
pause
