@echo off
title Pizza Tools Requirements Installer
cd /d "%~dp0"

echo Installing Python requirements...
echo.
python -m pip install -r requirements.txt
if errorlevel 1 goto requirements_failed

echo.
echo Installing Playwright Chromium...
python -m playwright install chromium
if errorlevel 1 goto browser_failed

echo.
echo ==========================================
echo Installation successful!
echo ==========================================
goto finish

:requirements_failed
echo.
echo Python requirements installation failed.
echo Check that Python and pip are installed and available in PATH.
goto finish

:browser_failed
echo.
echo Playwright Chromium installation failed.
echo Check your internet connection and run this installer again.

:finish
echo.
pause
