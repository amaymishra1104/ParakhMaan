@echo off
title ParakhMaan - AI Legal Metrology & Industrial Inspection Platform
color 0B

echo ===============================================================================
echo      DEPARTMENT OF CONSUMER AFFAIRS - LEGAL METROLOGY DIVISION (GOI)
echo      ParakhMaan: AI Legal Metrology & Industrial Compliance Platform (SIH26034)
echo ===============================================================================
echo.

cd /d "%~dp0"

:: 1. Check Python
python --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python is not installed or not in PATH! Please install Python 3.10+
    pause
    exit /b 1
)

:: 2. Check Node
node --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Node.js is not installed or not in PATH! Please install Node.js 18+
    pause
    exit /b 1
)

echo [1/4] Checking Python Dependencies...
cd /d "%~dp0backend"
set PYTHONPATH=%~dp0backend
set ENABLE_OCR_SIDECAR=false
set DEFECT_DETECTOR_BACKEND=hybrid
set LLM_ENABLED=false

python -c "import pathlib, secrets, re; p = pathlib.Path('.env'); lines = p.read_text(encoding='utf-8').splitlines() if p.exists() else []; has_key = any(re.match(r'^SECRET_KEY\s*=\s*[\"\']?[A-Za-z0-9_\-]{16,}', l) for l in lines); key = secrets.token_hex(32); out = [l for l in lines if not l.startswith('SECRET_KEY=')] + [f'SECRET_KEY=\"{key}\"']; (not has_key) and (p.write_text('\n'.join(out) + '\n', encoding='utf-8') or print('[INFO] Persisted SECRET_KEY to backend\\.env'))"

python -c "import fastapi, rapidocr_onnxruntime, openpyxl, docx, bcrypt, pillow_heif, reportlab" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [INFO] Installing required backend packages...
    pip install -r requirements.txt
)

echo [2/4] Checking Frontend Dependencies...
cd /d "%~dp0frontend"
if not exist "node_modules\" (
    echo [INFO] Installing frontend npm dependencies...
    call npm install
)

echo [3/4] Starting FastAPI Backend on port 8000 (1 worker for CPU efficiency)...
start "ParakhMaan - Backend API" cmd /k "cd /d "%~dp0backend" && set PYTHONPATH=%~dp0backend && set ENABLE_OCR_SIDECAR=false && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"

echo [4/4] Starting Next.js Frontend on port 3000...
start "ParakhMaan - Frontend UI" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo ===============================================================================
echo  ParakhMaan Platform is active!
echo  Frontend UI:           http://localhost:3000
echo  Officer Login:         http://localhost:3000/login
echo  Defect Inspection:     http://localhost:3000/defects
echo  Inspection Dashboard:  http://localhost:3000/dashboard
echo  FastAPI Swagger Docs:  http://localhost:8000/docs
echo  Backend Health Check:  http://localhost:8000/api/health
echo ===============================================================================
echo.
echo Launching browser in 4 seconds...
timeout /t 4 /nobreak >nul
start http://localhost:3000
