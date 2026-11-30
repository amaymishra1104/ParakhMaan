# ParakhMaan Deployment Guide

This guide covers deployment options for the **ParakhMaan** platform across:
1. **Local Developer / Inspector Laptop (Native Windows/Linux)**
2. **Containerized Deployment (Docker Compose)**
3. **Production Cloud / Server Deployment (Linux VM / Reverse Proxy)**

---

## 1. Native Windows / Linux Deployment

### Prerequisites
- Python 3.10+ (tested on Python 3.11)
- Node.js 18+ and npm
- Tesseract OCR (optional system fallback)

### Step 1: Clone & Configure
```bash
git clone https://github.com/your-org/ParakhMaan.git
cd ParakhMaan
```

### Step 2: Backend Setup
```bash
cd backend
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux:
source venv/bin/activate

pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

### Step 3: Frontend Setup
```bash
cd ../frontend
npm install
npm run build
npm run start
```
Frontend runs on `http://localhost:3000`, communicating with backend at `http://localhost:8000`.

---

## 2. Docker Compose Deployment (Recommended for Hackathons & Evaluators)

The Docker setup builds a clean, lightweight image without PyTorch dependencies, running on standard CPU with ONNX Runtime.

### Start Backend & Frontend:
```bash
docker compose up -d --build
```

### Check Logs & Health:
```bash
docker compose logs -f backend
curl http://localhost:8080/api/health
```

### With Optional Local LLM (Ollama):
```bash
docker compose --profile llm up -d
```

### Stop Services:
```bash
docker compose down
```

---

## 3. Production Cloud Deployment (AWS / GCP / DigitalOcean / Azure)

For production deployments on Ubuntu 22.04 LTS:

### System Configuration
```bash
sudo apt update && sudo apt install -y tesseract-ocr tesseract-ocr-eng libgl1 libglib2.0-0 nginx
```

### Systemd Service for Backend (`/etc/systemd/system/parakhmaan.service`):
```ini
[Unit]
Description=ParakhMaan FastAPI Compliance Backend
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/opt/parakhmaan/backend
Environment="PATH=/opt/parakhmaan/backend/venv/bin"
Environment="PYTHONPATH=/opt/parakhmaan/backend"
Environment="ENABLE_OCR_SIDECAR=false"
ExecStart=/opt/parakhmaan/backend/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always

[Install]
WantedBy=multi-user.target
```

### Nginx Reverse Proxy Configuration (`/etc/nginx/sites-available/parakhmaan`):
```nginx
server {
    listen 80;
    server_name parakhmaan.example.gov.in;

    location / {
        proxy_pass http://localhost:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location /api/ {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        client_max_body_size 50M;
    }
}
```
Enable with:
```bash
sudo ln -s /etc/nginx/sites-available/parakhmaan /etc/nginx/sites-enabled/
sudo systemctl restart nginx
sudo systemctl enable --now parakhmaan
```
