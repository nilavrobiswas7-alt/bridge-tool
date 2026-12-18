@echo off
title Bridge design tool
cd /d "%~dp0"
echo Installing requirements (first run takes a few minutes)...
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Installation failed. Take a screenshot of this window and send it to Claude.
  pause
  exit /b 1
)
echo.
echo Starting the design app. It will open in your browser.
echo Close this window to stop the app.
py -m streamlit run app.py
pause
