import os
import re
import sys
import json
import cv2
import numpy as np
import base64
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image as PILImage

class OCRSpan:
    def __init__(self, text: str, confidence: float, bbox: List[float], image_id: Optional[str] = None):
        self.text = text
        self.confidence = confidence
        self.bbox = bbox  # [x_min, y_min, x_max, y_max]
        self.image_id = image_id

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "confidence": round(float(self.confidence), 4),
            "bbox": [round(float(b), 2) for b in self.bbox],
            "image_id": self.image_id
        }

class OCRService:
    """
    Expert Optical Character Recognition (OCR) Engine for Packaged Commodities.
    
    Architecture:
    1. Primary Cross-Platform Engine: RapidOCR (ONNX Runtime, CPU-optimized, no PyTorch).
    2. Fallback Engine 1: Windows Native Media OCR (winocr) on Windows.
    3. Fallback Engine 2: PyTesseract (if system binary installed).
    4. Fallback Engine 3: EasyOCR (if installed locally).
    
    Features:
    - Automatic 0° / 90° / 180° / 270° orientation detection using rapid thumbnail scoring.
    - Pack segmenting & border hand/finger suppression.
    - Expert adaptive image preprocessing (LAB-CLAHE, unsharp masking).
    - Zero pseudo-text guarantee: No fake text spans like '[Detected Text Region]'.
    - Sidecar ground-truth bypass is OFF by default (ENABLE_OCR_SIDECAR=false).
    """

    def __init__(self):
        self.engine_name = "RAPID_OCR_ONNX"
        self._rapid_ocr = None
        self._easyocr_reader = None
        self.last_best_angle = 0
        self.last_mode = "accurate"
        self.last_inkjet_ran = False
        self._init_primary_engine()

    def _init_primary_engine(self):
        try:
            from rapidocr_onnxruntime import RapidOCR

            intra_threads = int(os.getenv("OCR_INTRA_THREADS", str(min(6, os.cpu_count() or 4))))
            self._rapid_ocr = RapidOCR(
                intra_op_num_threads=intra_threads,
                inter_op_num_threads=1,
                rec_batch_num=24,
                det_limit_type="max",
                det_limit_side_len=1280,
            )
            if hasattr(self._rapid_ocr, "text_rec"):
                self._rapid_ocr.text_rec.rec_batch_num = 24
            if hasattr(self._rapid_ocr, "text_det"):
                self._rapid_ocr.text_det.limit_type = "max"
                self._rapid_ocr.text_det.limit_side_len = 1280
            self.engine_name = "RAPID_OCR_ONNX"
            return
        except Exception:
            self._rapid_ocr = None

        try:
            import winocr
            self.engine_name = "WINDOWS_MEDIA_OCR"
            return
        except Exception:
            pass

        try:
            import pytesseract
            self.engine_name = "PYTESSERACT"
            return
        except Exception:
            pass

        self.engine_name = "FALLBACK_OCR"

    def preprocess_image_for_ocr(self, img: np.ndarray, max_dim_limit: Optional[int] = 1800) -> np.ndarray:
        """
        Enhances packaging text, dot-matrix inkjet markings, and contrast.
        Clamps dimensions for CPU performance when max_dim_limit is set.
        """
        h, w = img.shape[:2]
        max_dim = max(h, w)
        
        # Clamp photos to max_dim_limit (default 1800px) preserving small statutory print
        if max_dim_limit is not None and max_dim > max_dim_limit:
            scale = float(max_dim_limit) / float(max_dim)
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        elif max_dim < 700:
            scale = 1.4
            img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)

        # Convert to LAB color space and apply CLAHE to L channel
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.2, tileGridSize=(8, 8))
        cl = clahe.apply(l)
        enhanced_lab = cv2.merge((cl, a, b))
        enhanced_bgr = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)

        # Unsharp mask to sharpen inkjet characters and fine 1mm statutory print
        gaussian = cv2.GaussianBlur(enhanced_bgr, (0, 0), 1.8)
        unsharp = cv2.addWeighted(enhanced_bgr, 1.25, gaussian, -0.25, 0)
        return unsharp

    @staticmethod
    def _unrotate_box(bbox: List[float], angle: int, orig_w: int, orig_h: int) -> List[float]:
        """Maps bounding box from rotated image coordinates back to pre-rotation (orig_w, orig_h) coordinates."""
        if angle == 0:
            return bbox
        x1, y1, x2, y2 = bbox
        corners = [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
        unrot = []
        for xr, yr in corners:
            if angle == 90:  # ROTATE_90_CLOCKWISE: (xr, yr) = (orig_h - 1 - y, x)
                unrot.append((yr, orig_h - 1 - xr))
            elif angle == 180:  # ROTATE_180
                unrot.append((orig_w - 1 - xr, orig_h - 1 - yr))
            elif angle == 270:  # ROTATE_90_COUNTERCLOCKWISE: (xr, yr) = (y, orig_w - 1 - x)
                unrot.append((orig_w - 1 - yr, xr))
            else:
                unrot.append((xr, yr))
        xs = [pt[0] for pt in unrot]
        ys = [pt[1] for pt in unrot]
        return [max(0.0, min(xs)), max(0.0, min(ys)), min(float(orig_w), max(xs)), min(float(orig_h), max(ys))]

    @staticmethod
    def _rotate_image(img: np.ndarray, angle: int) -> np.ndarray:
        if angle == 90:
            return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
        if angle == 180:
            return cv2.rotate(img, cv2.ROTATE_180)
        if angle == 270:
            return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return img

    @staticmethod
    def _score_horizontal_spans(results: Optional[List[Any]]) -> tuple[float, int]:
        """Return (horizontal_confidence_sum, horizontal_box_count) preferring bw >= 0.9*bh."""
        if not results:
            return 0.0, 0
        h_conf = 0.0
        h_cnt = 0
        for item in results:
            pts = item[0]
            conf = float(item[2])
            bw = max(p[0] for p in pts) - min(p[0] for p in pts)
            bh = max(p[1] for p in pts) - min(p[1] for p in pts)
            if bw >= 0.9 * max(1.0, bh):
                h_conf += conf
                h_cnt += 1
        return h_conf, h_cnt

    def _crop_pack_region(self, img: np.ndarray) -> Tuple[np.ndarray, Tuple[int, int]]:
        """Conservatively crop outer hand/background margins around printed packaging.

        Uses fast downscaled edge + skin suppression and falls back to full frame
        whenever the candidate box covers <30% or >=88% of the image area.
        """
        h, w = img.shape[:2]
        if min(h, w) < 300:
            return img, (0, 0)

        scale = min(1.0, 480.0 / float(max(h, w)))
        sw = max(1, int(w * scale))
        sh = max(1, int(h * scale))
        small = cv2.resize(img, (sw, sh), interpolation=cv2.INTER_AREA)

        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 45, 135)

        try:
            from app.services.scene_gate import scene_gate

            skin = scene_gate.compute_skin_mask(small)
            if np.count_nonzero(skin) > 0:
                border_mask = np.zeros_like(skin)
                bx = int(sw * 0.22)
                by = int(sh * 0.22)
                border_mask[:, :bx] = 255
                border_mask[:, sw - bx :] = 255
                border_mask[:by, :] = 255
                border_mask[sh - by :, :] = 255
                border_skin = cv2.bitwise_and(skin, border_mask)
                border_skin = cv2.dilate(border_skin, np.ones((11, 11), np.uint8))
                edges[border_skin > 0] = 0
        except Exception:
            pass

        dilated = cv2.dilate(edges, np.ones((13, 13), np.uint8), iterations=1)
        contours, _ = cv2.findContours(dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return img, (0, 0)

        min_comp_area = 0.005 * (sw * sh)
        kept = [cv2.boundingRect(c) for c in contours if cv2.contourArea(c) >= min_comp_area]
        if not kept:
            return img, (0, 0)

        sx1 = min(r[0] for r in kept)
        sy1 = min(r[1] for r in kept)
        sx2 = max(r[0] + r[2] for r in kept)
        sy2 = max(r[1] + r[3] for r in kept)
        area_ratio = float((sx2 - sx1) * (sy2 - sy1)) / float(sw * sh)
        if area_ratio < 0.30 or area_ratio >= 0.88:
            return img, (0, 0)

        pad_x = int(0.05 * w)
        pad_y = int(0.05 * h)
        ox1 = max(0, int(sx1 / scale) - pad_x)
        oy1 = max(0, int(sy1 / scale) - pad_y)
        ox2 = min(w, int(sx2 / scale) + pad_x)
        oy2 = min(h, int(sy2 / scale) + pad_y)
        if (ox2 - ox1) < 200 or (oy2 - oy1) < 200:
            return img, (0, 0)
        return img[oy1:oy2, ox1:ox2], (ox1, oy1)

    @staticmethod
    def _winocr_score_result(ocr_res: Any) -> Tuple[int, int]:
        horiz_words = 0
        char_len = 0
        for ln in getattr(ocr_res, "lines", []) or []:
            words = list(getattr(ln, "words", []) or [])
            if not words:
                continue
            x1 = min(w.bounding_rect.x for w in words)
            y1 = min(w.bounding_rect.y for w in words)
            x2 = max(w.bounding_rect.x + w.bounding_rect.width for w in words)
            y2 = max(w.bounding_rect.y + w.bounding_rect.height for w in words)
            if (x2 - x1) >= (y2 - y1) * 0.9:
                clean = [w for w in words if sum(c.isalnum() for c in w.text) >= 2]
                horiz_words += len(clean)
                char_len += sum(len(w.text.strip()) for w in clean)
        return horiz_words, char_len

    @staticmethod
    def _run_coro_sync(coro_factory):
        """Run an async winocr coroutine safely from both sync scripts and async FastAPI routes."""
        import asyncio
        from concurrent.futures import ThreadPoolExecutor

        def _worker():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(coro_factory())
            finally:
                loop.close()

        try:
            asyncio.get_running_loop()
            with ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(_worker).result(timeout=8.0)
        except RuntimeError:
            return _worker()

    def _winocr_horiz_words_0deg(self, img: np.ndarray) -> Optional[int]:
        """Fast (~0.15s) Windows-only 0-deg check returning horizontal word count, or None if unavailable."""
        if sys.platform != "win32":
            return None
        try:
            import winocr

            h, w = img.shape[:2]
            sc = min(1.0, 1280.0 / float(max(h, w)))
            small = cv2.resize(img, (max(1, int(w * sc)), max(1, int(h * sc))), interpolation=cv2.INTER_AREA) if sc < 1.0 else img
            pil_im = PILImage.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))

            res = self._run_coro_sync(lambda: winocr.recognize_pil(pil_im, lang="en"))
            words, _ = self._winocr_score_result(res)
            return words
        except Exception:
            return None

    def _winocr_best_orientation(self, img: np.ndarray, force_check: bool = False) -> Optional[int]:
        """Score rotations of <=1280px copy with Windows OCR (~0.15s upright, ~0.6s sideways)."""
        if sys.platform != "win32":
            return None
        try:
            import winocr

            h, w = img.shape[:2]
            sc = min(1.0, 1280.0 / float(max(h, w)))
            small = cv2.resize(img, (max(1, int(w * sc)), max(1, int(h * sc))), interpolation=cv2.INTER_AREA) if sc < 1.0 else img

            async def _run_batch(angles_list):
                out = {}
                for ang in angles_list:
                    pim = PILImage.fromarray(cv2.cvtColor(self._rotate_image(small, ang), cv2.COLOR_BGR2RGB))
                    out[ang] = await winocr.recognize_pil(pim, lang="en")
                return out

            if not force_check:
                pim0 = PILImage.fromarray(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
                res0 = self._run_coro_sync(lambda: winocr.recognize_pil(pim0, lang="en"))
                w0, c0 = self._winocr_score_result(res0)
                if w0 >= 12:
                    return 0
                raw_rest = self._run_coro_sync(lambda: _run_batch([90, 180, 270]))
                scores = {0: (w0, c0), **{a: self._winocr_score_result(r) for a, r in raw_rest.items()}}
            else:
                raw_all = self._run_coro_sync(lambda: _run_batch([0, 90, 180, 270]))
                scores = {a: self._winocr_score_result(r) for a, r in raw_all.items()}
                w0 = scores[0][0]

            angles = [0, 90, 180, 270]
            best_ang = max(angles, key=lambda a: (scores[a][0], scores[a][1]))
            best_w = scores[best_ang][0]
            if best_ang == 0:
                return 0
            # Strong guard against accidental 180-deg flip when 0-deg already reads upright words
            if best_ang == 180 and not (w0 < 5 and best_w >= 8) and best_w <= w0 * 3.0:
                non180 = max([0, 90, 270], key=lambda a: (scores[a][0], scores[a][1]))
                if non180 == 0:
                    return 0
                best_ang = non180
                best_w = scores[best_ang][0]
            if force_check:
                return best_ang if (best_w >= 2 and best_w > w0) else 0
            if best_w >= 3 and best_w > w0 * 1.6:
                return best_ang
            return 0
        except Exception:
            return None

    def _determine_best_orientation(
        self,
        img: np.ndarray,
        force_check: bool = False,
    ) -> int:
        """
        Determines the optimal 0°, 90°, 180°, or 270° orientation cheaply once before OCR.
        Uses Windows Media OCR on <=1280px on Windows (~0.6s) and 320px RapidOCR fallback on Linux.
        """
        win_ang = self._winocr_best_orientation(img, force_check=force_check)
        if win_ang is not None:
            return win_ang

        if self._rapid_ocr is None:
            return 0

        h, w = img.shape[:2]
        thumb_dim = 480
        scale = thumb_dim / float(max(h, w))
        thumb = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

        if not force_check:
            res_0, _ = self._rapid_ocr(thumb, use_cls=False)
            h_score_0, h_cnt_0 = self._score_horizontal_spans(res_0)
            if h_cnt_0 >= 4 and h_score_0 >= 3.0:
                return 0
            angles_to_try = [90, 270, 180]
            scores = {0: h_score_0}
        else:
            h_score_0 = 0.0
            scores = {0: 0.0}
            angles_to_try = [90, 270]

        for angle in angles_to_try:
            rot_thumb = self._rotate_image(thumb, angle)
            r, _ = self._rapid_ocr(rot_thumb, use_cls=False)
            h_sc, h_cnt = self._score_horizontal_spans(r)
            scores[angle] = h_sc
            # Short-circuit sideways checks as soon as 90 or 270 gives clear horizontal text
            if angle in (90, 270) and h_score_0 < 1.0 and h_cnt >= 6 and h_sc >= 5.0:
                return angle

        best_angle = max(scores, key=scores.get)
        if force_check:
            return best_angle if scores[best_angle] >= 1.5 else 0
        if scores[best_angle] > max(0.5, h_score_0) * 1.25 and scores[best_angle] >= 1.5:
            return best_angle
        return 0

    _INKJET_ANCHOR_RE = re.compile(
        r"(?:\bm\.?r\.?p\b|\bpkd\b|\bmfd\b|\bmfg\b|\buse[\s-]*by\b|\buseby\b|\bexp(?:iry)?\b|\bdate\s*of\s*(?:packaging|pkg|manufacture|mfg|expiry)?\b|\bbest\s*before\b|\blot\s*no\b|\bbatch\s*no|\bbatch\b)",
        re.IGNORECASE,
    )
    _ANCHOR_FIELD_CHECKS = (
        (re.compile(r"\bm\.?r\.?p\b", re.I), "mrp"),
        (re.compile(r"\b(?:batch(?:\s*no\.?)?|lot\s*no\.?)\b", re.I), "batch_number"),
        (re.compile(r"\b(?:pkd|mfd|mfg|date\s*of\s*(?:packaging|pkg|manufacture|mfg))\b", re.I), "manufacturing_date"),
        (re.compile(r"\b(?:exp(?:iry)?|use[\s-]*by|useby|best\s*before|date\s*of\s*expiry)\b", re.I), "expiry_date"),
    )

    def _find_missing_inkjet_anchors(self, existing_spans: List[OCRSpan]) -> List[OCRSpan]:
        """Return only anchor spans whose corresponding statutory value is still missing."""
        if not existing_spans:
            return []
        from app.services.declaration_service import declaration_extractor

        extracted = declaration_extractor.extract_from_spans([s.to_dict() for s in existing_spans])
        found_fields = {d.get("field_name") for d in extracted if d.get("field_name")}

        anchors: List[OCRSpan] = []
        for s in existing_spans:
            if len(s.text) > 45 or not self._INKJET_ANCHOR_RE.search(s.text):
                continue
            needs_roi = False
            for pat, target_field in self._ANCHOR_FIELD_CHECKS:
                if pat.search(s.text) and target_field not in found_fields:
                    needs_roi = True
                    break
            if needs_roi:
                anchors.append(s)
        return anchors

    @staticmethod
    def _box_overlap_ratio(box_a: List[float], box_b: List[float]) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b
        ix1, iy1 = max(ax1, bx1), max(ay1, by1)
        ix2, iy2 = min(ax2, bx2), min(ay2, by2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        inter = (ix2 - ix1) * (iy2 - iy1)
        area_a = max(1.0, (ax2 - ax1) * (ay2 - ay1))
        area_b = max(1.0, (bx2 - bx1) * (by2 - by1))
        return inter / min(area_a, area_b)

    def _extract_inkjet_roi_spans(
        self, rot_img: np.ndarray, existing_spans: List[OCRSpan], image_id: Optional[str]
    ) -> List[OCRSpan]:
        """
        Targets dot-matrix / inkjet batch, MRP, and PKD/EXP/USEBY panels with
        2x cubic upscale and adaptive thresholding ONLY when an anchor word is
        found and its value is missing. Runs upright (no cls / no multi-angle loop)
        and reuses confident Pass-1 boxes to avoid re-recognizing printed text.
        """
        self.last_inkjet_ran = False
        if self._rapid_ocr is None or not existing_spans:
            return []

        anchors = self._find_missing_inkjet_anchors(existing_spans)
        if not anchors:
            return []
        self.last_inkjet_ran = True

        orig_h, orig_w = rot_img.shape[:2]
        clusters: List[List[OCRSpan]] = []
        for a in anchors:
            acx = (a.bbox[0] + a.bbox[2]) / 2.0
            acy = (a.bbox[1] + a.bbox[3]) / 2.0
            placed = False
            for cl in clusters:
                ccx = sum((s.bbox[0] + s.bbox[2]) / 2.0 for s in cl) / len(cl)
                ccy = sum((s.bbox[1] + s.bbox[3]) / 2.0 for s in cl) / len(cl)
                if abs(acx - ccx) <= 650 and abs(acy - ccy) <= 650:
                    cl.append(a)
                    placed = True
                    break
            if not placed:
                clusters.append([a])

        clusters.sort(key=len, reverse=True)
        existing_texts = {s.text.strip().lower() for s in existing_spans}
        confident_boxes = [s.bbox for s in existing_spans if s.confidence >= 0.72]
        extra_spans: List[OCRSpan] = []

        for cl in clusters[:1]:
            xs1 = [s.bbox[0] for s in cl]
            ys1 = [s.bbox[1] for s in cl]
            xs2 = [s.bbox[2] for s in cl]
            ys2 = [s.bbox[3] for s in cl]
            x1 = max(0, int(min(xs1) - 120))
            y1 = max(0, int(min(ys1) - 100))
            x2 = min(orig_w, int(max(xs2) + 380))
            y2 = min(orig_h, int(max(ys2) + 220))
            if (x2 - x1) < 40 or (y2 - y1) < 40:
                continue

            roi = rot_img[y1:y2, x1:x2]
            up = cv2.resize(roi, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            gray_up = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
            blur_g = cv2.GaussianBlur(gray_up, (3, 3), 0)
            adapt = cv2.adaptiveThreshold(
                blur_g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
            )
            adapt_bgr = cv2.cvtColor(adapt, cv2.COLOR_GRAY2BGR)

            # Re-use Pass-1 recognition: run detector on upright adapt_bgr and skip
            # boxes already recognized with high confidence in Pass 1.
            if hasattr(self._rapid_ocr, "text_det") and hasattr(self._rapid_ocr, "text_rec") and hasattr(self._rapid_ocr, "get_crop_img_list"):
                dt_boxes, _ = self._rapid_ocr.text_det(adapt_bgr)
                if dt_boxes is None or len(dt_boxes) == 0:
                    continue
                dt_boxes = self._rapid_ocr.sorted_boxes(dt_boxes)
                novel_boxes = []
                novel_coords = []
                for box in dt_boxes:
                    bxs = [float(p[0]) for p in box]
                    bys = [float(p[1]) for p in box]
                    full_box = [
                        float(x1 + min(bxs) / 2.0),
                        float(y1 + min(bys) / 2.0),
                        float(x1 + max(bxs) / 2.0),
                        float(y1 + max(bys) / 2.0),
                    ]
                    if any(self._box_overlap_ratio(full_box, cb) >= 0.55 for cb in confident_boxes):
                        continue
                    novel_boxes.append(box)
                    novel_coords.append(full_box)
                if not novel_boxes:
                    continue
                crop_imgs = self._rapid_ocr.get_crop_img_list(adapt_bgr, novel_boxes)
                rec_res, _ = self._rapid_ocr.text_rec(crop_imgs)
                for coords, item in zip(novel_coords, rec_res or []):
                    txt = self._clean_ocr_text(item[0])
                    conf = float(item[1])
                    if not txt or conf < 0.35 or txt.lower() in existing_texts:
                        continue
                    extra_spans.append(OCRSpan(text=txt, confidence=conf, bbox=coords, image_id=image_id))
                    existing_texts.add(txt.lower())
            else:
                res, _ = self._rapid_ocr(adapt_bgr, use_cls=False)
                for item in res or []:
                    pts = item[0]
                    txt = self._clean_ocr_text(item[1])
                    conf = float(item[2])
                    if not txt or conf < 0.35 or txt.lower() in existing_texts:
                        continue
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    extra_spans.append(OCRSpan(
                        text=txt,
                        confidence=conf,
                        bbox=[x1 + min(xs) / 2.0, y1 + min(ys) / 2.0, x1 + max(xs) / 2.0, y1 + max(ys) / 2.0],
                        image_id=image_id,
                    ))
                    existing_texts.add(txt.lower())

        return extra_spans

    @staticmethod
    def resolve_mode_params(
        mode: Optional[str],
        max_dim_limit: Optional[int],
        enable_rotation_fallback: bool,
        enable_inkjet_roi: bool,
    ) -> tuple[str, Optional[int], bool, bool]:
        """Resolve 'quick' vs 'accurate' preset while preserving explicit caller flags when mode is None."""
        if mode:
            m = mode.strip().lower()
            if m == "quick":
                return "quick", 1280, True, False
            if m == "accurate":
                return "accurate", 1800, True, True
        return ("quick" if (max_dim_limit == 1280 and not enable_inkjet_roi) else "accurate"), max_dim_limit, enable_rotation_fallback, enable_inkjet_roi

    def extract_text(
        self,
        image_path: str,
        image_id: Optional[str] = None,
        surface_type: str = "FRONT",
        max_dim_limit: Optional[int] = 1800,
        enable_rotation_fallback: bool = True,
        enable_inkjet_roi: bool = True,
        mode: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        resolved_mode, max_dim_limit, enable_rotation_fallback, enable_inkjet_roi = self.resolve_mode_params(
            mode, max_dim_limit, enable_rotation_fallback, enable_inkjet_roi
        )
        self.last_mode = resolved_mode
        self.last_inkjet_ran = False
        if not os.path.exists(image_path):
            return []

        from app.services.image_io import load_image_bgr
        img = load_image_bgr(image_path)

        if img is None:
            return []

        orig_h, orig_w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

        # Blank/Empty Image Gate: Check if standard deviation or edge count is near zero
        std_dev = float(np.std(gray))
        edges = cv2.Canny(gray, 50, 150)
        if std_dev < 14.0 or np.count_nonzero(edges) < 25:
            return []

        # Sidecar shortcut: Opt-in only for benchmarks/tests via ENABLE_OCR_SIDECAR=true
        if os.getenv("ENABLE_OCR_SIDECAR", "false").lower() in ("true", "1", "yes"):
            sidecar_meta = self._check_sidecar_metadata(image_path, image_id)
            if sidecar_meta is not None:
                return [span.to_dict() for span in sidecar_meta]

        # Crop conservatively to pack region (exclusions only on clear hand/background borders)
        pack_img, (ox, oy) = self._crop_pack_region(img)
        pack_h, pack_w = pack_img.shape[:2]

        # -------------------------------------------------------------
        # 1. Primary Engine: RapidOCR (ONNX Runtime, single oriented pass)
        # -------------------------------------------------------------
        if self._rapid_ocr is not None:
            try:
                best_angle = 0
                if enable_rotation_fallback:
                    if resolved_mode == "quick":
                        w0 = self._winocr_horiz_words_0deg(pack_img)
                        if w0 is not None and w0 < 4:
                            best_angle = self._determine_best_orientation(pack_img, force_check=True)
                    else:
                        best_angle = self._determine_best_orientation(pack_img, force_check=False)

                rot_pack = self._rotate_image(pack_img, best_angle)
                rot_h, rot_w = rot_pack.shape[:2]
                ocr_target = self.preprocess_image_for_ocr(rot_pack, max_dim_limit=max_dim_limit)
                enh_h, enh_w = ocr_target.shape[:2]

                # Single full pass with use_cls=False since orientation was chosen above.
                results, _ = self._rapid_ocr(ocr_target, use_cls=False)

                # Linux/no-winocr quick-mode fallback if upright pass returned very few horizontal spans.
                if enable_rotation_fallback and resolved_mode == "quick" and best_angle == 0 and sys.platform != "win32":
                    h_cnt = 0
                    for item in results or []:
                        pts = item[0]
                        bw = max(p[0] for p in pts) - min(p[0] for p in pts)
                        bh = max(p[1] for p in pts) - min(p[1] for p in pts)
                        if bw >= 0.9 * max(1.0, bh):
                            h_cnt += 1
                    if h_cnt < 4:
                        best_angle = self._determine_best_orientation(pack_img, force_check=True)
                        if best_angle != 0:
                            rot_pack = self._rotate_image(pack_img, best_angle)
                            rot_h, rot_w = rot_pack.shape[:2]
                            ocr_target = self.preprocess_image_for_ocr(rot_pack, max_dim_limit=max_dim_limit)
                            enh_h, enh_w = ocr_target.shape[:2]
                            results, _ = self._rapid_ocr(ocr_target, use_cls=False)

                self.last_best_angle = best_angle

                if results:
                    rot_spans: List[OCRSpan] = []
                    for item in results:
                        pts = item[0]
                        txt = self._clean_ocr_text(item[1])
                        conf = float(item[2])
                        if not txt or conf < 0.25:
                            continue
                        xs = [p[0] for p in pts]
                        ys = [p[1] for p in pts]
                        rx1 = min(xs) * (rot_w / float(enh_w))
                        ry1 = min(ys) * (rot_h / float(enh_h))
                        rx2 = max(xs) * (rot_w / float(enh_w))
                        ry2 = max(ys) * (rot_h / float(enh_h))
                        rot_spans.append(OCRSpan(text=txt, confidence=conf, bbox=[rx1, ry1, rx2, ry2], image_id=image_id))

                    if enable_inkjet_roi and rot_spans:
                        rot_spans.extend(self._extract_inkjet_roi_spans(rot_pack, rot_spans, image_id))

                    spans: List[OCRSpan] = []
                    for sp in rot_spans:
                        unrot_box = self._unrotate_box(sp.bbox, best_angle, pack_w, pack_h)
                        spans.append(OCRSpan(
                            text=sp.text,
                            confidence=sp.confidence,
                            bbox=[unrot_box[0] + ox, unrot_box[1] + oy, unrot_box[2] + ox, unrot_box[3] + oy],
                            image_id=image_id,
                        ))

                    return [s.to_dict() for s in spans]
                return []
            except Exception as e_rapid:
                pass

        enhanced_img = self.preprocess_image_for_ocr(img, max_dim_limit=max_dim_limit)

        # -------------------------------------------------------------
        # 2. Windows Native Media OCR (Windows fallback)
        # -------------------------------------------------------------
        try:
            import winocr
            from concurrent.futures import ThreadPoolExecutor
            import asyncio

            win_img = enhanced_img
            win_h, win_w = win_img.shape[:2]
            win_scale = min(2000.0 / win_w, 2000.0 / win_h, 1.0)
            if win_scale < 1.0:
                win_img = cv2.resize(enhanced_img, (int(win_w * win_scale), int(win_h * win_scale)))
            
            w_scale_x = orig_w / float(win_img.shape[1])
            w_scale_y = orig_h / float(win_img.shape[0])
            pil_img = PILImage.fromarray(cv2.cvtColor(win_img, cv2.COLOR_BGR2RGB))

            def _winocr_thread_worker():
                t_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(t_loop)
                try:
                    return t_loop.run_until_complete(winocr.recognize_pil(pil_img, lang='en'))
                finally:
                    t_loop.close()

            with ThreadPoolExecutor(max_workers=1) as executor:
                future = executor.submit(_winocr_thread_worker)
                ocr_result = future.result(timeout=10.0)

            if ocr_result and hasattr(ocr_result, "lines") and len(ocr_result.lines) > 0:
                spans = []
                for line in ocr_result.lines:
                    text_str = self._clean_ocr_text(line.text)
                    if not text_str:
                        continue
                    if line.words:
                        bx1 = min(wrd.bounding_rect.x for wrd in line.words) * w_scale_x
                        by1 = min(wrd.bounding_rect.y for wrd in line.words) * w_scale_y
                        bx2 = max(wrd.bounding_rect.x + wrd.bounding_rect.width for wrd in line.words) * w_scale_x
                        by2 = max(wrd.bounding_rect.y + wrd.bounding_rect.height for wrd in line.words) * w_scale_y
                    else:
                        bx1, by1, bx2, by2 = 0, 0, orig_w, 30

                    spans.append(OCRSpan(
                        text=text_str,
                        confidence=0.92,
                        bbox=[bx1, by1, bx2, by2],
                        image_id=image_id
                    ))
                if spans:
                    return [span.to_dict() for span in spans]
        except Exception:
            pass

        # -------------------------------------------------------------
        # 3. PyTesseract Fallback
        # -------------------------------------------------------------
        try:
            import pytesseract
            pil_img = PILImage.fromarray(cv2.cvtColor(enhanced_img, cv2.COLOR_BGR2RGB))
            custom_config = r'--oem 3 --psm 11'
            data = pytesseract.image_to_data(pil_img, config=custom_config, output_type=pytesseract.Output.DICT)
            spans = []
            scale_x = orig_w / float(enhanced_img.shape[1])
            scale_y = orig_h / float(enhanced_img.shape[0])
            for i in range(len(data['text'])):
                txt = self._clean_ocr_text(data['text'][i])
                if txt and int(data['conf'][i]) > 20:
                    x = data['left'][i] * scale_x
                    y = data['top'][i] * scale_y
                    bw = data['width'][i] * scale_x
                    bh = data['height'][i] * scale_y
                    spans.append(OCRSpan(
                        text=txt,
                        confidence=float(data['conf'][i]) / 100.0,
                        bbox=[x, y, x + bw, y + bh],
                        image_id=image_id
                    ))
            if spans:
                return [span.to_dict() for span in spans]
        except Exception:
            pass

        # -------------------------------------------------------------
        # 4. EasyOCR Fallback (optional)
        # -------------------------------------------------------------
        try:
            import easyocr
            if self._easyocr_reader is None:
                self._easyocr_reader = easyocr.Reader(['en'], gpu=False)

            results = self._easyocr_reader.readtext(cv2.cvtColor(enhanced_img, cv2.COLOR_BGR2RGB))
            if results:
                spans = []
                eff_scale_x = orig_w / float(enhanced_img.shape[1])
                eff_scale_y = orig_h / float(enhanced_img.shape[0])
                for bbox, text_str, conf in results:
                    cleaned_txt = self._clean_ocr_text(text_str)
                    if cleaned_txt and float(conf) > 0.15:
                        xs = [pt[0] for pt in bbox]
                        ys = [pt[1] for pt in bbox]
                        spans.append(OCRSpan(
                            text=cleaned_txt,
                            confidence=float(conf),
                            bbox=[min(xs) * eff_scale_x, min(ys) * eff_scale_y, max(xs) * eff_scale_x, max(ys) * eff_scale_y],
                            image_id=image_id
                        ))
                if spans:
                    return [span.to_dict() for span in spans]
        except Exception:
            pass

        # If all OCR engines return empty or fail, return strictly empty spans (never fake text)
        return []

    def _clean_ocr_text(self, text: str) -> str:
        """Normalizes typography, fixes common OCR artifacts, and cleans symbols."""
        if not text:
            return ""
        t = text.strip()
        t = t.replace("`", "").replace("’", "'").replace("“", '"').replace("”", '"')
        t = " ".join(t.split())
        return t

    def _check_sidecar_metadata(self, image_path: str, image_id: Optional[str]) -> Optional[List[OCRSpan]]:
        base, _ = os.path.splitext(image_path)
        meta_path = base + ".json"
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    spans = []
                    for item in data.get("ocr_spans", []):
                        spans.append(OCRSpan(
                            text=item.get("text", ""),
                            confidence=float(item.get("confidence", 0.95)),
                            bbox=item.get("bbox", [10, 10, 100, 30]),
                            image_id=image_id
                        ))
                    return spans
            except Exception:
                pass
        return None

ocr_service = OCRService()
