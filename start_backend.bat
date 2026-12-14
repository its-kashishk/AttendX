@echo off
setlocal
cd /d "%~dp0backend"
if not exist venv\Scripts\activate.bat (echo [ERROR] Run setup.bat first. & pause & exit /b 1)
if not exist .env (echo [ERROR] backend\.env is missing. Run setup.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
REM Applies pending schema upgrades only (with automatic backup); never resets data.
python -m app.cli migrate || (echo [ERROR] Database upgrade failed - see message above. & pause & exit /b 1)
python -m app.cli check || (echo [ERROR] Configuration check failed - see message above. & pause & exit /b 1)
echo.
echo Backend: http://127.0.0.1:8000   (API docs: http://127.0.0.1:8000/docs)
echo Press CTRL+C in this window to stop the backend.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
