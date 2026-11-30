"""
ParakhMaan — PatchCore Deep Unsupervised Anomaly Detection Service
===================================================================
Few-shot memory-bank visual anomaly detection using pretrained ResNet18 patch embeddings
via ONNX Runtime. Enables zero-defect training on 10-30 good frames and instant localization
of novel defects (scratches, dents, tears, foreign contamination, stains).
"""

import os
import io
import time
import base64
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

import cv2
import numpy as np
from sklearn.neighbors import NearestNeighbors

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
STORAGE_MODELS_DIR = BACKEND_DIR / "storage" / "anomaly_models"
STORAGE_MODELS_DIR.mkdir(parents=True, exist_ok=True)
MODELS_CV_DIR = BACKEND_DIR / "app" / "models_cv"
RESNET18_ONNX_PATH = MODELS_CV_DIR / "resnet18_patchcore.onnx"


class PatchCoreAnomalyDetector:
    """
    Industrial PatchCore anomaly detection engine.
    - Pretrained ResNet18 layer2+layer3 local neighborhood patch embeddings via ONNX Runtime.
    - Fixed random orthogonal projection (384 -> 64 dimensions) for sub-20ms nearest-neighbor inference.
    - Greedy Coreset subsampling for compact memory bank storage (< 500 KB per product).
    - Per-product enrollment and adaptive threshold calibration.
    """

    def __init__(
        self,
        onnx_model_path: Optional[str] = None,
        embedding_dim: int = 384,
        projected_dim: int = 64,
        coreset_size: int = 1500,
        default_threshold: float = 0.50,
    ):
        self.onnx_path = Path(onnx_model_path) if onnx_model_path else RESNET18_ONNX_PATH
        self.embedding_dim = embedding_dim
        self.projected_dim = projected_dim
        self.coreset_size = coreset_size
        self.default_threshold = default_threshold

        self._session = None
        self._init_onnx_session()

        # Fixed orthogonal projection matrix (reproducible seed=42)
        rng = np.random.RandomState(42)
        rand_mat = rng.randn(self.embedding_dim, self.projected_dim).astype(np.float32)
        q, _ = np.linalg.qr(rand_mat)
        self.projection_matrix = q.astype(np.float32)  # shape (384, 64)

        # Active memory bank cache
        self.active_product_id: Optional[str] = None
        self.memory_bank: Optional[np.ndarray] = None
        self.nn_model: Optional[NearestNeighbors] = None
        self.threshold: float = default_threshold

        # Ensure a default golden baseline exists
        self._ensure_default_baseline()

    def _init_onnx_session(self):
        if not self.onnx_path.exists():
            return
        try:
            import onnxruntime as ort
            sess_opts = ort.SessionOptions()
            sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            sess_opts.intra_op_num_threads = min(2, os.cpu_count() or 1)
            self._session = ort.InferenceSession(
                str(self.onnx_path), sess_opts, providers=["CPUExecutionProvider"]
            )
        except Exception as e:
            print(f"Warning: Failed to initialize PatchCore ONNX session: {e}")
            self._session = None

    def _extract_patch_embeddings(self, img_bgr: np.ndarray) -> np.ndarray:
        """
        Runs image through ResNet18 patch extractor.
        Input: (H, W, 3) BGR
        Output: (1024, 64) float32 projected patch feature vectors.
        """
        # Resize to 256x256
        resized = cv2.resize(img_bgr, (256, 256), interpolation=cv2.INTER_LINEAR)
        # Convert BGR to RGB and scale to [0, 1]
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0

        if self._session is not None:
            # Normalize with ImageNet mean and std
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            norm = (rgb - mean) / std
            blob = norm.transpose(2, 0, 1)[np.newaxis, ...]  # (1, 3, 256, 256)

            input_name = self._session.get_inputs()[0].name
            # Output shape: (1, 384, 32, 32)
            out = self._session.run(None, {input_name: blob})[0]
            # Reshape (1, 384, 32, 32) -> (1024, 384)
            feat = out[0].reshape(self.embedding_dim, -1).transpose(1, 0)
        else:
            # Lightweight CPU fallback using multi-scale spatial gradients
            gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
            gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0)
            gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1)
            mag = cv2.magnitude(gx, gy)
            # 32x32 spatial pooling
            feat = cv2.resize(mag, (32, 32)).reshape(-1, 1)
            feat = np.repeat(feat, self.embedding_dim, axis=1)

        # L2-normalize patch features
        norms = np.linalg.norm(feat, axis=1, keepdims=True)
        feat_norm = feat / np.maximum(norms, 1e-6)

        # Project to (1024, 64)
        projected = np.dot(feat_norm, self.projection_matrix)
        return projected.astype(np.float32)

    def _greedy_coreset(self, features: np.ndarray, n_samples: int) -> np.ndarray:
        """Greedy k-center coreset selection to eliminate redundant patches."""
        n_features = len(features)
        if n_features <= n_samples:
            return features

        selected_indices = [np.random.randint(0, n_features)]
        dist_mat = np.linalg.norm(features - features[selected_indices[0]], axis=1)

        for _ in range(1, n_samples):
            farthest = int(np.argmax(dist_mat))
            selected_indices.append(farthest)
            new_dist = np.linalg.norm(features - features[farthest], axis=1)
            dist_mat = np.minimum(dist_mat, new_dist)

        return features[selected_indices]

    def enroll_product(
        self,
        product_id: str,
        images_bgr: List[np.ndarray],
        k_std: float = 3.2,
    ) -> Dict[str, Any]:
        """
        Enrolls a good product from 5 to 30 clean frames.
        Stores calibrated memory bank in storage/anomaly_models/<product_id>.npz.
        """
        if len(images_bgr) == 0:
            raise ValueError("No images provided for product enrollment.")

        all_patches = []
        for img in images_bgr:
            patches = self._extract_patch_embeddings(img)
            all_patches.append(patches)

        all_patches = np.concatenate(all_patches, axis=0)  # (N * 1024, 64)

        # Core-set reduction
        target_size = min(self.coreset_size, len(all_patches))
        coreset = self._greedy_coreset(all_patches, target_size)

        # Fit NearestNeighbors
        nn = NearestNeighbors(n_neighbors=1, algorithm="auto", metric="euclidean")
        nn.fit(coreset)

        # Calibrate threshold on the training samples
        scores = []
        for patches in all_patches.reshape(len(images_bgr), 1024, self.projected_dim):
            dists, _ = nn.kneighbors(patches)
            score = float(np.percentile(dists, 98))
            scores.append(score)

        mean_score = float(np.mean(scores))
        std_score = float(np.std(scores))
        effective_std = max(0.018, std_score)
        calibrated_threshold = max(0.185, round(mean_score + k_std * effective_std, 4))

        # Save model file
        model_file = STORAGE_MODELS_DIR / f"{product_id}.npz"
        np.savez_compressed(
            str(model_file),
            memory_bank=coreset,
            threshold=calibrated_threshold,
            product_id=product_id,
            mean_score=mean_score,
            std_score=std_score,
            sample_count=len(images_bgr),
            enrolled_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        )

        # Update active in-memory model
        self.load_product(product_id)

        return {
            "status": "ENROLLED",
            "product_id": product_id,
            "sample_count": len(images_bgr),
            "memory_bank_patches": len(coreset),
            "calibrated_threshold": calibrated_threshold,
            "mean_score": round(mean_score, 4),
            "std_score": round(std_score, 4),
            "model_path": str(model_file)
        }

    def load_product(self, product_id: str) -> bool:
        """Loads a specific product's memory bank into memory."""
        model_file = STORAGE_MODELS_DIR / f"{product_id}.npz"
        if not model_file.exists():
            return False

        try:
            data = np.load(str(model_file), allow_pickle=True)
            self.memory_bank = data["memory_bank"]
            self.threshold = float(data["threshold"])
            self.active_product_id = product_id

            self.nn_model = NearestNeighbors(n_neighbors=1, algorithm="auto", metric="euclidean")
            self.nn_model.fit(self.memory_bank)
            return True
        except Exception as e:
            print(f"Error loading anomaly model for {product_id}: {e}")
            return False

    def _ensure_default_baseline(self):
        """Creates a baseline memory bank for general clean surfaces if none exists."""
        default_file = STORAGE_MODELS_DIR / "default.npz"
        if default_file.exists():
            self.load_product("default")
            return

        # Generate a synthetic set of clean surfaces
        synthetic_clean = []
        for seed in range(5):
            rng = np.random.RandomState(seed)
            base = np.full((320, 320, 3), 160 + rng.randint(-15, 15), dtype=np.uint8)
            noise = rng.normal(0, 3, (320, 320, 3)).astype(np.int16)
            clean = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
            synthetic_clean.append(clean)

        self.enroll_product("default", synthetic_clean, k_std=2.5)

    def predict(
        self,
        img_bgr: np.ndarray,
        product_id: Optional[str] = None,
        product_mask: Optional[np.ndarray] = None
    ) -> Dict[str, Any]:
        """
        Infers anomaly score and localized anomaly regions for a test frame.
        """
        target_product = product_id or "default"
        if target_product != self.active_product_id:
            self.load_product(target_product)

        if self.nn_model is None:
            self._ensure_default_baseline()

        h0, w0 = img_bgr.shape[:2]
        patches = self._extract_patch_embeddings(img_bgr)  # (1024, 64)

        # Query nearest prototype distance for each patch
        dists, _ = self.nn_model.kneighbors(patches)  # (1024, 1)
        patch_dists = dists.flatten()  # 1024 distances

        # Reshape to (32, 32) spatial grid
        anomaly_map = patch_dists.reshape(32, 32)

        # Upsample anomaly map to original image resolution
        anomaly_map_full = cv2.resize(anomaly_map, (w0, h0), interpolation=cv2.INTER_CUBIC)
        anomaly_map_full = cv2.GaussianBlur(anomaly_map_full, (15, 15), 0)

        # Apply product mask if provided (ignore background)
        if product_mask is not None and product_mask.shape[:2] == (h0, w0):
            mask_binary = (product_mask > 0).astype(np.float32)
            effective_map = anomaly_map_full * mask_binary
            valid_px = effective_map[product_mask > 0]
            anomaly_score = float(np.percentile(valid_px, 98)) if valid_px.size > 0 else float(np.percentile(anomaly_map_full, 98))
        else:
            anomaly_score = float(np.percentile(anomaly_map_full, 98))

        is_anomaly = anomaly_score >= self.threshold
        conf = min(0.98, max(0.40, (anomaly_score / max(1e-4, self.threshold)) * 0.70))

        # Extract localized anomaly bounding boxes
        anomaly_regions = []
        if is_anomaly:
            region_mask = (anomaly_map_full >= self.threshold).astype(np.uint8) * 255
            if product_mask is not None:
                region_mask = cv2.bitwise_and(region_mask, product_mask)

            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
            region_mask = cv2.morphologyEx(region_mask, cv2.MORPH_OPEN, k)
            region_mask = cv2.morphologyEx(region_mask, cv2.MORPH_CLOSE, k)

            num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(region_mask)
            min_area = int(0.001 * (h0 * w0))
            for i in range(1, num_labels):
                x, y, bw, bh, area = stats[i]
                if area >= min_area:
                    severity = "CRITICAL" if anomaly_score >= 1.5 * self.threshold else "HIGH" if anomaly_score >= 1.2 * self.threshold else "MEDIUM"
                    anomaly_regions.append({
                        "box": [int(x), int(y), int(x + bw), int(y + bh)],
                        "confidence": round(conf, 3),
                        "severity": severity,
                        "area_px": int(area),
                        "anomaly_distance": round(anomaly_score, 4)
                    })

        # Generate base64 heatmap for UI overlay
        norm_map = np.clip((anomaly_map_full / max(1e-4, self.threshold * 1.5)) * 255, 0, 255).astype(np.uint8)
        color_heatmap = cv2.applyColorMap(norm_map, cv2.COLORMAP_JET)
        _, buf = cv2.imencode(".jpg", color_heatmap, [cv2.IMWRITE_JPEG_QUALITY, 70])
        heatmap_b64 = base64.b64encode(buf).decode("utf-8")

        return {
            "is_anomaly": is_anomaly,
            "anomaly_score": round(anomaly_score, 4),
            "threshold": round(self.threshold, 4),
            "confidence": round(conf, 3),
            "anomaly_regions": anomaly_regions,
            "heatmap_base64": heatmap_b64,
            "active_product_id": self.active_product_id,
        }


patchcore_service = PatchCoreAnomalyDetector()
