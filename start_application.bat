@echo off
cd /d "%~dp0"
start "Attendance Backend" cmd /k call "%~dp0start_backend.bat"
start "Attendance Frontend" cmd /k call "%~dp0start_frontend.bat"
echo Waiting for the servers to start...
timeout /t 8 /nobreak >nul
start "" http://localhost:5173
echo Opened http://localhost:5173 . To stop: press CTRL+C in both server windows, then close them.
