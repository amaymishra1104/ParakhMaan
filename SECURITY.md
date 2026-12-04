# ParakhMaan Security Architecture & Threat Model

## 1. Authentication, Authorization & Transport Hardening
- **Password hashing (`backend/app/core/security.py`):** All new accounts and logins hash passwords using `bcrypt` with per-password random salts (`rounds=10`). Legacy salted SHA-256 hashes (if present from older DB files) are transparently upgraded to `bcrypt` upon successful login; plaintext comparison is removed.
- **JWT & Secrets (`backend/app/core/config.py`):** Tokens include `exp`, `iat`, `jti`, `sub`, and `role`, defaulting to `ACCESS_TOKEN_EXPIRE_MINUTES=60`. `SECRET_KEY` is read strictly from environment (`SECRET_KEY`); when omitted in local dev, a fresh random ephemeral key is generated per process rather than hardcoding a static secret.
- **Role-Based Access Control (`backend/app/api/auth.py`):** Mutating routes (`POST /inspections`, `/images`, `/process`, `/finalize`, `/review`) enforce `INSPECTOR`, `SUPERVISOR`, or `ADMIN` roles (`VIEWER` receives `403`). Public `/auth/register` restricts self-assigned roles to `VIEWER` or `INSPECTOR`.
  - Production deployments **must** set `REQUIRE_AUTH=true` and `DEMO_MODE=false` in `.env` so unauthenticated fallback to the demo inspector and auto-seeding of demo accounts are disabled (`401 Unauthorized` when missing Bearer token).
- **Rate Limiting (`backend/app/core/rate_limit.py`):** Sliding-window per-IP rate limiting protects `/auth/login` (`LOGIN_RATE_LIMIT_MAX`, default `20/60s`) and image upload/capture endpoints (`UPLOAD_RATE_LIMIT_MAX`, default `60/60s`), returning HTTP `429`.
- **Upload Validation & EXIF Sanitization (`backend/app/services/storage_service.py`):** Rejects empty/oversized uploads (`MAX_UPLOAD_MB`, default `25 MB` → HTTP `413`), unknown extensions, and invalid non-image byte payloads (`400`). Applies EXIF / HEIF orientation **before** re-encoding pixel-only JPEG/PNG bytes without EXIF/GPS camera metadata, then computes SHA-256 of the canonical stored artifact.
- **CORS (`backend/app/main.py`):** Wildcard `*` origin is removed; only explicit origins in `BACKEND_CORS_ORIGINS` / `CORS_ORIGINS` with restricted methods/headers are permitted.

## 2. Tamper-Evident Audit Ledger (`audit_log`)
- Every key inspection event (`INSPECTION_CREATED`, `IMAGE_UPLOADED`, `CAMERA_CAPTURED`, `RULE_ENGINE_EVALUATED`, `INSPECTION_FINALIZED`, `PDF_REPORT_GENERATED`) appends a row to `audit_log`:
  `id, timestamp, user, action, record_id, payload_hash, prev_hash, entry_hash`
  where `entry_hash = SHA-256(timestamp|user|action|record_id|payload_hash|prev_hash)`.
- Each final PDF embeds a QR code pointing to `/verify?inspection_id=<id>`, and the finished PDF's SHA-256 is recorded in both `inspections.report_sha256` and `audit_log` (`PDF_REPORT_GENERATED`).
- `GET /api/v1/audit/verify` recomputes the full hash chain and returns the first broken entry. `GET /api/v1/audit/verify/document/{inspection_id}` checks the chain, all uploaded photos on disk, and the PDF report on disk (or a user-supplied local PDF SHA-256) and reports `unchanged` or `modified`.

## 3. What This Ledger Protects Against — and What It Does Not

### Protected
1. **Post-hoc row tampering in `audit_log`:** Modifying any field (`user`, `action`, `record_id`, `payload_hash`, `timestamp`, `prev_hash`) or deleting an interior row invalidates `entry_hash` or breaks `prev_hash` linkage, immediately failing `/api/v1/audit/verify`.
2. **Photo tampering or substitution on disk:** Altering or replacing an uploaded package photo changes its SHA-256 and fails verification against `images.sha256_hash` and `audit_log`.
3. **PDF report tampering:** Modifying any byte in a generated PDF report changes its SHA-256 and causes the QR `/verify` page to report `modified`.

### Not Protected (Threat Model Boundaries)
1. **Full host / database + code compromise:** Because hash verification uses the same local SQLite/SQL database without external signing or off-host anchoring, an attacker with full filesystem/DB admin access could rewrite the entire `audit_log` chain from genesis AND update stored hashes simultaneously.
2. **Pre-upload capture integrity (analog hole):** Hashing occurs when the server receives the upload; it guarantees the server still holds the exact sanitized image it ingested, not that the camera itself was unspoofed prior to upload.
3. **In-memory rate limiting across workers:** `SlidingWindowRateLimiter` is per-process in-memory; multi-worker production deployments should place Redis-backed rate limiting or an API gateway in front of Uvicorn.
4. **TLS termination:** TLS/HTTPS must be terminated by a reverse proxy (Nginx/Caddy/ALB) in production so Bearer tokens and photos are encrypted in transit.
