import os
import secrets
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "")
    if raw.strip():
        return [o.strip() for o in raw.split(",") if o.strip() and o.strip() != "*"]
    return [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=True, env_file=".env", extra="ignore")

    PROJECT_NAME: str = "ParakhMaan AI Compliance & Inspection Platform"
    API_V1_STR: str = "/api/v1"
    VERSION: str = "1.0.0"

    # Security (never ship a hardcoded production secret; require env in production)
    SECRET_KEY: str = os.getenv("SECRET_KEY") or _EPHEMERAL_DEV_SECRET
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    PUBLIC_VERIFY_BASE_URL: str = os.getenv("PUBLIC_VERIFY_BASE_URL", "http://localhost:3000")
    REQUIRE_AUTH: bool = os.getenv("REQUIRE_AUTH", "false").lower() in ("1", "true", "yes")
    DEMO_MODE: bool = os.getenv("DEMO_MODE", "true").lower() in ("1", "true", "yes")
    DEMO_PASSWORD: str = os.getenv("DEMO_PASSWORD", "demo")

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

settings = Settings()

# Ensure storage directories exist
os.makedirs(settings.STORAGE_DIR, exist_ok=True)
os.makedirs(settings.REPORTS_DIR, exist_ok=True)
