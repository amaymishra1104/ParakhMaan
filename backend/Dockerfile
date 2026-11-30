# ParakhMaan Backend Dockerfile - CPU-Only Lightweight Runtime (< 1.5 GB)
# No PyTorch in runtime image; ONNX Runtime CPU execution only
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    ENABLE_OCR_SIDECAR=false \
    ORT_TENSORRT_UNAVAILABLE=1

WORKDIR /app

# Install system runtime dependencies: Tesseract OCR, OpenCV graphics libs, curl for healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    tesseract-ocr-eng \
    libgl1 \
    libglib2.0-0 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install lightweight CPU python dependencies (RapidOCR ONNX, OpenCV headless, FastAPI, etc. - Zero PyTorch)
COPY requirements.docker.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Create non-root user
RUN groupadd -g 10001 appgroup && \
    useradd -u 10001 -g appgroup -s /bin/bash -m appuser

# Copy application source code and models
COPY . .

# Create storage directory and set ownership to appuser
RUN mkdir -p /app/storage/reports /app/storage/anomaly_models /app/storage/defect_samples /app/storage/benchmarks && \
    chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

# Container healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
