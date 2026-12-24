@echo off
title WTI desk
pushd "%~dp0"
set "PY=python"
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
"%PY%" --version >nul 2>&1
if errorlevel 1 (
  echo Python was not found. Install Anaconda or Python from python.org, then run this again.
  pause
  exit /b 1
)
"%PY%" -c "import streamlit, yfinance, requests, pandas; assert tuple(map(int, streamlit.__version__.split('.')[:2])) >= (1, 50)" >nul 2>&1
if errorlevel 1 (
  echo First run: installing what the app needs. This takes a few minutes...
  "%PY%" -m pip install --user -r requirements.txt
  if errorlevel 1 (
    echo The install failed. Copy the message above and send it to Claude.
    pause
    exit /b 1
  )
)
echo Opening the app in your browser. Keep this window open while you use it.
"%PY%" -m streamlit run app.py --browser.gatherUsageStats false --server.showEmailPrompt false --server.address localhost
pause
