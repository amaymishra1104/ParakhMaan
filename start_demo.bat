@echo off
title ParakhMaan - Strict Demo Launcher
color 0B

echo ===============================================================================
echo   ParakhMaan Strict Demo Launcher (REQUIRE_AUTH=true, DEMO_MODE=false)
echo ===============================================================================
echo.

cd /d "%~dp0"

python --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Python is not installed or not in PATH!
    pause
    exit /b 1
)

node --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Node.js is not installed or not in PATH!
    pause
    exit /b 1
)

echo [1/5] Stopping any stale listeners on ports 8000 and 3000...
powershell -NoProfile -Command "foreach ($port in 8000,3000) { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }"

echo [2/5] Preparing strict environment and demo user accounts...
cd /d "%~dp0backend"
set PYTHONPATH=%~dp0backend
set REQUIRE_AUTH=true
set DEMO_MODE=false
set ENABLE_OCR_SIDECAR=false
set DEFECT_DETECTOR_BACKEND=hybrid
set LLM_ENABLED=false
set PUBLIC_BASE_URL=http://localhost:3000
set NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1

python -c "import pathlib, secrets, re; p = pathlib.Path('.env'); lines = p.read_text(encoding='utf-8').splitlines() if p.exists() else []; has_key = any(re.match(r'^SECRET_KEY\s*=\s*[\"\']?[A-Za-z0-9_\-]{16,}', l) for l in lines); key = secrets.token_hex(32); out = [l for l in lines if not l.startswith('SECRET_KEY=')] + [f'SECRET_KEY=\"{key}\"']; (not has_key) and (p.write_text('\n'.join(out) + '\n', encoding='utf-8') or print('[INFO] Persisted SECRET_KEY to backend\\.env'))"

python -c "import fastapi, rapidocr_onnxruntime, openpyxl, docx, bcrypt, pillow_heif, reportlab" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [INFO] Installing backend requirements...
    pip install -r requirements.txt
)

python scripts/seed_demo_users.py
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Failed to seed demo accounts!
    pause
    exit /b 1
)

cd /d "%~dp0frontend"
if not exist "node_modules\" (
    echo [INFO] Installing frontend npm dependencies...
    call npm install
)

echo [3/5] Starting FastAPI Backend (port 8000, 1 worker, strict auth + startup warm-up)...
start "ParakhMaan - Strict Demo Backend" cmd /k "cd /d "%~dp0backend" && set PYTHONPATH=%~dp0backend && set REQUIRE_AUTH=true && set DEMO_MODE=false && set ENABLE_OCR_SIDECAR=false && set DEFECT_DETECTOR_BACKEND=hybrid && set LLM_ENABLED=false && set PUBLIC_BASE_URL=http://localhost:3000 && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"

echo [4/5] Starting Next.js Frontend (port 3000)...
start "ParakhMaan - Strict Demo Frontend" cmd /k "cd /d "%~dp0frontend" && set NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 && npm run dev -- --port 3000"

echo [5/5] Waiting for backend health + OCR/SceneGate warm-up and frontend readiness...
powershell -NoProfile -Command "$deadline = (Get-Date).AddSeconds(90); $bOk=$false; $fOk=$false; while ((Get-Date) -lt $deadline) { if (-not $bOk) { try { $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 3; if ($h.status -eq 'healthy' -and $h.warmed_up) { $bOk=$true; Write-Host ('[READY] Backend healthy & warmed up in ' + $h.warmup.warmup_ms + ' ms (OCR=' + $h.warmup.ocr_engine + ')') } } catch {} }; if (-not $fOk) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:3000/login' -UseBasicParsing -TimeoutSec 3; if ($r.StatusCode -eq 200) { $fOk=$true; Write-Host '[READY] Frontend /login HTTP 200' } } catch {} }; if ($bOk -and $fOk) { break }; Start-Sleep -Seconds 1 }; if (-not ($bOk -and $fOk)) { Write-Error 'Timed out waiting for ParakhMaan demo services'; exit 1 }"
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Services failed readiness check!
    pause
    exit /b 1
)

echo.
echo ===============================================================================
echo   ParakhMaan Strict Demo Ready!
echo   URL:         http://localhost:3000/login
echo   Inspector:   inspector@gov.in / demo
echo   Viewer (RO): viewer@gov.in / demo
echo ===============================================================================
start http://localhost:3000/login
