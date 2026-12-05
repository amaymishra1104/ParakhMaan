import os
import secrets
from pathlib import Path
from urllib.parse import urlparse
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)

DEFAULT_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
]


def _parse_cors_origins(raw: str = "") -> list[str]:
    text = (raw or os.getenv("CORS_ORIGINS", "")).strip()
    if text:
        return [o.strip().rstrip("/") for o in text.split(",") if o.strip() and o.strip() != "*"]
    return list(DEFAULT_CORS_ORIGINS)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=(".env", "../.env"), extra="ignore")

    PROJECT_NAME: str = "ParakhMaan AI Compliance & Inspection Platform"
    API_V1_STR: str = "/api/v1"
    VERSION: str = "1.0.0"

    # Security (never ship a hardcoded production secret; require env in production)
    SECRET_KEY: str = os.getenv("SECRET_KEY") or _EPHEMERAL_DEV_SECRET
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    PUBLIC_BASE_URL: str = os.getenv("PUBLIC_BASE_URL") or os.getenv("PUBLIC_VERIFY_BASE_URL") or "http://localhost:3000"
    PUBLIC_VERIFY_BASE_URL: str = ""
    REQUIRE_AUTH: bool = os.getenv("REQUIRE_AUTH", "false").lower() in ("1", "true", "yes")
    DEMO_MODE: bool = os.getenv("DEMO_MODE", "true").lower() in ("1", "true", "yes")
    DEMO_PASSWORD: str = os.getenv("DEMO_PASSWORD", "demo")
    CORS_ORIGINS: str = ""
    AUDIT_ED25519_PRIVATE_KEY: str = os.getenv("AUDIT_ED25519_PRIVATE_KEY", "")
    AUDIT_ED25519_PUBLIC_KEY: str = os.getenv("AUDIT_ED25519_PUBLIC_KEY", "")

    # Rate Limiting
    LOGIN_RATE_LIMIT_MAX: int = int(os.getenv("LOGIN_RATE_LIMIT_MAX", "20"))
    UPLOAD_RATE_LIMIT_MAX: int = int(os.getenv("UPLOAD_RATE_LIMIT_MAX", "60"))
    RATE_LIMIT_WINDOW_SEC: int = int(os.getenv("RATE_LIMIT_WINDOW_SEC", "60"))

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR.as_posix()}/legal_metrology.db")

    # Storage
    STORAGE_DIR: str = os.getenv("STORAGE_DIR", str(BASE_DIR / "storage"))
    REPORTS_DIR: str = os.getenv("REPORTS_DIR", str(BASE_DIR / "storage" / "reports"))

    # LLM (Configurable local provider)
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "qwen2.5:7b")

    # Defect Inspection mode
    DEFECT_DETECTOR_BACKEND: str = os.getenv("DEFECT_DETECTOR_BACKEND", "hybrid")
    DEFECT_MODEL_PATH: str = os.getenv(
        "DEFECT_MODEL_PATH",
        str(BASE_DIR / "app" / "models_cv" / "parakhmaan_defect_v1.onnx")
    )
    DEFECT_MODEL_CLASSES: str = os.getenv("DEFECT_MODEL_CLASSES", "damaged")
    DEFECT_MODEL_INPUT_SIZE: int = int(os.getenv("DEFECT_MODEL_INPUT_SIZE", "640"))
    DEFECT_MODEL_CONF_THRESHOLD: float = float(os.getenv("DEFECT_MODEL_CONF_THRESHOLD", "0.25"))
    DEFECT_USE_HEURISTICS: bool = os.getenv("DEFECT_USE_HEURISTICS", "false").lower() in ("1", "true", "yes")
    DEFECT_SAMPLES_DIR: str = os.getenv("DEFECT_SAMPLES_DIR", str(BASE_DIR / "storage" / "defect_samples"))

    # Locked-down CORS (no wildcard '*')
    BACKEND_CORS_ORIGINS: list[str] = _parse_cors_origins()

    @model_validator(mode="after")
    def _finalize_security_settings(self) -> "Settings":
        if not (self.SECRET_KEY or "").strip():
            self.SECRET_KEY = _EPHEMERAL_DEV_SECRET
        legacy_verify = (self.PUBLIC_VERIFY_BASE_URL or "").strip()
        pub_base = (self.PUBLIC_BASE_URL or "").strip()
        if legacy_verify and pub_base == "http://localhost:3000":
            self.PUBLIC_BASE_URL = legacy_verify.rstrip("/")
        elif not pub_base:
            self.PUBLIC_BASE_URL = "http://localhost:3000"
        else:
            self.PUBLIC_BASE_URL = pub_base.rstrip("/")
        self.PUBLIC_VERIFY_BASE_URL = self.PUBLIC_BASE_URL

        origins = _parse_cors_origins(self.CORS_ORIGINS)
        parsed = urlparse(self.PUBLIC_BASE_URL)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            pub_origin = f"{parsed.scheme}://{parsed.netloc}"
            if pub_origin not in origins:
                origins.append(pub_origin)
        self.BACKEND_CORS_ORIGINS = origins
        return self


settings = Settings()

# Ensure storage directories exist
os.makedirs(settings.STORAGE_DIR, exist_ok=True)
os.makedirs(settings.REPORTS_DIR, exist_ok=True)
