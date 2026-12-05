@echo off
title ParakhMaan - Strict Demo Launcher (Production Frontend)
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

echo [1/6] Stopping any stale listeners on ports 8000 and 3000...
powershell -NoProfile -Command "foreach ($port in 8000,3000) { Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue } }"

echo [2/6] Preparing strict environment and demo user accounts...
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

echo [3/6] Preparing production Next.js frontend build (.next)...
cd /d "%~dp0frontend"
if not exist "node_modules\" (
    echo [INFO] Installing frontend npm dependencies...
    if exist "package-lock.json" (
        call npm ci
    ) else (
        call npm install
    )
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Failed to install frontend dependencies!
        pause
        exit /b 1
    )
)

powershell -NoProfile -Command "$buildId = '.next\BUILD_ID'; $apiFile = '.next\.demo_api_url'; $need = $false; if (-not (Test-Path $buildId)) { $need = $true } elseif (-not (Test-Path $apiFile) -or ((Get-Content $apiFile -Raw).Trim() -ne $env:NEXT_PUBLIC_API_URL)) { $need = $true } else { $bt = (Get-Item $buildId).LastWriteTimeUtc; $newest = Get-ChildItem -Path 'src','package.json','package-lock.json','tsconfig.json','next.config.*' -Recurse -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1; if ($newest -and $newest.LastWriteTimeUtc -gt $bt) { $need = $true } }; if ($need) { exit 10 } else { exit 0 }"
if %ERRORLEVEL% equ 10 (
    echo [INFO] Building production Next.js bundle...
    call npm run build
    if %ERRORLEVEL% neq 0 (
        echo [ERROR] Frontend production build failed!
        pause
        exit /b 1
    )
    powershell -NoProfile -Command "Set-Content -Path '.next\.demo_api_url' -Value $env:NEXT_PUBLIC_API_URL -NoNewline"
) else (
    echo [INFO] Existing production .next build is up to date.
)

echo [4/6] Starting FastAPI Backend (port 8000, 1 worker, strict auth + startup warm-up)...
start "ParakhMaan - Strict Demo Backend" cmd /k "cd /d "%~dp0backend" && set PYTHONPATH=%~dp0backend && set REQUIRE_AUTH=true && set DEMO_MODE=false && set ENABLE_OCR_SIDECAR=false && set DEFECT_DETECTOR_BACKEND=hybrid && set LLM_ENABLED=false && set PUBLIC_BASE_URL=http://localhost:3000 && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1"

echo [5/6] Starting Production Next.js Frontend (npm start, port 3000)...
start "ParakhMaan - Strict Demo Frontend" cmd /k "cd /d "%~dp0frontend" && set NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1 && npm start -- --port 3000"

echo [6/6] Waiting for backend warm-up and pre-warming all frontend page routes...
powershell -NoProfile -Command "$deadline = (Get-Date).AddSeconds(90); $bOk=$false; $fOk=$false; while ((Get-Date) -lt $deadline) { if (-not $bOk) { try { $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/health' -TimeoutSec 3; if ($h.status -eq 'healthy' -and $h.warmed_up) { $bOk=$true; Write-Host ('[READY] Backend healthy & warmed up in ' + $h.warmup.warmup_ms + ' ms (OCR=' + $h.warmup.ocr_engine + ')') } } catch {} }; if (-not $fOk) { try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:3000/login' -UseBasicParsing -TimeoutSec 3; if ($r.StatusCode -eq 200) { $fOk=$true; Write-Host '[READY] Production frontend HTTP 200 on /login' } } catch {} }; if ($bOk -and $fOk) { break }; Start-Sleep -Seconds 1 }; if (-not ($bOk -and $fOk)) { Write-Error 'Timed out waiting for ParakhMaan demo services'; exit 1 }; $detailId = '1'; try { $tok = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/v1/auth/login' -ContentType 'application/x-www-form-urlencoded' -Body 'username=inspector@gov.in&password=demo' -TimeoutSec 5; $list = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/v1/inspections?limit=1' -Headers @{Authorization=('Bearer ' + $tok.access_token)} -TimeoutSec 5; if ($list -and $list.Count -gt 0 -and $list[0].id) { $detailId = $list[0].id } } catch {}; foreach ($route in @('/login', '/inspections', '/inspections/new', ('/inspections/' + $detailId), '/verify', '/dashboard')) { try { $wr = Invoke-WebRequest -Uri ('http://127.0.0.1:3000' + $route) -UseBasicParsing -TimeoutSec 10; Write-Host ('[WARM] GET ' + $route + ' -> HTTP ' + $wr.StatusCode) } catch { Write-Warning ('[WARM] Failed route ' + $route + ': ' + $_.Exception.Message) } }"
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Services failed readiness check!
    pause
    exit /b 1
)

echo.
echo ===============================================================================
echo   ParakhMaan Strict Demo Ready! (Production Next.js + Warmed Routes)
echo   URL:         http://localhost:3000/login
echo   Inspector:   inspector@gov.in / demo
echo   Viewer (RO): viewer@gov.in / demo
echo ===============================================================================
start http://localhost:3000/login
