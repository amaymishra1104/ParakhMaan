# ParakhMaan - AI Legal Metrology & Industrial Inspection Platform
Write-Host "===============================================================================" -ForegroundColor Cyan
Write-Host "     DEPARTMENT OF CONSUMER AFFAIRS - LEGAL METROLOGY DIVISION (GOI)" -ForegroundColor White
Write-Host "     ParakhMaan: AI Legal Metrology & Industrial Compliance Platform (SIH26034)" -ForegroundColor White
Write-Host "===============================================================================" -ForegroundColor Cyan

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path

# 1. Environment & Dependency Check
Write-Host "`n[1/4] Checking Python environment and dependencies..." -ForegroundColor Yellow
$backendDir = Join-Path $scriptDir "backend"
$frontendDir = Join-Path $scriptDir "frontend"

$env:PYTHONPATH = $backendDir
$env:ENABLE_OCR_SIDECAR = "false"
$env:DEFECT_DETECTOR_BACKEND = "hybrid"
$env:LLM_ENABLED = "false"

try {
    python -c "import fastapi, rapidocr_onnxruntime, openpyxl, docx" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Installing missing backend dependencies..." -ForegroundColor Cyan
        pip install -r (Join-Path $backendDir "requirements.txt")
    }
} catch {
    Write-Host "[WARNING] Could not verify python modules automatically." -ForegroundColor DarkYellow
}

# 2. Check Frontend node_modules
Write-Host "[2/4] Checking Frontend dependencies..." -ForegroundColor Yellow
if (-not (Test-Path (Join-Path $frontendDir "node_modules"))) {
    Write-Host "Installing npm dependencies in frontend..." -ForegroundColor Cyan
    Push-Location $frontendDir
    npm install
    Pop-Location
}

# 3. Start Backend
Write-Host "[3/4] Starting FastAPI Backend on http://localhost:8000 (CPU-optimized 1 worker)..." -ForegroundColor Green
$backendProc = Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:PYTHONPATH='$backendDir'; `$env:ENABLE_OCR_SIDECAR='false'; cd '$backendDir'; python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1" -PassThru

# 4. Start Frontend
Write-Host "[4/4] Starting Next.js Frontend on http://localhost:3000..." -ForegroundColor Green
$frontendProc = Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$frontendDir'; npm run dev" -PassThru

Write-Host "`nOpening browser in 4 seconds..." -ForegroundColor Yellow
Start-Sleep -Seconds 4
Start-Process "http://localhost:3000"

Write-Host "`nParakhMaan Platform is active!" -ForegroundColor Green
Write-Host "Frontend UI:        http://localhost:3000" -ForegroundColor White
Write-Host "Defect Inspection:  http://localhost:3000/defects" -ForegroundColor White
Write-Host "Backend API Docs:   http://localhost:8000/docs" -ForegroundColor Gray
