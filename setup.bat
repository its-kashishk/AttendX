@echo off
setlocal
REM One-time setup (safe to run again). Requires internet for dependency downloads.
cd /d "%~dp0"
echo ==== Face Recognition Attendance - setup ====

where python >nul 2>&1 || (echo [ERROR] Python 3.10-3.12 not found on PATH. Install from https://www.python.org/ & pause & exit /b 1)
where node >nul 2>&1 || (echo [ERROR] Node.js 18+ not found on PATH. Install from https://nodejs.org/ & pause & exit /b 1)
python --version
node --version

cd backend
if not exist venv (
  echo [1/7] Creating Python virtual environment...
  python -m venv venv || (echo [ERROR] Could not create venv & pause & exit /b 1)
) else (
  echo [1/7] Python virtual environment already exists.
)
call venv\Scripts\activate.bat
echo [2/7] Installing backend packages (internet required)...
python -m pip install --upgrade pip >nul
pip install -r requirements.txt || (echo [ERROR] pip install failed & pause & exit /b 1)

echo [3/7] Creating backend\.env with a new random secret (kept if it already exists)...
python -m app.cli init-env || (pause & exit /b 1)

echo [4/7] Downloading / verifying the genuine YuNet + SFace models...
python ..\scripts\download_models.py
if errorlevel 1 (
  echo [WARN] Models are missing or failed verification. The app will still start, but
  echo        face enrollment/recognition stay disabled until this step succeeds.
)

echo [5/7] Creating / upgrading the database (an automatic backup is made before any upgrade)...
python -m app.cli migrate || (echo [ERROR] Migration failed - your data was restored from the backup. & pause & exit /b 1)

echo [6/7] Checking configuration...
python -m app.cli check
call deactivate
cd ..

echo [7/7] Installing frontend packages (internet required)...
cd frontend
call npm ci || call npm install || (echo [ERROR] npm install failed & pause & exit /b 1)
cd ..

echo.
echo Setup finished.
echo If the check above says "No active administrator", create one now:
echo     cd backend ^&^& venv\Scripts\activate ^&^& python -m app.cli create-admin
echo Then start the app with start_application.bat
pause
