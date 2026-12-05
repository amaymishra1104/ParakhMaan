"""Per-photo Legal Metrology OCR evaluator with Wilson 95% confidence intervals.

Strict Rules:
  - Evaluates strictly PER PHOTO (no multi-view product grouping).
  - Counts a photo only when its ground-truth rows have verification_status=VERIFIED.
  - On each verified photo:
      * A field enters the recall denominator ONLY if marked visible+readable.
      * A match on a visible+readable field counts as TP.
      * A wrong value on a visible+readable field counts as BOTH FP and FN.
      * A missed visible+readable field counts as FN.
      * Any extracted value on a photo where that field is NOT marked visible+readable counts as FP.
  - Reports per-field and overall micro-averaged precision and recall with Wilson 95% CIs,
    plus exact photo and field counts behind every metric.
  - Final-test guard: refuses --split test without --run-final-test-once, blocks if any
    TUNED/SEEN photo is in test, and returns INCONCLUSIVE unless >= 40 verified test photos
    AND >= 60 verified visible+readable fields exist.
"""

import argparse
import csv
import json
import math
import os
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)
REPO_ROOT = os.path.dirname(BACKEND_DIR)
sys.path.insert(0, BACKEND_DIR)

from app.services.image_io import load_image_bgr
from app.services.inspection_pipeline import run_image_ocr_pipeline

EVAL_FIELDS = [
    "mrp",
    "net_quantity",
    "manufacturing_date",
    "expiry_date",
    "manufacturer",
    "consumer_care",
    "fssai_license",
]


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """Compute proportion and 95% Wilson score confidence interval (lo, hi)."""
    if total <= 0:
        return None, None, None
    p = float(successes) / float(total)
    z2 = z * z
    denom = 1.0 + z2 / float(total)
    center = (p + z2 / (2.0 * float(total))) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * float(total))) / float(total))) / denom
    lo = max(0.0, center - half)
    hi = min(1.0, center + half)
    return round(p, 4), round(lo, 4), round(hi, 4)


STRICT_MATCHING_RULES: Dict[str, str] = {
    "normalization": "Case-folding; ignore spaces, dashes, and punctuation; strip currency symbols (₹, Rs., Rs, INR, $).",
    "alternatives": "Split on ' / ' and '/' followed by whitespace; never split a slash between two digits or inside an email or URL; matches if ANY alternative matches.",
    "mrp": "Numeric equal within < 0.01.",
    "net_quantity": "Numeric equal within < 0.01 AND normalized unit equality (g/kg -> g, ml/l -> ml, nos/n/pc/pcs/count/units/number -> count); numeric-only when GT has no unit; any alternative may match.",
    "fssai_license": "Digits-only exact equality.",
    "manufacturing_date_and_expiry_date": "Normalize to day/month/year (month names -> 1..12, 2-digit year -> 20yy, any separator); every part present in GT must equal extracted part; relative duration matches iff same number & unit; NO token-overlap fallback.",
    "manufacturer": "Remove generic words (pvt, ltd, private, limited, india, indian, food, foods, company, co, corp, industries, llp, inc, the, and, of, by, manufactured, marketed, packed, mfg, unit, plot, road, no, near) and 6-digit PIN codes; require recall >= 0.6 over remaining distinctive tokens with >= 1 distinctive token.",
    "consumer_care": "Phone digits exact equality (>= 7 digits ignoring spaces/dashes/punctuation, +91, and a leading 0), or email exact equality, or website host exact equality; any alternative may match.",
    "unscoreable": "Labels with no usable tokens are never auto-matched and are counted separately in the unscoreable tally.",
}

LENIENT_MATCHING_RULES: Dict[str, str] = {
    "description": "Original evaluator rules (secondary comparison, unchanged): numeric < 0.01 for MRP/qty, digits-only substring for FSSAI, date tokens or general fallback >= 0.45 token recall (including auto-True on empty expected tokens).",
}

MATCHING_RULES: Dict[str, Any] = {
    "primary_mode": "STRICT",
    "secondary_mode": "LENIENT",
    "strict": STRICT_MATCHING_RULES,
    "lenient": LENIENT_MATCHING_RULES,
}

_CURRENCY_RE = re.compile(r"(?:₹|\$|rs\.?|inr)", re.IGNORECASE)
_EMAIL_OR_URL_SPAN_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})"
)
_EMAIL_RE = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)
_HOST_RE = re.compile(r"(?:https?://)?(?:www\.)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)", re.IGNORECASE)
_PHONE_CHUNK_RE = re.compile(r"\+?\d[\d\s\-().]{5,}\d")
_REL_DATE_RE = re.compile(
    r"(\d+)\s*(day|days|week|weeks|month|months|year|years|yr|yrs)\b",
    re.IGNORECASE,
)

_MFR_GENERIC_WORDS = {
    "pvt", "ltd", "private", "limited", "india", "indian", "food", "foods",
    "company", "co", "corp", "industries", "llp", "inc", "the", "and", "of",
    "by", "manufactured", "marketed", "packed", "mfg", "unit", "plot", "road",
    "no", "near",
}

_MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_QTY_UNIT_MAP: Dict[str, Tuple[str, float]] = {
    "g": ("g", 1.0), "gm": ("g", 1.0), "gms": ("g", 1.0), "gram": ("g", 1.0), "grams": ("g", 1.0),
    "kg": ("g", 1000.0), "kgs": ("g", 1000.0), "kilogram": ("g", 1000.0), "kilograms": ("g", 1000.0),
    "mg": ("g", 0.001), "milligram": ("g", 0.001), "milligrams": ("g", 0.001),
    "ml": ("ml", 1.0), "milliliter": ("ml", 1.0), "millilitre": ("ml", 1.0),
    "milliliters": ("ml", 1.0), "millilitres": ("ml", 1.0),
    "l": ("ml", 1000.0), "ltr": ("ml", 1000.0), "ltrs": ("ml", 1000.0),
    "liter": ("ml", 1000.0), "litre": ("ml", 1000.0), "liters": ("ml", 1000.0), "litres": ("ml", 1000.0),
    "n": ("count", 1.0), "no": ("count", 1.0), "nos": ("count", 1.0),
    "pc": ("count", 1.0), "pcs": ("count", 1.0), "piece": ("count", 1.0), "pieces": ("count", 1.0),
    "count": ("count", 1.0), "counts": ("count", 1.0),
    "unit": ("count", 1.0), "units": ("count", 1.0),
    "number": ("count", 1.0), "numbers": ("count", 1.0),
}

_DATE_PREFIX_WORDS = {
    "mfg", "mfd", "pkd", "packed", "date", "of", "packaging", "manufacture",
    "manufacturing", "exp", "expiry", "use", "by", "best", "before", "dt", "bb",
}


def _strip_currency_symbols(val: str) -> str:
    return _CURRENCY_RE.sub(" ", val or "")


def _norm_tokens(val: str) -> str:
    cleaned = _strip_currency_symbols(val)
    return re.sub(r"[^a-z0-9.]+", " ", cleaned.lower()).strip()


def _split_gt_alternatives(expected_val: str) -> List[str]:
    """Split on ' / ' or '/' followed by space; never split between digits or inside URLs/emails."""
    text = (expected_val or "").strip()
    if not text:
        return []
    protected_spans = [m.span() for m in _EMAIL_OR_URL_SPAN_RE.finditer(text)]
    parts: List[str] = []
    last = 0
    n = len(text)
    for i, ch in enumerate(text):
        if ch != "/":
            continue
        if any(s < i < e for s, e in protected_spans):
            continue
        if i > 0 and i + 1 < n and text[i - 1].isdigit() and text[i + 1].isdigit():
            continue
        is_padded_slash = i > 0 and i + 1 < n and text[i - 1].isspace() and text[i + 1].isspace()
        is_slash_then_space = i + 1 < n and text[i + 1].isspace()
        if is_padded_slash or is_slash_then_space:
            seg = text[last:i].strip()
            if seg:
                parts.append(seg)
            last = i + 1
    tail = text[last:].strip()
    if tail:
        parts.append(tail)
    return parts


def _normalize_qty_and_unit(num: float, unit: str) -> Tuple[float, str]:
    clean_u = re.sub(r"[^a-z]", "", (unit or "").lower())
    if clean_u in _QTY_UNIT_MAP:
        base_u, mult = _QTY_UNIT_MAP[clean_u]
        return num * mult, base_u
    return num, clean_u


def _normalize_year(year_str: str) -> Optional[int]:
    if not year_str.isdigit():
        return None
    if len(year_str) == 2:
        return 2000 + int(year_str)
    if len(year_str) == 4:
        return int(year_str)
    return None


def _parse_calendar_date_tokens(toks: List[str]) -> Optional[Tuple[Optional[int], Optional[int], Optional[int]]]:
    """Parse tokenized date parts into (day, month, year)."""
    # Try sliding windows so leading prefix words don't break detection
    for start in range(len(toks)):
        sub = toks[start:]
        # 3-token calendar forms
        if len(sub) >= 3:
            a, b, c = sub[0], sub[1], sub[2]
            # YYYY MM DD
            if a.isdigit() and len(a) == 4 and b.isdigit() and c.isdigit():
                y, m, d = int(a), int(b), int(c)
                if 1 <= m <= 12 and 1 <= d <= 31:
                    return d, m, y
            # DD MMM YYYY / DD MM YY(YY)
            y = _normalize_year(c)
            if y is not None:
                if b in _MONTH_MAP and a.isdigit() and 1 <= int(a) <= 31:
                    return int(a), _MONTH_MAP[b], y
                if a in _MONTH_MAP and b.isdigit() and 1 <= int(b) <= 31:
                    return int(b), _MONTH_MAP[a], y
                if a.isdigit() and b.isdigit() and 1 <= int(a) <= 31 and 1 <= int(b) <= 12:
                    return int(a), int(b), y
        # 2-token Month + Year forms (MM/YYYY, MMM YY, YYYY-MM)
        if len(sub) >= 2:
            a, b = sub[0], sub[1]
            y_b = _normalize_year(b)
            if y_b is not None:
                if a in _MONTH_MAP:
                    return None, _MONTH_MAP[a], y_b
                if a.isdigit() and 1 <= int(a) <= 12:
                    return None, int(a), y_b
            y_a = _normalize_year(a)
            if y_a is not None:
                if b in _MONTH_MAP:
                    return None, _MONTH_MAP[b], y_a
                if b.isdigit() and 1 <= int(b) <= 12:
                    return None, int(b), y_a
    return None


def _parse_date_or_relative(text: str) -> Optional[Dict[str, Any]]:
    raw = (text or "").strip().lower()
    if not raw:
        return None
    m_rel = _REL_DATE_RE.search(raw)
    if m_rel:
        unit = m_rel.group(2).lower().rstrip("s")
        if unit == "yr":
            unit = "year"
        return {"kind": "relative", "num": int(m_rel.group(1)), "unit": unit}

    spaced = re.sub(r"(?<=\d)(?=[a-z])|(?<=[a-z])(?=\d)", " ", raw)
    toks = [t for t in re.findall(r"[a-z0-9]+", spaced) if t not in _DATE_PREFIX_WORDS]
    cal = _parse_calendar_date_tokens(toks)
    if cal is not None:
        return {"kind": "calendar", "day": cal[0], "month": cal[1], "year": cal[2]}
    return None


def _distinctive_mfr_tokens(text: str) -> List[str]:
    no_apos = re.sub(r"['’]", "", (text or "").lower())
    raw_toks = re.findall(r"[a-z0-9]+", no_apos)
    out: List[str] = []
    seen = set()
    for t in raw_toks:
        if len(t) < 2 and not t.isdigit():
            continue
        if t in _MFR_GENERIC_WORDS:
            continue
        if re.fullmatch(r"\d{6}", t):
            continue
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _norm_phone_digits(chunk: str) -> Optional[str]:
    raw = chunk.strip()
    d = re.sub(r"\D", "", raw)
    if (raw.startswith("+91") or d.startswith("91")) and len(d) >= 12:
        d = d[2:]
    if d.startswith("0"):
        d = d[1:]
    return d if len(d) >= 7 else None


def _extract_consumer_care_keys(text: str) -> Tuple[set, set, set]:
    low = (text or "").lower()
    emails = {m.group(0).lower() for m in _EMAIL_RE.finditer(low)}
    without_emails = _EMAIL_RE.sub(" ", low)
    hosts = {m.group(1).lower() for m in _HOST_RE.finditer(without_emails)}
    without_urls = _HOST_RE.sub(" ", without_emails)
    phones = set()
    for m in _PHONE_CHUNK_RE.finditer(without_urls):
        norm_p = _norm_phone_digits(m.group(0))
        if norm_p:
            phones.add(norm_p)
    return phones, emails, hosts


def _is_alternative_scoreable(alt: str, field: str) -> bool:
    if not alt or alt.strip().upper().startswith("N/A"):
        return False
    low = alt.strip().lower()
    if field == "mrp":
        cleaned = re.sub(r"(?<=\d),(?=\d)", "", _strip_currency_symbols(low))
        return bool(re.search(r"[0-9]+(?:\.[0-9]+)?", cleaned))
    if field == "net_quantity":
        return bool(re.search(r"[0-9]+(?:\.[0-9]+)?", low))
    if field == "fssai_license":
        return bool(re.sub(r"\D", "", low))
    if field in ("manufacturing_date", "expiry_date"):
        return _parse_date_or_relative(low) is not None
    if field == "manufacturer":
        return len(_distinctive_mfr_tokens(low)) >= 1
    if field == "consumer_care":
        phones, emails, hosts = _extract_consumer_care_keys(low)
        return bool(phones or emails or hosts)
    return bool(re.findall(r"[a-z0-9]+", _strip_currency_symbols(low)))


def is_scoreable_gt(expected_val: str, field: str, mode: str = "strict") -> bool:
    """Return True if at least one GT alternative has usable tokens under the given mode."""
    if not expected_val or expected_val.strip().upper().startswith("N/A"):
        return False
    if mode != "strict":
        return True
    alts = _split_gt_alternatives(expected_val)
    return any(_is_alternative_scoreable(alt, field) for alt in alts)


def _match_single_value_lenient(extracted_decl: Dict[str, Any], expected_alt: str, field: str) -> bool:
    """Legacy LENIENT single-alternative matcher (preserved unchanged)."""
    if not expected_alt or expected_alt.strip().upper().startswith("N/A"):
        return False
    det = str(extracted_decl.get("detected_value") or "")
    norm = str(extracted_decl.get("normalized_value") or "")
    combined = f"{det} {norm}".lower()
    exp_low = expected_alt.strip().lower()
    exp_no_curr = _strip_currency_symbols(exp_low).strip()

    if field == "mrp":
        m_exp = re.findall(r"[0-9]+(?:\.[0-9]+)?", exp_no_curr)
        m_det = extracted_decl.get("numeric_value")
        if m_exp and m_det is not None:
            return abs(float(m_exp[0]) - float(m_det)) < 0.01
    if field == "net_quantity":
        m_exp = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]+)", exp_low)
        if m_exp and extracted_decl.get("quantity") is not None:
            return abs(float(m_exp.group(1)) - float(extracted_decl["quantity"])) < 0.01
    if field == "fssai_license":
        d_exp = re.sub(r"\D", "", exp_low)
        d_det = re.sub(r"\D", "", combined)
        return bool(d_exp) and d_exp in d_det
    if field == "consumer_care" and "@" not in exp_low:
        d_exp = re.sub(r"\D", "", exp_low)
        if len(d_exp) >= 7:
            d_det = re.sub(r"\D", "", combined)
            if d_exp in d_det:
                return True
    if field in ("manufacturing_date", "expiry_date"):
        toks_exp = re.findall(r"[a-z0-9]+", exp_low)
        toks_det = re.findall(r"[a-z0-9]+", combined)
        if toks_exp and all(t in toks_det for t in toks_exp):
            return True
    exp_toks = [t for t in _norm_tokens(exp_no_curr).split() if len(t) >= 2]
    if not exp_toks:
        return True
    hits = sum(1 for t in exp_toks if t in _norm_tokens(combined))
    return (hits / float(len(exp_toks))) >= 0.45


def _match_single_value_strict(extracted_decl: Dict[str, Any], expected_alt: str, field: str) -> bool:
    """Strict pre-registered single-alternative matcher."""
    if not _is_alternative_scoreable(expected_alt, field):
        return False
    det = str(extracted_decl.get("detected_value") or "")
    norm = str(extracted_decl.get("normalized_value") or "")
    combined = f"{det} {norm}".strip()
    exp_low = expected_alt.strip().lower()

    if field == "mrp":
        exp_clean = re.sub(r"(?<=\d),(?=\d)", "", _strip_currency_symbols(exp_low))
        m_exp = re.findall(r"[0-9]+(?:\.[0-9]+)?", exp_clean)
        if not m_exp:
            return False
        exp_num = float(m_exp[0])
        det_num = extracted_decl.get("numeric_value")
        if det_num is None:
            det_clean = re.sub(r"(?<=\d),(?=\d)", "", _strip_currency_symbols(norm or det))
            m_det = re.findall(r"[0-9]+(?:\.[0-9]+)?", det_clean)
            det_num = float(m_det[0]) if m_det else None
        return det_num is not None and abs(exp_num - float(det_num)) < 0.01

    if field == "net_quantity":
        m_exp = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]*)", exp_low)
        if not m_exp:
            return False
        exp_num = float(m_exp.group(1))
        exp_unit = (m_exp.group(2) or "").strip()

        det_num = extracted_decl.get("quantity")
        det_unit = str(extracted_decl.get("unit") or "").strip()
        if det_num is None or (exp_unit and not det_unit):
            m_det = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]*)", norm or det)
            if m_det:
                if det_num is None:
                    det_num = float(m_det.group(1))
                if not det_unit:
                    det_unit = (m_det.group(2) or "").strip()
        if det_num is None:
            return False
        det_num_f = float(det_num)
        if not exp_unit:
            det_norm_val, _ = _normalize_qty_and_unit(det_num_f, det_unit)
            return abs(exp_num - det_num_f) < 0.01 or abs(exp_num - det_norm_val) < 0.01
        if not det_unit:
            return False
        exp_norm_val, exp_norm_unit = _normalize_qty_and_unit(exp_num, exp_unit)
        det_norm_val, det_norm_unit = _normalize_qty_and_unit(det_num_f, det_unit)
        return exp_norm_unit == det_norm_unit and abs(exp_norm_val - det_norm_val) < 0.01

    if field == "fssai_license":
        d_exp = re.sub(r"\D", "", exp_low)
        d_norm = re.sub(r"\D", "", norm)
        d_det = re.sub(r"\D", "", det)
        return bool(d_exp) and (d_exp == d_norm or d_exp == d_det)

    if field in ("manufacturing_date", "expiry_date"):
        exp_parsed = _parse_date_or_relative(exp_low)
        if exp_parsed is None:
            return False
        for candidate in (norm, det):
            det_parsed = _parse_date_or_relative(candidate)
            if det_parsed is None:
                continue
            if exp_parsed["kind"] == "relative" and det_parsed["kind"] == "relative":
                if exp_parsed["num"] == det_parsed["num"] and exp_parsed["unit"] == det_parsed["unit"]:
                    return True
            elif exp_parsed["kind"] == "calendar" and det_parsed["kind"] == "calendar":
                if exp_parsed["day"] is not None and det_parsed["day"] != exp_parsed["day"]:
                    continue
                if exp_parsed["month"] is not None and det_parsed["month"] != exp_parsed["month"]:
                    continue
                if exp_parsed["year"] is not None and det_parsed["year"] != exp_parsed["year"]:
                    continue
                return True
        return False

    if field == "manufacturer":
        exp_toks = _distinctive_mfr_tokens(exp_low)
        if not exp_toks:
            return False
        det_toks = set(_distinctive_mfr_tokens(combined))
        hits = sum(1 for t in exp_toks if t in det_toks)
        return (hits / float(len(exp_toks))) >= 0.6

    if field == "consumer_care":
        exp_phones, exp_emails, exp_hosts = _extract_consumer_care_keys(exp_low)
        det_phones, det_emails, det_hosts = set(), set(), set()
        for cand in (norm, det):
            p, e, h = _extract_consumer_care_keys(cand)
            det_phones |= p
            det_emails |= e
            det_hosts |= h
        return bool((exp_phones & det_phones) or (exp_emails & det_emails) or (exp_hosts & det_hosts))

    return False


def values_match(extracted_decl: Dict[str, Any], expected_val: str, field: str, mode: str = "strict") -> bool:
    if not expected_val or expected_val.strip().upper().startswith("N/A"):
        return False
    alternatives = _split_gt_alternatives(expected_val)
    if not alternatives:
        return False
    if mode == "lenient":
        return any(_match_single_value_lenient(extracted_decl, alt, field) for alt in alternatives)
    return any(_match_single_value_strict(extracted_decl, alt, field) for alt in alternatives)


def _row_photo_key(row: Dict[str, str]) -> str:
    fn = (row.get("filename") or "").strip()
    if fn:
        return fn
    # Backward compatibility if legacy product CSV is passed
    pu = (row.get("photos_used") or "").strip()
    if pu:
        return pu.split(",")[0].strip()
    return (row.get("product_id") or "").strip()


def _is_visible_and_readable(row: Dict[str, str]) -> bool:
    vr = (row.get("visible_and_readable") or "").strip().lower()
    if vr in ("yes", "y", "true", "1"):
        return True
    if vr in ("no", "n", "false", "0"):
        return False
    vis = (row.get("visible_in_photos") or "").strip().lower() in ("yes", "y", "true", "1")
    read = (row.get("readable") or "").strip().lower() in ("yes", "y", "true", "1")
    return vis and read


def load_per_photo_gt(user_dir: str) -> Tuple[Dict[str, Dict[str, str]], List[Dict[str, str]]]:
    meta_by_file: Dict[str, Dict[str, str]] = {}
    for meta_name in ("sample_manifest.csv", "image_to_product_corrected.csv", "image_to_product.csv"):
        mp = os.path.join(user_dir, meta_name)
        if not os.path.exists(mp):
            continue
        with open(mp, "r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                fn = (row.get("filename") or "").strip()
                if fn and fn not in meta_by_file:
                    meta_by_file[fn] = row

    corr_gt = os.path.join(user_dir, "ocr_ground_truth_corrected.csv")
    gt_path = corr_gt if os.path.exists(corr_gt) else os.path.join(user_dir, "ocr_ground_truth_review.csv")
    gt_rows: List[Dict[str, str]] = []
    if os.path.exists(gt_path):
        with open(gt_path, "r", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                gt_rows.append(row)
    return meta_by_file, gt_rows


def _save_failure_crop(img_path: str, bbox: Optional[List[float]], out_path: str) -> str:
    bgr = load_image_bgr(img_path)
    if bgr is None:
        return ""
    h, w = bgr.shape[:2]
    if bbox and len(bbox) == 4:
        x1 = max(0, int(bbox[0] - 40))
        y1 = max(0, int(bbox[1] - 40))
        x2 = min(w, int(bbox[2] + 40))
        y2 = min(h, int(bbox[3] + 40))
        crop = bgr[y1:y2, x1:x2] if (x2 - x1 > 20 and y2 - y1 > 20) else bgr
    else:
        scale = min(1.0, 900.0 / float(max(h, w)))
        crop = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cv2.imwrite(out_path, crop)
    return out_path


def score_verified_photo(
    predictions: Dict[str, Dict[str, Any]],
    photo_gt_rows: Dict[str, Dict[str, str]],
    mode: str = "strict",
) -> Tuple[Dict[str, Dict[str, int]], List[Dict[str, Any]], int, int]:
    """
    Score one verified photo across EVAL_FIELDS under 'strict' (primary) or 'lenient'.
    Returns (field_deltas, failures, visible_readable_count, not_visible_count).
    """
    deltas: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0}
        for f in EVAL_FIELDS
    }
    failures: List[Dict[str, Any]] = []
    vis_cnt = 0
    not_vis_cnt = 0

    for f in EVAL_FIELDS:
        gt = photo_gt_rows.get(f)
        if not gt:
            continue
        vis_read = _is_visible_and_readable(gt)
        true_val = (gt.get("true_value") or "").strip()
        det = predictions.get(f)

        if vis_read and true_val and not true_val.upper().startswith("N/A"):
            vis_cnt += 1
            deltas[f]["visible_readable"] += 1
            if mode == "strict" and not is_scoreable_gt(true_val, f, mode="strict"):
                deltas[f]["unscoreable"] += 1
                failures.append({
                    "field": f,
                    "reason": "UNSCOREABLE_LABEL",
                    "expected": true_val,
                    "predicted": (det.get("normalized_value") or det.get("detected_value")) if det else None,
                    "bbox": det.get("bbox") if det else None,
                })
                continue
            if det and values_match(det, true_val, f, mode=mode):
                deltas[f]["tp"] += 1
            elif det:
                deltas[f]["fp"] += 1
                deltas[f]["fn"] += 1
                failures.append({
                    "field": f,
                    "reason": "WRONG_VALUE",
                    "expected": true_val,
                    "predicted": det.get("normalized_value") or det.get("detected_value"),
                    "bbox": det.get("bbox"),
                })
            else:
                deltas[f]["fn"] += 1
                failures.append({
                    "field": f,
                    "reason": "MISSED_EXTRACTION",
                    "expected": true_val,
                    "predicted": None,
                    "bbox": None,
                })
        else:
            not_vis_cnt += 1
            deltas[f]["not_visible"] += 1
            if det is not None:
                deltas[f]["fp"] += 1
                failures.append({
                    "field": f,
                    "reason": "FALSE_POSITIVE_NOT_VISIBLE",
                    "expected": "",
                    "predicted": det.get("normalized_value") or det.get("detected_value"),
                    "bbox": det.get("bbox"),
                })

    return deltas, failures, vis_cnt, not_vis_cnt


def _aggregate_mode_metrics(
    stats_per_field: Dict[str, Dict[str, int]],
    verified_photos_cnt: int,
    conclusive: bool,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    summary_fields: Dict[str, Any] = {}
    tot_tp = 0
    tot_fp = 0
    tot_fn = 0
    tot_unsc = 0
    for f, s in stats_per_field.items():
        tp, fp, fn_cnt = s["tp"], s["fp"], s["fn"]
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn_cnt
        tot_unsc += s.get("unscoreable", 0)
        p_den = tp + fp
        r_den = tp + fn_cnt
        if conclusive:
            prec, p_lo, p_hi = wilson_ci(tp, p_den)
            rec, r_lo, r_hi = wilson_ci(tp, r_den)
        else:
            prec, p_lo, p_hi = None, None, None
            rec, r_lo, r_hi = None, None, None
        summary_fields[f] = {
            **s,
            "verified_photos": verified_photos_cnt,
            "precision_denom": p_den,
            "recall_denom": r_den,
            "precision": prec,
            "precision_ci95": [p_lo, p_hi] if p_lo is not None else None,
            "recall": rec,
            "recall_ci95": [r_lo, r_hi] if r_lo is not None else None,
        }

    if conclusive:
        ov_p, ov_p_lo, ov_p_hi = wilson_ci(tot_tp, tot_tp + tot_fp)
        ov_r, ov_r_lo, ov_r_hi = wilson_ci(tot_tp, tot_tp + tot_fn)
    else:
        ov_p, ov_p_lo, ov_p_hi = None, None, None
        ov_r, ov_r_lo, ov_r_hi = None, None, None

    overall = {
        "verified_photos": verified_photos_cnt,
        "tp": tot_tp,
        "fp": tot_fp,
        "fn": tot_fn,
        "unscoreable": tot_unsc,
        "precision_denom": tot_tp + tot_fp,
        "recall_denom": tot_tp + tot_fn,
        "precision": ov_p,
        "precision_ci95": [ov_p_lo, ov_p_hi] if ov_p_lo is not None else None,
        "recall": ov_r,
        "recall_ci95": [ov_r_lo, ov_r_hi] if ov_r_lo is not None else None,
    }
    return overall, summary_fields


def evaluate_split(
    user_dir: str,
    target_split: str = "dev",
    ocr_mode: str = "accurate",
    use_quality_gate: bool = True,
    max_photos: Optional[int] = None,
    save_failure_crops_dir: Optional[str] = None,
) -> Dict[str, Any]:
    meta_by_file, gt_rows = load_per_photo_gt(user_dir)

    rows_by_photo: Dict[str, Dict[str, Dict[str, str]]] = defaultdict(dict)
    split_by_photo: Dict[str, str] = {}
    seen_by_photo: Dict[str, str] = {}

    for row in gt_rows:
        fn = _row_photo_key(row)
        fld = (row.get("field") or "").strip()
        if not fn or fld not in EVAL_FIELDS:
            continue
        rows_by_photo[fn][fld] = row
        split_by_photo[fn] = (row.get("split") or meta_by_file.get(fn, {}).get("split") or "dev").strip().lower()
        seen_by_photo[fn] = (row.get("seen_status") or meta_by_file.get(fn, {}).get("seen_status") or "UNSEEN").strip().upper()

    # Check meta_by_file as well for any TUNED/SEEN assigned to test
    if target_split == "test":
        leaked = [
            fn for fn, meta in meta_by_file.items()
            if (meta.get("split") or "").strip().lower() == "test"
            and (meta.get("seen_status") or "").strip().upper() == "TUNED/SEEN"
        ]
        leaked.extend(
            fn for fn, sp in split_by_photo.items()
            if sp == "test" and seen_by_photo.get(fn) == "TUNED/SEEN" and fn not in leaked
        )
        if leaked:
            raise ValueError(f"Refusing test evaluation: TUNED/SEEN photo(s) present in test split: {sorted(leaked)}")

    selected_photos = sorted(fn for fn, sp in split_by_photo.items() if sp == target_split)
    if max_photos is not None:
        selected_photos = selected_photos[:max_photos]

    verified_photos: List[str] = []
    unverified_photos: List[str] = []
    for fn in selected_photos:
        fmap = rows_by_photo[fn]
        if fmap and all((r.get("verification_status") or "UNVERIFIED").strip().upper() == "VERIFIED" for r in fmap.values()):
            verified_photos.append(fn)
        else:
            unverified_photos.append(fn)

    # Guard for final test before wasting OCR scans when unready
    if target_split == "test" and len(verified_photos) < 40:
        pass  # Count visible fields below too so exact counts are always reported

    counts = {
        "total_photos_in_split": len(selected_photos),
        "verified_photos": len(verified_photos),
        "unverified_photos": len(unverified_photos),
        "verified_visible_readable_fields": 0,
        "verified_not_visible_or_unreadable_fields": 0,
        "unscoreable_fields": 0,
    }
    stats_strict: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0, "photos_with_tp_or_fn": 0}
        for f in EVAL_FIELDS
    }
    stats_lenient: Dict[str, Dict[str, int]] = {
        f: {"tp": 0, "fp": 0, "fn": 0, "visible_readable": 0, "not_visible": 0, "unscoreable": 0, "photos_with_tp_or_fn": 0}
        for f in EVAL_FIELDS
    }

    latencies_ms: List[float] = []
    retake_count = 0
    failures: List[Dict[str, Any]] = []
    lenient_failures: List[Dict[str, Any]] = []

    for fn in verified_photos:
        img_path = os.path.join(user_dir, fn)
        if os.path.exists(img_path):
            res = run_image_ocr_pipeline(
                file_path=img_path,
                image_id=fn,
                surface_type="UNKNOWN",
                ocr_mode=ocr_mode,
                use_quality_gate=use_quality_gate,
            )
            latencies_ms.append(float(res["scan_time_ms"]))
            if res["retake_required"]:
                retake_count += 1
            pred_map: Dict[str, Dict[str, Any]] = {}
            for d in res["declarations"]:
                fld = d.get("field_name")
                if fld not in EVAL_FIELDS:
                    continue
                if fld not in pred_map or float(d.get("confidence", 0.0)) > float(pred_map[fld].get("confidence", 0.0)):
                    pred_map[fld] = d
        else:
            pred_map = {}

        deltas_s, ph_fails_s, vc, nvc = score_verified_photo(pred_map, rows_by_photo[fn], mode="strict")
        deltas_l, ph_fails_l, _, _ = score_verified_photo(pred_map, rows_by_photo[fn], mode="lenient")

        counts["verified_visible_readable_fields"] += vc
        counts["verified_not_visible_or_unreadable_fields"] += nvc
        for f in EVAL_FIELDS:
            counts["unscoreable_fields"] += deltas_s[f]["unscoreable"]
            for k in ("tp", "fp", "fn", "visible_readable", "not_visible", "unscoreable"):
                stats_strict[f][k] += deltas_s[f][k]
                stats_lenient[f][k] += deltas_l[f][k]
            if deltas_s[f]["tp"] + deltas_s[f]["fn"] > 0:
                stats_strict[f]["photos_with_tp_or_fn"] += 1
            if deltas_l[f]["tp"] + deltas_l[f]["fn"] > 0:
                stats_lenient[f]["photos_with_tp_or_fn"] += 1

        for fail in ph_fails_s:
            crop_path = ""
            if save_failure_crops_dir and os.path.exists(img_path):
                crop_file = os.path.join(save_failure_crops_dir, f"{os.path.splitext(fn)[0]}_{fail['field']}_{fail['reason']}.jpg")
                crop_path = _save_failure_crop(img_path, fail.get("bbox"), crop_file)
            failures.append({
                "filename": fn,
                "field": fail["field"],
                "reason": fail["reason"],
                "expected": fail["expected"],
                "predicted": fail["predicted"],
                "crop_path": crop_path,
            })

        for fail in ph_fails_l:
            lenient_failures.append({
                "filename": fn,
                "field": fail["field"],
                "reason": fail["reason"],
                "expected": fail["expected"],
                "predicted": fail["predicted"],
            })

    conclusive = True
    inconclusive_reasons: List[str] = []
    if len(verified_photos) < 40:
        conclusive = False
        inconclusive_reasons.append(f"verified_photos={len(verified_photos)} < 40")
    if counts["verified_visible_readable_fields"] < 60:
        conclusive = False
        inconclusive_reasons.append(f"verified_visible_readable_fields={counts['verified_visible_readable_fields']} < 60")

    overall, summary_fields = _aggregate_mode_metrics(stats_strict, len(verified_photos), conclusive)
    lenient_overall, lenient_fields = _aggregate_mode_metrics(stats_lenient, len(verified_photos), conclusive)

    arr = np.array(latencies_ms, dtype=float) if latencies_ms else np.array([0.0])
    return {
        "split": target_split,
        "unit": "per_photo",
        "primary_mode": "STRICT",
        "secondary_mode": "LENIENT",
        "status": "CONCLUSIVE" if conclusive else "INCONCLUSIVE",
        "inconclusive_reasons": inconclusive_reasons,
        "ocr_mode": ocr_mode,
        "use_quality_gate": use_quality_gate,
        "photos_evaluated": len(verified_photos),
        "retake_flagged": retake_count,
        "label_counts": counts,
        "latency_ms": {
            "mean_ms": round(float(np.mean(arr)), 1),
            "p50_ms": round(float(np.percentile(arr, 50)), 1),
            "p95_ms": round(float(np.percentile(arr, 95)), 1),
        },
        "overall": overall,
        "per_field": summary_fields,
        "failures": failures,
        "lenient_overall": lenient_overall,
        "lenient_per_field": lenient_fields,
        "lenient_failures": lenient_failures,
    }


def _fmt_ci(val: Optional[float], ci: Optional[List[float]], k: int, n: int) -> str:
    if val is None or ci is None:
        return f"INCONCLUSIVE ({k}/{n})"
    return f"{val:.3f} [{ci[0]:.3f}, {ci[1]:.3f}] ({k}/{n})"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--user-dir", default=os.path.join(REPO_ROOT, "dataset_user"))
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--run-final-test-once", action="store_true")
    parser.add_argument("--mode", choices=["quick", "accurate"], default="accurate")
    parser.add_argument("--no-quality-gate", dest="quality_gate", action="store_false", default=True)
    parser.add_argument("--max-photos", type=int, default=None)
    args = parser.parse_args()

    if args.split == "test" and not args.run_final_test_once:
        raise SystemExit("Refusing to touch 'test' split without --run-final-test-once (final evaluation only).")

    crops_dir = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_failure_crops_{args.split}")
    res = evaluate_split(
        user_dir=os.path.abspath(args.user_dir),
        target_split=args.split,
        ocr_mode=args.mode,
        use_quality_gate=args.quality_gate,
        max_photos=args.max_photos,
        save_failure_crops_dir=crops_dir,
    )
    print(f"=== PER-PHOTO {res['split'].upper()} Evaluation [{res['status']}] (verified_photos={res['photos_evaluated']}, retake={res['retake_flagged']}) ===")
    if res["inconclusive_reasons"]:
        print(f"Inconclusive reasons: {', '.join(res['inconclusive_reasons'])}")
    print(f"Counts: {res['label_counts']}")
    print(f"Latency ({res['ocr_mode']}): mean={res['latency_ms']['mean_ms']}ms, p95={res['latency_ms']['p95_ms']}ms")

    ov_s = res["overall"]
    ov_l = res["lenient_overall"]
    print(
        f"OVERALL STRICT  (photos={ov_s['verified_photos']}, unsc={ov_s['unscoreable']}): "
        f"Prec={_fmt_ci(ov_s['precision'], ov_s['precision_ci95'], ov_s['tp'], ov_s['precision_denom'])} | "
        f"Rec={_fmt_ci(ov_s['recall'], ov_s['recall_ci95'], ov_s['tp'], ov_s['recall_denom'])}"
    )
    print(
        f"OVERALL LENIENT (secondary): "
        f"Prec={_fmt_ci(ov_l['precision'], ov_l['precision_ci95'], ov_l['tp'], ov_l['precision_denom'])} | "
        f"Rec={_fmt_ci(ov_l['recall'], ov_l['recall_ci95'], ov_l['tp'], ov_l['recall_denom'])}"
    )
    hdr = (
        f"{'Field':<18} | {'Vis':<3} | {'Unsc':<4} | "
        f"{'STRICT Prec [95% CI]':<28} | {'STRICT Rec [95% CI]':<28} | "
        f"{'LENIENT Prec':<18} | {'LENIENT Rec'}"
    )
    print(hdr)
    print("-" * len(hdr))
    for f in EVAL_FIELDS:
        s = res["per_field"][f]
        l_s = res["lenient_per_field"][f]
        sp = _fmt_ci(s["precision"], s["precision_ci95"], s["tp"], s["precision_denom"])
        sr = _fmt_ci(s["recall"], s["recall_ci95"], s["tp"], s["recall_denom"])
        lp = f"{l_s['precision']:.3f} ({l_s['tp']}/{l_s['precision_denom']})" if l_s["precision"] is not None else "INCONCL"
        lr = f"{l_s['recall']:.3f} ({l_s['tp']}/{l_s['recall_denom']})" if l_s["recall"] is not None else "INCONCL"
        print(f"{f:<18} | {s['visible_readable']:<3} | {s['unscoreable']:<4} | {sp:<28} | {sr:<28} | {lp:<18} | {lr}")

    out_path = os.path.join(BACKEND_DIR, "storage", "benchmarks", f"user_eval_{res['split']}_{res['ocr_mode']}.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(f"Saved report to {out_path}")


if __name__ == "__main__":
    main()
