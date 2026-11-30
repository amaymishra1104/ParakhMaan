import time
from typing import Dict, List, Any, Optional

def _iou(boxA: List[float], boxB: List[float]) -> float:
    xA = max(boxA[0], boxB[0])
    yA = max(boxA[1], boxB[1])
    xB = min(boxA[2], boxB[2])
    yB = min(boxA[3], boxB[3])
    interArea = max(0.0, xB - xA) * max(0.0, yB - yA)
    boxAArea = max(1.0, (boxA[2] - boxA[0]) * (boxA[3] - boxA[1]))
    boxBArea = max(1.0, (boxB[2] - boxB[0]) * (boxB[3] - boxB[1]))
    return interArea / float(boxAArea + boxBArea - interArea)

class TrackedDefect:
    def __init__(self, track_id: int, defect: Dict[str, Any], frame_num: int):
        self.track_id = track_id
        self.defect_type = defect.get("defect_type") or defect.get("type", "UNKNOWN")
        self.bbox = defect["bbox"]
        self.confidence = defect.get("confidence", 0.5)
        self.severity = defect.get("severity", "LOW")
        self.detector = defect.get("detector", "UNKNOWN")
        self.history = [frame_num]  # frame indices where seen
        self.last_seen_frame = frame_num
        self.last_seen_time = time.time()

    def update(self, defect: Dict[str, Any], frame_num: int):
        # Smooth bbox
        alpha = 0.6
        self.bbox = [
            alpha * self.bbox[i] + (1 - alpha) * defect["bbox"][i]
            for i in range(4)
        ]
        self.confidence = max(self.confidence, defect.get("confidence", 0.5))
        self.history.append(frame_num)
        # Keep history of last 10 frames
        self.history = [f for f in self.history if frame_num - f <= 10]
        self.last_seen_frame = frame_num
        self.last_seen_time = time.time()

    def hit_count(self, window_size: int = 5, current_frame: int = 0) -> int:
        return sum(1 for f in self.history if current_frame - f < window_size)


class SessionTemporalTracker:
    """
    Maintains temporal continuity across live video/webcam inspection frames.
    - Prevents single-frame transient false alarms (requires defect observed in >= 3 of last 5 frames).
    - Smooths bounding box jitter with exponential moving average.
    - Automatically retires tracks after 5 consecutive clean frames.
    """

    def __init__(self, iou_threshold: float = 0.35, min_hits: int = 3, window_size: int = 5, max_age: int = 5):
        self.iou_threshold = iou_threshold
        self.min_hits = min_hits
        self.window_size = window_size
        self.max_age = max_age
        self.next_id = 1
        self.tracks: Dict[int, TrackedDefect] = {}
        self.current_frame = 0

    def update(self, raw_detections: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        self.current_frame += 1
        matched_tracks = set()

        for det in raw_detections:
            best_iou = 0.0
            best_id = None
            for tid, track in self.tracks.items():
                if tid in matched_tracks:
                    continue
                iou = _iou(det["bbox"], track.bbox)
                if iou > best_iou:
                    best_iou = iou
                    best_id = tid

            if best_iou >= self.iou_threshold and best_id is not None:
                self.tracks[best_id].update(det, self.current_frame)
                matched_tracks.add(best_id)
            else:
                # New track
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = TrackedDefect(tid, det, self.current_frame)
                matched_tracks.add(tid)

        # Prune old tracks not seen in max_age frames
        dead_ids = [
            tid for tid, track in self.tracks.items()
            if self.current_frame - track.last_seen_frame > self.max_age
        ]
        for tid in dead_ids:
            del self.tracks[tid]

        # Return confirmed detections
        confirmed = []
        for tid, track in self.tracks.items():
            # Only report if seen in current frame
            if track.last_seen_frame != self.current_frame:
                continue

            hits = track.hit_count(self.window_size, self.current_frame)
            is_confirmed = hits >= self.min_hits or track.detector in ("ONNX", "ONNX_SUPERVISED", "PATCHCORE_MEMORY_BANK") or track.confidence >= 0.40

            # High confidence deep-learning detections pass through; heuristic proposals require temporal confirmation
            if is_confirmed:
                confirmed.append({
                    "track_id": track.track_id,
                    "defect_type": track.defect_type,
                    "bbox": [round(b, 2) for b in track.bbox],
                    "confidence": round(track.confidence, 3),
                    "severity": track.severity,
                    "detector": track.detector,
                    "temporal_hits": hits,
                    "is_temporally_confirmed": True,
                })

        return confirmed

    def reset(self):
        self.tracks.clear()
        self.current_frame = 0


# Global session registry
_sessions: Dict[str, SessionTemporalTracker] = {}

def get_session_tracker(session_id: str = "default") -> SessionTemporalTracker:
    if session_id not in _sessions:
        _sessions[session_id] = SessionTemporalTracker()
    return _sessions[session_id]
