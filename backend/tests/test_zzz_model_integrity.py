from conftest import (
    EXPECTED_DEFECT_ONNX_BYTES,
    EXPECTED_DEFECT_ONNX_SHA256,
    INITIAL_MODELS_CV_HASHES,
    MODELS_CV_DIR,
    snapshot_models_cv_hashes,
)


def test_frozen_model_sha256_and_models_cv_unchanged():
    """Verify parakhmaan_defect_v1.onnx SHA-256 and models_cv/ remain untouched after tests."""
    model_path = MODELS_CV_DIR / "parakhmaan_defect_v1.onnx"
    assert model_path.exists(), f"Missing frozen defect model: {model_path}"
    assert model_path.stat().st_size == EXPECTED_DEFECT_ONNX_BYTES

    current_hashes = snapshot_models_cv_hashes()
    assert current_hashes.get("parakhmaan_defect_v1.onnx") == EXPECTED_DEFECT_ONNX_SHA256
    assert current_hashes == INITIAL_MODELS_CV_HASHES, (
        f"models_cv/ mutated during pytest! before={INITIAL_MODELS_CV_HASHES} after={current_hashes}"
    )
