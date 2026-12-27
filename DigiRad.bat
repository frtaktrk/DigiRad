@echo off
chcp 65001 >nul
title DigiRad
cd /d "%~dp0"
where uv >nul 2>nul
if %errorlevel%==0 (
  uv run python -m digirad %*
) else if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -m digirad %*
) else (
  echo Python ortami bulunamadi. README.md dosyasindaki kurulum adimlarini izle.
)
if errorlevel 1 pause
