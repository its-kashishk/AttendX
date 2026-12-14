@echo off
setlocal
cd /d "%~dp0backend"
if not exist venv\Scripts\activate.bat (echo [ERROR] Run setup.bat first. & pause & exit /b 1)
call venv\Scripts\activate.bat
python -m app.cli backup
echo Backups are stored in backend\backups\  (keep copies somewhere safe; they contain biometric templates).
pause
