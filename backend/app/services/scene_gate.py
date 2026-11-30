import os
import cv2
import numpy as np
from typing import Dict, Any, List, Optional, Tuple

class SceneGate:
    """
    Intelligent Pre-Inspection Scene Gate.
    Ensures that defect detection or OCR is only run when an inspectable,
    non-human product is properly positioned in frame.
    
    States:
      - NO_PRODUCT: Face, hands, empty desk, plain wall, or person dominates frame.
      - POOR_QUALITY: Object present but blurred, glary, or improperly exposed.
      - READY: Inspectable product ROI detected with acceptable image quality.
    """

    def __init__(self, models_dir: Optional[str] = None):
        if models_dir is None:
            models_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models_cv")
        self.models_dir = models_dir
        self.yunet_path = os.path.join(models_dir, "face_detection_yunet.onnx")
        self.haar_path = os.path.join(models_dir, "haarcascade_frontalface_default.xml")
        self.yolo_path = os.path.join(models_dir, "yolov8n.onnx")

        self._yunet_detector = None
        self._haar_detector = None
        self._yolo_session = None
        self._frame_count = 0
        self._last_result = None
        self._init_detectors()

    def _init_detectors(self):
        # 1. Face Detector: Try YuNet ONNX first
        if os.path.exists(self.yunet_path) and hasattr(cv2, "FaceDetectorYN"):
            try:
                self._yunet_detector = cv2.FaceDetectorYN.create(
                    self.yunet_path, "", (320, 320), score_threshold=0.6, nms_threshold=0.3
                )
            except Exception:
                self._yunet_detector = None

        # 2. Face Detector fallback: Haar Cascade
        if os.path.exists(self.haar_path):
            try:
                self._haar_detector = cv2.CascadeClassifier(self.haar_path)
            except Exception:
                self._haar_detector = None

        # 3. Object Detector: YOLOv8n ONNX via onnxruntime
        if os.path.exists(self.yolo_path):
            try:
                import onnxruntime as ort
                sess_opts = ort.SessionOptions()
                sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                sess_opts.intra_op_num_threads = min(2, os.cpu_count() or 1)
                self._yolo_session = ort.InferenceSession(
                    self.yolo_path, sess_opts, providers=["CPUExecutionProvider"]
                )
            except Exception:
                self._yolo_session = None

    def detect_faces(self, img: np.ndarray) -> List[List[int]]:
        """Returns list of face bboxes [x, y, w, h]."""
        h, w = img.shape[:2]
        faces = []

        if self._yunet_detector is not None:
            try:
                self._yunet_detector.setInputSize((w, h))
                _, detected = self._yunet_detector.detect(img)
                if detected is not None:
                    for det in detected:
                        box = [int(v) for v in det[:4]]
                        faces.append(box)
                    return faces
            except Exception:
                pass

        if self._haar_detector is not None and not self._haar_detector.empty():
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            detected = self._haar_detector.detectMultiScale(
                gray, scaleFactor=1.15, minNeighbors=4, minSize=(40, 40)
            )
            for (x, y, fw, fh) in detected:
                faces.append([int(x), int(y), int(fw), int(fh)])

        return faces

    def compute_skin_mask(self, img: np.ndarray) -> np.ndarray:
        """
        Computes robust skin mask using YCrCb and HSV color spaces,
        while filtering out high-edge printed packaging textures and graphics.
        """
        h, w = img.shape[:2]
        ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
        # Strict human skin bounds in YCrCb:
        # Cr in [135, 175], Cb in [85, 130], and Cr > Cb + 10
        y = ycrcb[:, :, 0]
        cr = ycrcb[:, :, 1]
        cb = ycrcb[:, :, 2]
        skin_ycrcb = (cr >= 135) & (cr <= 175) & (cb >= 85) & (cb <= 130) & (cr > cb + 10)

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        mask_hsv1 = cv2.inRange(hsv, np.array([0, 25, 50]), np.array([25, 200, 255]))
        mask_hsv2 = cv2.inRange(hsv, np.array([170, 25, 50]), np.array([180, 200, 255]))
        skin_hsv = cv2.bitwise_or(mask_hsv1, mask_hsv2) > 0

        raw_skin = (skin_ycrcb & skin_hsv).astype(np.uint8) * 255

        # Filter out regions with high text/graphics/edge density (printed cardboard/plastic packaging)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 40, 120)
        dilated_edges = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)))
        skin_no_edges = cv2.bitwise_and(raw_skin, cv2.bitwise_not(dilated_edges))

        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        skin_mask = cv2.morphologyEx(skin_no_edges, cv2.MORPH_OPEN, k)
        skin_mask = cv2.morphologyEx(skin_mask, cv2.MORPH_CLOSE, k)
        return skin_mask

    def detect_objects_yolo(self, img: np.ndarray) -> Dict[str, Any]:
        """Runs YOLOv8n ONNX to detect persons vs product-like objects."""
        if self._yolo_session is None:
            return {"has_yolo": False, "objects": [], "persons": []}

        h0, w0 = img.shape[:2]
        # Letterbox to 640x640
        scale = min(640.0 / w0, 640.0 / h0)
        nw, nh = int(round(w0 * scale)), int(round(h0 * scale))
        resized = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_LINEAR)
        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        pad_x = (640 - nw) // 2
        pad_y = (640 - nh) // 2
        canvas[pad_y:pad_y + nh, pad_x:pad_x + nw] = resized

        blob = canvas.transpose(2, 0, 1).astype(np.float32) / 255.0
        blob = np.expand_dims(blob, axis=0)

        input_name = self._yolo_session.get_inputs()[0].name
        outs = self._yolo_session.run(None, {input_name: blob})[0]  # shape: (1, 84, 8400)
        # outs[0] is (84, 8400) -> transpose to (8400, 84)
        preds = outs[0].transpose(1, 0)

        boxes = preds[:, :4]
        class_scores = preds[:, 4:]
        max_scores = np.max(class_scores, axis=1)
        class_ids = np.argmax(class_scores, axis=1)

        conf_mask = max_scores >= 0.30
        boxes = boxes[conf_mask]
        scores = max_scores[conf_mask]
        cids = class_ids[conf_mask]

        if len(boxes) == 0:
            return {"has_yolo": True, "objects": [], "persons": []}

        # Convert cx, cy, w, h in 640 canvas to x1, y1, x2, y2 in original image
        inv_scale = 1.0 / scale
        x1 = (boxes[:, 0] - boxes[:, 2] / 2.0 - pad_x) * inv_scale
        y1 = (boxes[:, 1] - boxes[:, 3] / 2.0 - pad_y) * inv_scale
        x2 = (boxes[:, 0] + boxes[:, 2] / 2.0 - pad_x) * inv_scale
        y2 = (boxes[:, 1] + boxes[:, 3] / 2.0 - pad_y) * inv_scale

        x1 = np.clip(x1, 0, w0)
        y1 = np.clip(y1, 0, h0)
        x2 = np.clip(x2, 0, w0)
        y2 = np.clip(y2, 0, h0)

        # OpenCV NMS
        rects = [[int(x1[i]), int(y1[i]), int(x2[i] - x1[i]), int(y2[i] - y1[i])] for i in range(len(boxes))]
        indices = cv2.dnn.NMSBoxes(rects, [float(s) for s in scores], 0.30, 0.45)

        objects = []
        persons = []
        # COCO product-relevant classes: 39: bottle, 40: wine glass, 41: cup, 42-45: utensils,
        # 46-55: food items, 63-67: electronics/phone, 73: book, 74: clock, 75: vase, 76: scissors, 24: backpack, 26: handbag, 28: suitcase
        product_classes = {
            24, 26, 28, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55,
            63, 64, 65, 66, 67, 73, 74, 75, 76, 77, 79
        }

        if len(indices) > 0:
            for idx in indices.flatten():
                box = [int(x1[idx]), int(y1[idx]), int(x2[idx]), int(y2[idx])]
                cid = int(cids[idx])
                conf = float(scores[idx])
                area = (box[2] - box[0]) * (box[3] - box[1])
                if cid == 0:  # person
                    persons.append({"box": box, "conf": conf, "area": area})
                elif cid in product_classes:
                    objects.append({"box": box, "cid": cid, "conf": conf, "area": area})

        return {"has_yolo": True, "objects": objects, "persons": persons}

    def segment_salient_package(self, img: np.ndarray) -> Tuple[Optional[List[int]], Optional[np.ndarray], float]:
        """
        Segments a candidate packaging or product contour based on edge density,
        contrast against background, and saliency.
        Returns: (bbox, binary_mask, object_coverage_ratio)
        """
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        frame_area = float(h * w)

        # Check frame variance (blank canvas or flat wall check)
        std_dev = float(np.std(gray))
        # Edge detection
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 40, 120)
        edge_density = float(np.count_nonzero(edges)) / frame_area
        if std_dev < 12.0 and edge_density < 0.0003:
            # Completely solid / blank / unilluminated or flat empty wall
            return None, None, 0.0

        # Border color difference
        border = np.concatenate([img[:15, :].reshape(-1, 3), img[-15:, :].reshape(-1, 3),
                                 img[:, :15].reshape(-1, 3), img[:, -15:].reshape(-1, 3)])
        bg_color = np.median(border, axis=0)
        diff = np.linalg.norm(img.astype(np.float32) - bg_color, axis=2)
        diff_mask = (diff > 25.0).astype(np.uint8) * 255

        # Combine diff_mask and edge dilation
        k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (11, 11))
        closed_edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, k_close)
        candidate = cv2.bitwise_or(diff_mask, closed_edges)
        candidate = cv2.morphologyEx(candidate, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))

        contours, _ = cv2.findContours(candidate, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            # If high-contrast product graphics fill the frame, treat as full-frame product ROI
            if edge_density >= 0.003 and std_dev >= 25.0:
                mask = np.full((h, w), 255, dtype=np.uint8)
                return [0, 0, w, h], mask, 1.0
            return None, None, 0.0

        # Filter contours by size (min 6% of frame, max 96% of frame)
        valid_contours = []
        for c in contours:
            area = cv2.contourArea(c)
            ratio = area / frame_area
            if 0.06 <= ratio <= 0.96:
                bx, by, bw, bh = cv2.boundingRect(c)
                w_ratio = bw / float(w)
                h_ratio = bh / float(h)
                # Discard horizontal background shelf / horizon bars spanning wide across frame
                if w_ratio >= 0.88 and h_ratio <= 0.65:
                    continue
                valid_contours.append((c, area, ratio))

        if not valid_contours:
            # Clean close-up, cropped product, or surface sample occupying the frame
            edge_density = float(np.count_nonzero(edges)) / frame_area
            if edge_density >= 0.0005:
                mask = np.full((h, w), 255, dtype=np.uint8)
                return [0, 0, w, h], mask, 1.0
            return None, None, 0.0

        best_c, best_area, best_ratio = max(valid_contours, key=lambda x: x[1])
        bx, by, bw, bh = cv2.boundingRect(best_c)
        mask = np.zeros((h, w), dtype=np.uint8)
        cv2.drawContours(mask, [best_c], -1, 255, -1)

        return [bx, by, bx + bw, by + bh], mask, best_ratio

    def evaluate(
        self,
        img: np.ndarray,
        is_live: bool = False,
        cache_interval: int = 3,
        enrolled_only: bool = False,
        active_product_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Executes complete Scene Gate logic:
        1. Featureless canvas / background check (reject empty wall, blank sheet, plain desk)
        2. Face check (reject if foreground human face dominates or overlaps product)
        3. Person domination check (reject if person dominates without a product)
        4. Product presence & segmentation (YOLO + Salient package contour)
        5. Quality check on product ROI (blur, glare, exposure)
        """
        h, w = img.shape[:2]
        frame_area = float(h * w)

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        std_dev = float(np.std(gray))
        edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 40, 120)
        edge_density = float(np.count_nonzero(edges)) / frame_area

        # 1. Featureless Canvas / Empty Background Check (super fast 0.2ms check)
        # Rejects blank paper, plain wall, bare skin patch, empty desk immediately
        if std_dev < 12.0 and edge_density < 0.0003:
            res = {
                "status": "NO_PRODUCT",
                "reason": "NO_OBJECT_IN_FRAME",
                "message": "No product object detected in frame (blank or featureless surface).",
                "product_roi": None,
                "has_product_mask": False,
                "metrics": {"std_dev": round(std_dev, 2), "edge_density": round(edge_density, 5)}
            }
            self._last_result = res
            return res

        # In live mode with caching: reuse previous YOLO/YuNet detection for intermediate frames
        if is_live and cache_interval > 1 and self._last_result is not None:
            self._frame_count += 1
            if self._frame_count % cache_interval != 0 and self._last_result.get("status") != "NO_PRODUCT":
                cached = dict(self._last_result)
                cached["cached"] = True
                cached["frame_count"] = self._frame_count
                return cached

        # 2. Face Detection Gate
        self.last_product_mask = None
        faces = self.detect_faces(img)
        prominent_face = any((f[2] * f[3]) / frame_area >= 0.08 for f in faces)
        if prominent_face:
            return {
                "status": "NO_PRODUCT",
                "reason": "FACE_DETECTED",
                "message": "Human face dominates camera view. Please hold only the packaged product in view.",
                "product_roi": None,
                "has_product_mask": False,
                "metrics": {"face_count": len(faces)}
            }

        # 3. Object Detection (YOLO + Salient package segmentation)
        yolo_res = self.detect_objects_yolo(img)
        yolo_objects = yolo_res.get("objects", [])
        persons = yolo_res.get("persons", [])
        salient_box, salient_mask, salient_ratio = self.segment_salient_package(img)

        # Has salient product packaging features
        has_salient_product = (salient_box is not None and std_dev >= 25.0 and edge_density >= 0.003)

        # If a person dominates > 50% of frame and NO product-like object was detected
        if persons and not yolo_objects and not has_salient_product:
            person_area = max(p["area"] for p in persons)
            if person_area > 0.50 * frame_area and edge_density < 0.004:
                return {
                    "status": "NO_PRODUCT",
                    "reason": "PERSON_DOMINATES_FRAME",
                    "message": "Person detected in frame without a clear product package.",
                    "product_roi": None,
                    "has_product_mask": False,
                    "metrics": {"person_area_ratio": round(person_area / frame_area, 3)}
                }

        # Check for bookshelf / background shelf with no central foreground product
        # A shelf pattern has horizontal shelf lines spanning across the frame width without YOLO product
        if not yolo_objects and salient_box is not None:
            sbx1, sby1, sbx2, sby2 = salient_box
            sw = sbx2 - sbx1
            if sw >= 0.90 * w and sby2 >= 0.90 * h and edge_density < 0.025:
                lines = cv2.HoughLinesP(edges, 1, np.pi/180, 80, minLineLength=int(0.4 * w), maxLineGap=15)
                if lines is not None:
                    def _is_horiz(line):
                        pts = line.ravel()
                        return len(pts) >= 4 and abs(pts[1] - pts[3]) <= 10 and abs(pts[0] - pts[2]) >= 0.5 * w
                    if any(_is_horiz(l) for l in lines):
                        return {
                            "status": "NO_PRODUCT",
                            "reason": "NO_OBJECT_IN_FRAME",
                            "message": "Background shelf or surface detected without a foreground product.",
                            "product_roi": None,
                            "has_product_mask": False,
                            "metrics": {"shelf_detected": True}
                        }

        # Select best product ROI: prefer the largest product-like contour or YOLO detection near hands/center
        skin_mask = self.compute_skin_mask(img)
        has_skin = np.count_nonzero(skin_mask) > 0.005 * frame_area

        candidates = []
        # 1. Valid YOLO product objects (filter spurious border clips)
        for o in yolo_objects:
            box = o["box"]
            area = o["area"]
            ratio = area / frame_area
            is_spurious_edge = (ratio < 0.08) and (box[0] <= 10 or box[1] <= 10 or box[2] >= w - 10 or box[3] >= h - 10)
            if not is_spurious_edge and 0.05 <= ratio <= 0.95:
                candidates.append(("yolo", box, ratio, o.get("conf", 0.8)))

        # 2. Package / text contour candidates
        dil = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_RECT, (17, 17)))
        cnts, _ = cv2.findContours(dil, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            area = cv2.contourArea(c)
            ratio = area / frame_area
            if 0.06 <= ratio <= 0.95:
                bx, by, bw, bh = cv2.boundingRect(c)
                candidates.append(("contour", [bx, by, bx + bw, by + bh], ratio, 0.75))

        if candidates:
            scored = []
            for src, box, ratio, conf in candidates:
                bx1, by1, bx2, by2 = box
                bw, bh = bx2 - bx1, by2 - by1
                cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
                roi_edges = edges[by1:by2, bx1:bx2]
                ed = float(np.count_nonzero(roi_edges)) / max(1, bw * bh)
                dist_center = np.hypot((cx - w / 2.0) / (w / 2.0), (cy - h / 2.0) / (h / 2.0))
                centrality = max(0.0, 1.0 - 0.5 * dist_center)

                hand_prox = 0.0
                if has_skin:
                    b_mask = np.zeros((h, w), dtype=np.uint8)
                    cv2.rectangle(b_mask, (max(0, bx1 - 25), max(0, by1 - 25)), (min(w, bx2 + 25), min(h, by2 + 25)), 255, 35)
                    overlap = np.count_nonzero(cv2.bitwise_and(b_mask, skin_mask))
                    hand_prox = min(1.0, overlap / 8000.0)

                score = (ratio * 1.5) + (ed * 40.0) + (hand_prox * 2.0) + (centrality * 0.5)
                if src == "yolo" and ratio >= 0.15:
                    score += 0.5
                scored.append((score, box))

            scored.sort(reverse=True, key=lambda x: x[0])
            final_roi = scored[0][1]
            rx1, ry1, rx2, ry2 = final_roi
            final_mask = np.zeros((h, w), dtype=np.uint8)
            final_mask[ry1:ry2, rx1:rx2] = 255
        elif salient_box is not None:
            final_roi = salient_box
            final_mask = salient_mask
        elif edge_density >= 0.0005:
            final_roi = [0, 0, w, h]
            final_mask = np.full((h, w), 255, dtype=np.uint8)
        else:
            res = {
                "status": "NO_PRODUCT",
                "reason": "NO_OBJECT_IN_FRAME",
                "message": "No inspectable packaged product found. Align the product inside the frame.",
                "product_roi": None,
                "has_product_mask": False,
                "metrics": {"std_dev": round(std_dev, 2), "edge_density": round(edge_density, 5)}
            }
            self._last_result = res
            return res

        # Enrolled product only mode: strictly require similarity to enrolled product
        if enrolled_only:
            from app.services.patchcore_anomaly_service import patchcore_service
            pid = active_product_id or patchcore_service.active_product_id
            if not pid or patchcore_service.memory_bank is None:
                res = {
                    "status": "NO_PRODUCT",
                    "reason": "NO_ENROLLED_PRODUCT_ACTIVE",
                    "message": "Enrolled-only mode is active, but no enrolled product is selected.",
                    "product_roi": None,
                    "has_product_mask": False,
                    "metrics": {}
                }
                self._last_result = res
                return res
            rx1, ry1, rx2, ry2 = final_roi
            roi_bgr = img[ry1:ry2, rx1:rx2]
            if roi_bgr.size > 0:
                pred = patchcore_service.predict(roi_bgr)
                if pred.get("is_anomaly", False) or pred.get("anomaly_score", 0.0) >= patchcore_service.threshold:
                    res = {
                        "status": "NO_PRODUCT",
                        "reason": "NOT_ENROLLED_PRODUCT",
                        "message": f"Detected object does not match enrolled product '{pid}'.",
                        "product_roi": None,
                        "has_product_mask": False,
                        "metrics": {"anomaly_score": pred.get("anomaly_score"), "threshold": patchcore_service.threshold}
                    }
                    self._last_result = res
                    return res

        # Check if any foreground face (>= 5% of frame) overlaps the product ROI by >= 25%
        x1, y1, x2, y2 = final_roi
        roi_area = max(1, (x2 - x1) * (y2 - y1))
        for fx, fy, fw, fh in faces:
            face_area = float(fw * fh)
            if face_area < 0.05 * frame_area:
                # Distant background shopper or tiny package icon
                continue
            ix1, iy1 = max(x1, fx), max(y1, fy)
            ix2, iy2 = min(x2, fx + fw), min(y2, fy + fh)
            if ix2 > ix1 and iy2 > iy1:
                overlap_area = (ix2 - ix1) * (iy2 - iy1)
                if overlap_area / face_area >= 0.25:
                    return {
                        "status": "NO_PRODUCT",
                        "reason": "FACE_DETECTED",
                        "message": "Human face overlaps product inspection area.",
                        "product_roi": None,
                        "has_product_mask": False,
                        "metrics": {"face_overlap": round(overlap_area / face_area, 3)}
                    }

        self.last_product_mask = final_mask

        # 4. Quality Gate on Product ROI (Blur, Glare, Exposure)
        roi_gray = gray[y1:y2, x1:x2]
        if roi_gray.size == 0:
            roi_gray = gray

        laplacian_var = float(cv2.Laplacian(roi_gray, cv2.CV_64F).var())
        mean_brightness = float(np.mean(roi_gray))
        glare_ratio = float(np.count_nonzero(roi_gray >= 250)) / max(1, roi_gray.size)

        metrics = {
            "roi": final_roi,
            "sharpness": round(laplacian_var, 1),
            "brightness": round(mean_brightness, 1),
            "glare_ratio": round(glare_ratio, 4),
            "edge_density": round(edge_density, 4),
        }

        # Quality evaluation
        if laplacian_var < 35.0:
            return {
                "status": "POOR_QUALITY",
                "reason": "BLUR_DETECTED",
                "message": "Image is blurry. Hold steady or adjust camera focus.",
                "product_roi": final_roi,
                "has_product_mask": True,
                "metrics": metrics
            }

        if glare_ratio > 0.12:
            return {
                "status": "POOR_QUALITY",
                "reason": "GLARE_DETECTED",
                "message": "Excessive glare on packaging. Tilt product slightly away from direct light.",
                "product_roi": final_roi,
                "has_product_mask": True,
                "metrics": metrics
            }

        if mean_brightness < 30.0:
            return {
                "status": "POOR_QUALITY",
                "reason": "UNDEREXPOSED",
                "message": "Lighting is too dark. Increase ambient lighting.",
                "product_roi": final_roi,
                "has_product_mask": True,
                "metrics": metrics
            }

        if mean_brightness > 235.0:
            return {
                "status": "POOR_QUALITY",
                "reason": "OVEREXPOSED",
                "message": "Image is washed out. Reduce lighting or move back.",
                "product_roi": final_roi,
                "has_product_mask": True,
                "metrics": metrics
            }

        res = {
            "status": "READY",
            "reason": "PRODUCT_ALIGNED_AND_CLEAR",
            "message": "Product ROI detected and clear for inspection.",
            "product_roi": final_roi,
            "has_product_mask": True,
            "metrics": metrics
        }
        self._last_result = res
        return res


scene_gate = SceneGate()
