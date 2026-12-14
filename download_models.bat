@echo off
setlocal
cd /d "%~dp0"
echo ==== Download / verify face models ====

set "PY=python"
if exist "backend\venv\Scripts\python.exe" set "PY=backend\venv\Scripts\python.exe"
if exist "venv\Scripts\python.exe" set "PY=venv\Scripts\python.exe"

"%PY%" scripts\download_models.py
if errorlevel 1 (
  echo.
  echo [ERROR] Model setup failed. Face recognition will stay disabled until both
  echo         YuNet and SFace files are present and verified.
) else (
  echo.
  echo [OK] Genuine face models are ready.
)
pause
