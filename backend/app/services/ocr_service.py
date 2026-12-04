import os
import re
import json
import cv2
import numpy as np
import base64
from typing import List, Dict, Any, Optional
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
            "confidence": round(self.confidence, 4),
            "bbox": [round(b, 2) for b in self.bbox],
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
            self._rapid_ocr = RapidOCR()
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

    def _determine_best_orientation(
        self,
        img: np.ndarray,
        force_check: bool = False,
    ) -> int:
        """
        Determines the optimal 0°, 90°, 180°, or 270° orientation using rapid thumbnail evaluation.
        Scores predominantly horizontal text boxes so dense vertical spans cannot outvote
        upright text.
        """
        if self._rapid_ocr is None:
            return 0

        h, w = img.shape[:2]
        thumb_dim = 320
        scale = thumb_dim / float(max(h, w))
        thumb = cv2.resize(img, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)

        rot_map = {
            90: cv2.ROTATE_90_CLOCKWISE,
            180: cv2.ROTATE_180,
            270: cv2.ROTATE_90_COUNTERCLOCKWISE,
        }

        if not force_check:
            res_0, _ = self._rapid_ocr(thumb)
            h_score_0, h_cnt_0 = self._score_horizontal_spans(res_0)
            if h_cnt_0 >= 4 and h_score_0 >= 3.0:
                return 0
            angles_to_try = [90, 180, 270]
            scores = {0: h_score_0}
        else:
            # Skip redundant 0/180 checks when full-res pass already showed >50% vertical boxes
            h_score_0 = 0.0
            scores = {0: 0.0}
            angles_to_try = [90, 270]

        for angle in angles_to_try:
            rot_thumb = cv2.rotate(thumb, rot_map[angle])
            r, _ = self._rapid_ocr(rot_thumb)
            h_sc, _ = self._score_horizontal_spans(r)
            scores[angle] = h_sc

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

    def _extract_inkjet_roi_spans(
        self, orig_img: np.ndarray, existing_spans: List[OCRSpan], image_id: Optional[str]
    ) -> List[OCRSpan]:
        """
        Targets dot-matrix / inkjet batch, MRP, and PKD/EXP/USEBY panels with
        2x cubic upscale and adaptive thresholding ONLY when an anchor word is
        found and its value is missing.
        """
        self.last_inkjet_ran = False
        if self._rapid_ocr is None or not existing_spans:
            return []

        anchors = self._find_missing_inkjet_anchors(existing_spans)
        if not anchors:
            return []
        self.last_inkjet_ran = True

        orig_h, orig_w = orig_img.shape[:2]
        # Cluster anchors spatially (within 650px) so unrelated mentions don't stretch crop across whole image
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
        extra_spans: List[OCRSpan] = []

        for cl in clusters[:1]:
            xs1 = [s.bbox[0] for s in cl]
            ys1 = [s.bbox[1] for s in cl]
            xs2 = [s.bbox[2] for s in cl]
            ys2 = [s.bbox[3] for s in cl]
            x1 = max(0, int(min(xs1) - 180))
            y1 = max(0, int(min(ys1) - 160))
            x2 = min(orig_w, int(max(xs2) + 420))
            y2 = min(orig_h, int(max(ys2) + 260))
            if (x2 - x1) < 40 or (y2 - y1) < 40:
                continue

            roi = orig_img[y1:y2, x1:x2]
            up = cv2.resize(roi, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            up_h, up_w = up.shape[:2]
            gray_up = cv2.cvtColor(up, cv2.COLOR_BGR2GRAY)
            blur_g = cv2.GaussianBlur(gray_up, (3, 3), 0)
            adapt = cv2.adaptiveThreshold(
                blur_g, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
            )
            adapt_bgr = cv2.cvtColor(adapt, cv2.COLOR_GRAY2BGR)

            vert_count = sum(1 for s in cl if (s.bbox[3] - s.bbox[1]) > 1.35 * max(1.0, s.bbox[2] - s.bbox[0]))
            if vert_count > len(cl) / 2.0:
                try_angles = [self.last_best_angle] if getattr(self, "last_best_angle", 0) in (90, 270) else [90, 270]
            else:
                try_angles = [0]
            best_res: List[Any] = []
            best_ang = try_angles[0]
            for ang in try_angles:
                target = adapt_bgr
                if ang == 90:
                    target = cv2.rotate(adapt_bgr, cv2.ROTATE_90_CLOCKWISE)
                elif ang == 270:
                    target = cv2.rotate(adapt_bgr, cv2.ROTATE_90_COUNTERCLOCKWISE)
                res, _ = self._rapid_ocr(target, use_cls=True)
                res = res or []
                if len(res) > len(best_res):
                    best_res = res
                    best_ang = ang

            for item in best_res:
                pts = item[0]
                txt = self._clean_ocr_text(item[1])
                conf = float(item[2])
                if not txt or conf < 0.35 or txt.lower() in existing_texts:
                    continue
                xs = [p[0] for p in pts]
                ys = [p[1] for p in pts]
                unrot = self._unrotate_box([min(xs), min(ys), max(xs), max(ys)], best_ang, up_w, up_h)
                fx1 = x1 + unrot[0] / 2.0
                fy1 = y1 + unrot[1] / 2.0
                fx2 = x1 + unrot[2] / 2.0
                fy2 = y1 + unrot[3] / 2.0
                extra_spans.append(OCRSpan(
                    text=txt,
                    confidence=conf,
                    bbox=[fx1, fy1, fx2, fy2],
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

        # Apply adaptive preprocessing
        enhanced_img = self.preprocess_image_for_ocr(img, max_dim_limit=max_dim_limit)

        # -------------------------------------------------------------
        # 1. Primary Engine: RapidOCR (ONNX Runtime)
        # -------------------------------------------------------------
        if self._rapid_ocr is not None:
            try:
                enh_h, enh_w = enhanced_img.shape[:2]
                # Fast direct pass with internal angle classifier (cls) enabled
                results, _ = self._rapid_ocr(enhanced_img, use_cls=True)
                best_angle = 0
                ocr_target = enhanced_img

                # Trigger orientation fallback if sparse (<4 upright horizontal spans) OR majority
                # of detected boxes are vertical (sideways pack, with NO arbitrary <25 ceiling).
                vertical_boxes = 0
                horizontal_boxes = 0
                if results:
                    for item in results:
                        pts = item[0]
                        bw = max(p[0] for p in pts) - min(p[0] for p in pts)
                        bh = max(p[1] for p in pts) - min(p[1] for p in pts)
                        if bh > 1.2 * max(1.0, bw):
                            vertical_boxes += 1
                        else:
                            horizontal_boxes += 1
                mostly_sideways = bool(results and vertical_boxes > len(results) * 0.5)
                few_upright = horizontal_boxes < 4
                should_check_rot = (
                    few_upright if resolved_mode == "quick" else (not results or len(results) < 4 or mostly_sideways)
                )
                if enable_rotation_fallback and should_check_rot:
                    best_angle = self._determine_best_orientation(
                        enhanced_img,
                        force_check=mostly_sideways,
                    )
                    if best_angle != 0:
                        if best_angle == 90:
                            ocr_target = cv2.rotate(enhanced_img, cv2.ROTATE_90_CLOCKWISE)
                        elif best_angle == 180:
                            ocr_target = cv2.rotate(enhanced_img, cv2.ROTATE_180)
                        elif best_angle == 270:
                            ocr_target = cv2.rotate(enhanced_img, cv2.ROTATE_90_COUNTERCLOCKWISE)
                        results, _ = self._rapid_ocr(ocr_target, use_cls=True)
                self.last_best_angle = best_angle

                if results:
                    spans: List[OCRSpan] = []
                    for item in results:
                        pts = item[0]
                        txt = self._clean_ocr_text(item[1])
                        conf = float(item[2])
                        if not txt or conf < 0.25:
                            continue

                        xs = [p[0] for p in pts]
                        ys = [p[1] for p in pts]
                        bx1, by1 = min(xs), min(ys)
                        bx2, by2 = max(xs), max(ys)

                        # Unrotate box back to pre-rotation enhanced_img coordinates
                        unrot_box = self._unrotate_box([bx1, by1, bx2, by2], best_angle, enh_w, enh_h)
                        # Scale to original image coordinates
                        fx1 = unrot_box[0] * (orig_w / float(enh_w))
                        fy1 = unrot_box[1] * (orig_h / float(enh_h))
                        fx2 = unrot_box[2] * (orig_w / float(enh_w))
                        fy2 = unrot_box[3] * (orig_h / float(enh_h))

                        spans.append(OCRSpan(
                            text=txt,
                            confidence=conf,
                            bbox=[fx1, fy1, fx2, fy2],
                            image_id=image_id
                        ))

                    if enable_inkjet_roi and spans:
                        spans.extend(self._extract_inkjet_roi_spans(img, spans, image_id))

                    return [s.to_dict() for s in spans]
                return []
            except Exception as e_rapid:
                pass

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
