# Voice2Fix installation guide

Commands are PowerShell and start from the `Team_Name` folder. Use a separate terminal for each app.

## Prerequisites
Python 3.11+, Node.js 20+, and Flutter 3.22+ (mobile app only). See [Requirements.txt](Requirements.txt).

## 1. Backend
```powershell
cd 01_Source_Code/Backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # only if you do not already have .env
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
API docs: http://127.0.0.1:8000/docs. Settings: [Environment_Configuration.md](Environment_Configuration.md).

## 2. Web app
```powershell
cd 01_Source_Code/Frontend/web
npm install
npm run dev
```
Open http://127.0.0.1:5173. The dev server forwards `/api` to the backend on port 8000.

## 3. Mobile app
```powershell
cd 01_Source_Code/Frontend/mobile
flutter pub get
flutter run
```
A physical phone needs the computer's network address, not `127.0.0.1`.

## Tests
```powershell
# Backend (from 01_Source_Code/Backend)
$env:PYTHONPATH = "."; .venv\Scripts\python.exe -m pytest tests -q
# Web (from 01_Source_Code/Frontend/web)
npm test
npm run build
# Mobile (from 01_Source_Code/Frontend/mobile)
flutter analyze
flutter test
```

## Docker (backend)
Build from the repository root, the folder that contains `Team_Name`:
```powershell
docker build -f Team_Name/01_Source_Code/Backend/Dockerfile -t voice2fix-backend .
```

## Hosting
If a hosting service builds from a folder of this repository, set its root directory to the new path:
web `Team_Name/01_Source_Code/Frontend/web`, backend Dockerfile `Team_Name/01_Source_Code/Backend/Dockerfile` with the repository root as build context.
