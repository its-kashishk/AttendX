# Windows Setup Guide

> **Verification status:** the `.bat` scripts were written for Windows and their commands were exercised on Linux (same Python CLI, same server). They have **not yet been run on a Windows machine**. Please report any problem with the exact message shown.
## 1. Requirements

| Tool | Version | Check (PowerShell) |
|---|---|---|
| Python | 3.10, 3.11 or 3.12 (tick "Add python.exe to PATH" when installing) | `python --version` |
| Node.js | 18 or newer (LTS) | `node --version` |
| Browser | Chrome or Edge | — |

Internet is needed only for steps that download packages (setup and model verification). Normal use is fully offline once installed.

## 2. First-time setup

Double-click **`setup.bat`** in the project folder. It is safe to run again; it never deletes data.

What it does:
1. Creates `backend\venv` and installs `backend\requirements.txt` *(internet)*.
2. Runs `python -m app.cli init-env` — creates `backend\.env` with a new random `SECRET_KEY`. An existing `.env` is never overwritten.
3. Downloads the genuine YuNet + SFace models and verifies their SHA-256 checksums *(internet; re-verify any time with `download_models.bat`)*.
4. Runs `python -m app.cli migrate` — creates the database, or upgrades an existing one after writing a backup to `backend\backups\`.
5. Runs `python -m app.cli check`.
6. Installs frontend packages with `npm ci` *(internet)*.

If model download fails, setup still finishes but face enrollment/recognition stay disabled until the files are present and verified. Manual attendance keeps working.

Then create the first administrator (PowerShell):
```powershell
cd backend
.\venv\Scripts\Activate.ps1
python -m app.cli create-admin
```
If PowerShell refuses to run `Activate.ps1`, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or use `cmd` and `venv\Scripts\activate.bat`.

Optional fictitious demo data (only into an empty database): `python ..\scripts\seed_demo.py --confirm`.

## 3. Starting

| Script | Starts |
|---|---|
| `start_application.bat` | both servers in two windows and opens http://localhost:5173 |
| `start_backend.bat` | backend only — http://127.0.0.1:8000 (API docs at `/docs`) |
| `start_frontend.bat` | frontend only — http://localhost:5173 |

`start_backend.bat` applies pending schema upgrades (with an automatic backup) and runs the configuration check before starting. It never reseeds or resets data. Both servers listen on this computer only (127.0.0.1), not on the network.

Webcam access works because the app is opened at `http://localhost`, which browsers treat as a secure origin. Allow the camera when the browser asks.

## 4. Stopping

Click each server window and press **Ctrl + C** (answer `Y` if asked), then close the window. Closing the window directly also stops the server.

## 5. Backups

Double-click **`backup_database.bat`**. Copies go to `backend\backups\`. Backups contain face templates (biometric data): store them securely. Restore steps: see DATABASE_MIGRATION_GUIDE.md.

## 6. Troubleshooting

| Message | Fix |
|---|---|
| `SECRET_KEY is missing or uses a publicly known default` | Run `python -m app.cli init-env` inside `backend` (with the venv active). |
| `Database schema is '...', expected '0003_unknown_faces'` | Stop the backend and run `python -m app.cli migrate`. |
| `No active administrator` | `python -m app.cli create-admin`. |
| `... still uses the publicly known demo password` | An account created by the old seed script still has its published password. Change it in Settings, or deactivate it in Administration. |
| Port 8000 or 5173 in use | Close the other program or the old server window. |
| Camera: "permission was denied" | Click the camera icon in the address bar → Allow, then retry. |
| Camera: "in use by another application" | Close Zoom/Teams/Camera app. |
| "Face recognition model not installed" banner | Both model files are missing or failed checksum verification. Run `download_models.bat`; manual attendance works meanwhile. |
