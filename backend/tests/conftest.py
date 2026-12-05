import hashlib
import os
import tempfile
from pathlib import Path

# Settings are read at import time, so the test database and storage must be
# configured before any `app` module is imported.
_TMP = tempfile.mkdtemp(prefix="sih_tests_")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{os.path.join(_TMP, 'test.db')}")
os.environ.setdefault("STORAGE_DIR", os.path.join(_TMP, "storage"))
os.environ.setdefault("REPORTS_DIR", os.path.join(_TMP, "storage", "reports"))
os.environ.setdefault("DEFECT_SAMPLES_DIR", os.path.join(_TMP, "storage", "defect_samples"))
os.environ.setdefault("PARAKHMAAN_QUANT_DIR", os.path.join(_TMP, "quantized_models"))

EXPECTED_DEFECT_ONNX_SHA256 = "2f9d7a796574b9fcbd644e996f567be82063dc300c56d58a847b303a09424bc8"
EXPECTED_DEFECT_ONNX_BYTES = 12773202
MODELS_CV_DIR = Path(__file__).resolve().parent.parent / "app" / "models_cv"


def snapshot_models_cv_hashes() -> dict[str, str]:
    """Return {relative_path: sha256} for every file inside backend/app/models_cv."""
    hashes: dict[str, str] = {}
    if not MODELS_CV_DIR.exists():
        return hashes
    for p in sorted(MODELS_CV_DIR.rglob("*")):
        if p.is_file():
            hashes[str(p.relative_to(MODELS_CV_DIR))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


INITIAL_MODELS_CV_HASHES = snapshot_models_cv_hashes()
