# Running ParakhMaan on a Normal / Low-End CPU Laptop (8 GB RAM, No GPU)

This guide documents how to run the full **ParakhMaan** platform on standard consumer hardware (Intel Core i3/i5 or AMD Ryzen 3/5 with 8 GB RAM and integrated graphics), with zero dedicated GPU required.

---

## 1. System Requirements

| Component | Minimum | Recommended |
|---|---|---|
| **CPU** | Dual-core 2.0 GHz (x86_64) | Quad-core 2.4 GHz+ |
| **RAM** | 8 GB total system RAM | 8 GB or 16 GB |
| **GPU** | None (CPU only) | None |
| **OS** | Windows 10/11, Ubuntu 20.04+, or macOS | Windows 11 / Linux |
| **Disk Space** | 2 GB free disk space | 5 GB free disk space |

---

## 2. Resource Footprint & Latency Benchmarks (Measured on Intel CPU)

| Pipeline Step | Memory Footprint | Latency on CPU | Engine |
|---|---|---|---|
| **Scene Gate Evaluation** | ~45 MB | ~25–40 ms | OpenCV YuNet ONNX + Color Filter |
| **YOLOv8n Product Detection** | ~60 MB | ~35–55 ms | ONNX Runtime CPU |
| **Live Defect Inspection Frame** | ~110 MB | ~110–180 ms (~6–9 FPS) | ONNX Runtime + OpenCV proposals |
| **PatchCore Feature Extraction** | ~135 MB | ~90–140 ms | ResNet18 Layer2+3 ONNX |
| **Handheld Label OCR (RapidOCR)**| ~120 MB | ~1.1–1.8 s (full resolution) | RapidOCR ONNX Runtime |
| **Rule Engine Compliance Check** | < 10 MB | ~5–12 ms | Pure deterministic Python |
| **Statutory Report Generation** | < 25 MB | ~60–120 ms | ReportLab / python-docx / openpyxl |

**Total Backend Idle Memory**: ~280 MB  
**Total Backend Peak Memory (during OCR / Inspection)**: ~650 MB  
**Frontend (Next.js)**: ~350 MB  
**Combined System Footprint**: **< 1.1 GB RAM** (leaving > 6.5 GB free for Windows / OS).

---

## 3. Quick Start (Windows Native)

### Option A: One-Click Startup
Double-click `START_APPLICATION.bat` or run in PowerShell:
```powershell
.\start_application.ps1
```
This automatically verifies dependencies, starts the FastAPI backend on port 8000 (1 worker), starts the Next.js frontend on port 3000, and opens your browser.

### Option B: Manual Terminal Startup
**Backend**:
```bash
cd backend
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

**Frontend**:
```bash
cd frontend
npm install
npm run dev
```

---

## 4. Running via Docker

The Docker configuration is fully optimized for CPU execution. The backend image uses `python:3.11-slim` with ONNX Runtime and system Tesseract, keeping image size **under 1.5 GB** (PyTorch is completely omitted from the runtime image).

### Start without GPU:
```bash
docker compose up -d
```
- Frontend UI: `http://localhost:3000`
- Backend API & Swagger: `http://localhost:8080/docs`
- Healthcheck: `http://localhost:8080/api/health`

### Memory Limits Enforced:
In `docker-compose.yml`, memory limits are pinned so containers can never freeze an 8 GB laptop:
- `backend`: `mem_limit: 2g`
- `frontend`: `mem_limit: 1g`

---

## 5. Model & Feature Toggles for Maximum Performance

Configure via `.env` or system environment variables:

| Variable | Default | Low-End Laptop Recommended | Description |
|---|---|---|---|
| `ENABLE_OCR_SIDECAR` | `false` | `false` | When false, runs live RapidOCR on every image. |
| `DEFECT_DETECTOR_BACKEND` | `hybrid` | `hybrid` | `hybrid` uses YOLO + OpenCV proposals; `onnx` uses neural model only. |
| `LLM_ENABLED` | `false` | `false` | Keep `false` on 8 GB laptops. System works 100% deterministically without LLM. |
| `LLM_MODEL` | `qwen2.5:1.5b` | `qwen2.5:1.5b` | If opting in to Ollama, use lightweight 1.5B model instead of 7B. |

### Optional Ollama LLM Opt-in:
If your laptop has 16 GB RAM and you want AI explanations in the chat:
```bash
# Start with the LLM profile
docker compose --profile llm up -d
```
Pull the lightweight model:
```bash
ollama pull qwen2.5:1.5b
```
