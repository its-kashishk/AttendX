@echo off
setlocal
cd /d "%~dp0frontend"
if not exist node_modules (echo [ERROR] Run setup.bat first. & pause & exit /b 1)
echo Frontend: http://localhost:5173   (press CTRL+C in this window to stop)
call npm run dev
