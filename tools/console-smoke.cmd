@echo off
title Pares smoke
set "PARES_EXE=%~dp0..\smoke\app\pares.exe"
if not exist "%PARES_EXE%" (
  echo Smoke check failed: pares.exe is missing at %PARES_EXE%
  pause
  exit /b 2
)
pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0console-smoke.ps1" -Exe "%PARES_EXE%"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" (
  echo.
  echo Pares smoke failed with exit %RC%.
  echo Press any key to close this window.
  pause >nul
  exit /b %RC%
)
echo.
echo Press any key to close this window.
pause >nul
