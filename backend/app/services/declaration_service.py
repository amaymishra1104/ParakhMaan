import re
from typing import List, Dict, Any, Optional

class DeclarationExtractor:
    """
    Expert Legal Metrology Statutory Declaration Extraction Engine.
    Converts raw OCR text blocks into structured statutory declarations with confidence,
    bounding box linkages, and normalized metric/currency values.
    Features:
    - Adaptive noise & ligature cleaning for dot-matrix packaging prints.
    - Standalone and multi-line MRP detection (Rs 20, ₹20, 20/-, Rs. 20.00).
    - Month/Year manufacturing date extraction from standard and inkjet markings.
    - Strict barrier protections ensuring high precision.
    """

    EXPLICIT_MRP_PATTERN = re.compile(
        r"(?:m\.?r\.?p\.?|max(?:imum)?\s+retail\s+price|rsp)\s*[:.-]?\s*(?:(?:rs\.?|inr|₹)|[7₹]\.?(?=\s+[0-9]{2,}))?\s*([0-9]+(?:\.[0-9]{1,2})?)",
        re.IGNORECASE
    )
    CURRENCY_MRP_PATTERNS = [
        re.compile(r"(?:rs|inr|₹)[\.\:\s\-\_]*([0-9]+(?:\.[0-9]{1,2})?)", re.IGNORECASE),
        re.compile(r"([0-9]+(?:\.[0-9]{1,2})?)\s*(?:rs\.?|inr|₹)", re.IGNORECASE),
        re.compile(r"(?:^|\s)([0-9]+(?:\.[0-9]{1,2})?)\s*/-(?:\s|$)", re.IGNORECASE),
    ]
    TAXES_INCL_PATTERN = re.compile(r"incl(?:usive)?\.?\s*(?:of)?\s*(?:all)?\s*(?:taxes)?", re.IGNORECASE)

    UNIT_SALE_PRICE_PATTERN = re.compile(
        r"(?:unit\s*sale\s*price|u\.?s\.?p\.?)\s*[:.-]?\s*(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]{1,4})?)\s*(?:per|/)\s*([a-zA-Z]+|kg|g|gm|l|ml|litre|piece|item|unit|u|n)",
        re.IGNORECASE
    )

    NET_QTY_PATTERNS = [
        re.compile(r"(?:net\s*(?:quantity|qty|weight|wt|we|vol(?:ume)?|contents?)|amox|approx)\s*[:.-]?\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]+|kg|g|gm|gms|ml|l|litre|litres|mtr|m|cm|mm|n|units?|pieces?|pcs?|nos?|gg)", re.IGNORECASE),
        re.compile(r"=\s*([0-9]+(?:\.[0-9]+)?)\s*([a-zA-Z]+|kg|g|gm|gms|ml|l|litre|litres|mtr|m|cm|mm|units?|pieces?|pcs?|nos?|gg)\b", re.IGNORECASE),
        re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(kg|g|gm|gms|ml|l|litre|litres|mtr|m|cm|mm|units?|pieces?|pcs?|nos?|gg)\b", re.IGNORECASE),
    ]

    MONTH_REGEX = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    DATE_VALUE_INNER = (
        rf"[0-9]{{1,2}}[./-][0-9]{{1,2}}[./-][0-9]{{2,4}}"
        rf"|[0-9]{{1,2}}[./\-\s]*{MONTH_REGEX}[./\-\s]*[0-9]{{2,4}}"
        rf"|{MONTH_REGEX}[\s\.\,\'\-]*[0-9]{{2,4}}"
        rf"|[0-9]{{1,2}}[./-][0-9]{{2,4}}"
    )
    RELATIVE_EXPIRY_REGEX = r"[0-9]{1,2}\s*(?:months?|days?|years?)(?:\s*(?:from|of)\s*(?:the\s*date\s*of\s*)?(?:mfg|mfd|pkd|pkg|manufactur(?:e|ing)|packag(?:e|ing)|date))?"

    MFG_DATE_PATTERNS = [
        re.compile(rf"(?:mfd|mfg(?:\.?\s*on|\s*date)?|pkd|packed|pkg|imported|date\s*of\s*(?:mfg|manufactur(?:e|ing)|pkg|packag(?:e|ing))|mfg\.?\s*month\s*(?:&|and)?\s*year)\s*[:.-]?\s*({DATE_VALUE_INNER})", re.IGNORECASE),
    ]
    EXPIRY_DATE_PATTERNS = [
        re.compile(rf"(?:best\s*before|\bbb\b|use[\s-]*by|useby|exp(?:iry)?\.?\s*(?:date)?|date\s*of\s*expiry|expires?)\s*[:.-]?\s*({RELATIVE_EXPIRY_REGEX}|{DATE_VALUE_INNER})", re.IGNORECASE),
        re.compile(rf"\b(best\s*before\s*{RELATIVE_EXPIRY_REGEX})", re.IGNORECASE),
    ]

    STANDALONE_DATE_PATTERNS = [
        re.compile(r"\b([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4})\b"),                                  # 24/05/2026, 22/08/26, 01-09-2026
        re.compile(r"\b([0-9]{4}[./-][0-9]{1,2}[./-][0-9]{1,2})\b"),                                  # 2026-05-24
        re.compile(rf"\b([0-9]{{1,2}}[./\-\s]*{MONTH_REGEX}[./\-\s]*[0-9]{{2,4}})\b", re.IGNORECASE),  # 06/AUG/27, 14 SEP2026, 24 May 2026
        re.compile(rf"\b({MONTH_REGEX}[\s\.\,\'\-]+[0-9]{{2,4}})\b", re.IGNORECASE),                  # JAN 2026, June,2026
        re.compile(r"\b((?:0?[1-9]|1[0-2])[./-]20[2-3][0-9])\b"),                                     # 08/2026, 08-2026
        re.compile(r"\b(20[2-3][0-9][./-](?:0?[1-9]|1[0-2]))\b"),                                     # 2026/08
        re.compile(r"\b((?:0?[1-9]|1[0-2])[./-](?:2[4-9]|3[0-5]))\b"),                                # 08/26, 05/25 (strict month/year, avoids 14001-2015)
    ]

    MFG_PATTERNS = [
        re.compile(
            r"(?:manufactured|marketed|packed|pkgd|imported|distributed|brand\s*owned|mfg\.?|pkd\.?|mfd\.?)"
            r"(?:\s*(?:&|and|/|,)\s*(?:marketed|packed|pkgd|imported|distributed|manufactured))*"
            r"\s*by\s*[:.-]?\s*([^\n\r]*)",
            re.IGNORECASE,
        ),
        re.compile(r"(?:manufactured|marketed|imported)\s*[:.-]\s*([^\n\r]*)", re.IGNORECASE),
    ]

    COUNTRY_PATTERNS = [
        re.compile(r"(?:country\s*of\s*origin|made\s*in|origin)\s*[:.-]?\s*([a-zA-Z\s]+)", re.IGNORECASE),
    ]

    CONSUMER_CARE_PATTERNS = [
        re.compile(r"(?:consumer\s*care|customer\s*care|care\s*cell|feedback|queries|complaints?)\s*[:.-]?\s*([^\n\r]+)", re.IGNORECASE),
        re.compile(r"(?:toll[\s-]*free|helpline|phone|tel|call)\s*[:.-]?\s*([0-9\s-]{8,15})", re.IGNORECASE),
        re.compile(r"(?:e[\s-]*mail|emilid)\s*[:.-]?\s*([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)", re.IGNORECASE),
        re.compile(r"\b([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]{2,})\b"),
        re.compile(r"\b(1800[\s-]*[0-9]{3}[\s-]*[0-9]{4})\b"),
    ]

    GENERIC_NAME_PATTERNS = [
        re.compile(r"(?:generic\s*name|common\s*name|product\s*name|commodity|ingredients?)\s*[:.-]?\s*([^\n\r]+)", re.IGNORECASE),
    ]

    FSSAI_PATTERNS = [
        re.compile(r"(?:fssai|lic\.?\s*no\.?|licence\s*no\.?)\s*[:.-]?\s*([0-9]{14})", re.IGNORECASE),
        re.compile(r"\b(1[0-9]{13})\b"),
    ]

    PIN_CODE_PATTERN = re.compile(r"\b([1-9][0-9]{5})\b")

    VEG_STATUS_PATTERNS = [
        ("VEGETARIAN", re.compile(r"\b(?:100%\s*)?veg(?:etarian)?\b", re.IGNORECASE)),
        ("NON_VEGETARIAN", re.compile(r"\bnon[\s-]*veg(?:etarian)?\b", re.IGNORECASE)),
    ]

    COMPOSITE_MRP_USP_PATTERN = re.compile(
        r"([0-9]+(?:\.[0-9]{1,2})?)\s*(?:[\(\[,;]\s*(?:rs\.?|inr|₹|u\.?s\.?p\.?)?|)\s*(?:rs\.?|inr|₹|u\.?s\.?p\.?)\s*[:.-]?\s*(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]{1,4})?)\s*(?:per|/)\s*([a-zA-Z]+|g|kg|ml|l|9)\b",
        re.IGNORECASE
    )

    HEADER_BARRIERS = [
        "batch", "b.no", "b. no", "lot", "mfd", "mfg", "pkd", "packed", "net", 
        "content", "quantity", "weight", "manufactured", "marketed", "consumer", 
        "care", "email", "website", "pwd", "pwm", "use by", "best before", "exp"
    ]

    _EMAIL_OR_URL_RE = re.compile(
        r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]{2,}|(?:https?://|www\.)[^\s,;]+",
        re.IGNORECASE,
    )
    _PHONE_RE = re.compile(
        r"(?:\b1800[\s-]*[0-9]{2,4}[\s-]*[0-9]{3,5}\b|(?:(?:\+?91|0)[\s-]*)?(?:[0-9][\s-]*){8,12})"
    )
    _NUTRITION_LINE_RE = re.compile(
        r"\b(?:nutrition(?:al)?\s*(?:facts?|information|value)|energy|kcal|kj|calories|"
        r"protein|carbohydrates?|carbs|total\s*sugars?|added\s*sugars?|sugars?|"
        r"total\s*fat|saturated\s*fat|trans\s*fat|cholesterol|sodium|"
        r"dietary\s*fib(?:er|re)|vitamin|mineral|calcium|iron|"
        r"serving\s*size|per\s*100\s*(?:g|ml)|rda|%\s*dv)\b",
        re.IGNORECASE,
    )
    _USP_LINE_RE = re.compile(
        r"(?:unit\s*sale\s*price|u\.?s\.?p\.?|(?:per|/)\s*(?:g|gm|kg|ml|l|litre|piece|item|unit|pc|pcs|100\s*g|100\s*ml))\b",
        re.IGNORECASE,
    )
    _SECTION_STOP_RE = re.compile(
        r"^(?:net\s*(?:qty|quantity|wt|weight|vol|contents?)|m\.?r\.?p\.?|max(?:imum)?\s*retail|unit\s*sale\s*price|"
        r"batch\s*no|b\.?\s*no|lot\s*no|mfd\.?|mfg\.?\s*(?:date|on)?|pkd\.?|best\s*before|use\s*by|exp(?:iry)?\.?|date\s*of|"
        r"consumer\s*care|customer\s*care|for\s*(?:consumer|customer|complaints?|feedback|queries)|complaints?|feedback|"
        r"toll[\s-]*free|helpline|e[\s-]*mail|website|fssai|lic\.?\s*no|ingredients?|nutrition|storage|store\s*in|"
        r"country\s*of\s*origin|made\s*in|manufactured\s*by|marketed\s*by|packed\s*by|imported\s*by)",
        re.IGNORECASE,
    )
    _DEGLUE_KEYWORDS_RE = re.compile(
        r"(PVT|LTD|LIMITED|PRIVATE|LLP|MANUFACTURED|MARKETED|PACKED|CONSUMER|CUSTOMER|"
        r"COMPLAINTS|COMPLAINT|QUANTITY|BEFORE|EXPIRY|MONTHS|DAYS|YEARS|ADDRESS)",
        re.IGNORECASE,
    )
    _MONTH_NAME_MAP = {
        "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
        "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
        "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
    }

    def _clean_inkjet_text(self, text: str) -> str:
        """
        Cleans common OCR dot-matrix artifacts and ligatures.
        """
        t = text.replace('fi', '/').replace('fl', '/').replace('ß', 'B').replace('`', '')
        t = re.sub(r'([0-9])S(\.|$)', r'\g<1>5\2', t)
        t = re.sub(r'(\b[0-3]?[0-9]\s*)AU[38](\s*(?:20)?[2-3][0-9]\b)', r'\g<1>AUG\g<2>', t, flags=re.IGNORECASE)
        t = re.sub(r'(\b[0-3]?[0-9]\s*)803(\s*20[2-3][0-9]\b)', r'\g<1>AUG\g<2>', t, flags=re.IGNORECASE)
        return t

    def _deglue_ocr_text(self, text: str) -> str:
        """
        Insert missing spaces around CamelCase transitions, punctuation-letter boundaries,
        common company suffixes (PVT, LTD, LIMITED, LLP), and generic Legal Metrology cues
        while leaving email addresses, URLs, decimals, and date-month tokens intact.
        """
        if not text:
            return text
        protected: List[str] = []

        def _stash(m: re.Match) -> str:
            protected.append(m.group(0))
            return f" __PROT{len(protected) - 1}__ "

        t = self._EMAIL_OR_URL_RE.sub(_stash, text)
        # Split punctuation directly followed by alphabetic text (e.g. BY:VARUN, PVT.LTD.)
        t = re.sub(r"([:;])([A-Za-z])", r"\1 \2", t)
        t = re.sub(r"(?<=[A-Za-z]{2})\.(?=[A-Za-z]{2})", ". ", t)
        # CamelCase & acronym-to-word transitions (e.g. NIVEAIndiaPvt -> NIVEA India Pvt)
        t = re.sub(r"([a-z])([A-Z])", r"\1 \2", t)
        t = re.sub(r"([A-Z]{2,})([A-Z][a-z]{2,})", r"\1 \2", t)
        # Split glued corporate suffixes & unambiguous LM keywords (e.g. ABBOTTHEALTHCAREPVT.LTD.)
        t = re.sub(rf"(?<=[A-Za-z0-9]){self._DEGLUE_KEYWORDS_RE.pattern}", r" \1", t)
        t = re.sub(rf"{self._DEGLUE_KEYWORDS_RE.pattern}(?=[A-Za-z0-9])", r"\1 ", t)
        # Split common short LM connectors only in legal metrology phrase contexts
        t = re.sub(r"(?<=[A-Za-z])(INDIA)(?=(?:\s|$|\.|,|PVT|LTD|LIMITED|PRIVATE|LLP))", r" \1", t, flags=re.IGNORECASE)
        t = re.sub(r"(MONTHS?|DAYS?|YEARS?)(FROM)(MANUFACTUR|PACK|PKG|PKD|MFD|MFG|DATE|THE)", r"\1 \2 \3", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(BEST)(BEFORE)\b", r"\1 \2", t, flags=re.IGNORECASE)
        t = re.sub(r"\b(USE)(BY)\b", r"\1 \2", t, flags=re.IGNORECASE)

        for idx, val in enumerate(protected):
            t = t.replace(f"__PROT{idx}__", val)
        return re.sub(r"\s+", " ", t).strip()

    @staticmethod
    def _bbox_row_overlap(b1: List[float], b2: List[float]) -> bool:
        if len(b1) != 4 or len(b2) != 4:
            return False
        cy1 = (b1[1] + b1[3]) / 2.0
        cy2 = (b2[1] + b2[3]) / 2.0
        h1 = max(12.0, abs(b1[3] - b1[1]))
        h2 = max(12.0, abs(b2[3] - b2[1]))
        return abs(cy1 - cy2) <= 0.75 * max(h1, h2)

    def _build_nutrition_excluded_indices(self, spans_clean: List[str], ocr_spans: List[Dict[str, Any]]) -> set:
        """Identify nutrition-table header/value spans (including adjacent value cells on the same row)."""
        excluded = set()
        explicit_lm_re = re.compile(r"\b(?:net\s*(?:qty|quantity|wt|weight|vol)|m\.?r\.?p\.?|max(?:imum)?\s*retail)\b", re.IGNORECASE)
        bare_val_re = re.compile(r"^[0-9]+(?:\.[0-9]+)?\s*(?:g|mg|mcg|kcal|kj|%)?$", re.IGNORECASE)
        for i, txt in enumerate(spans_clean):
            if not txt or explicit_lm_re.search(txt):
                continue
            if self._NUTRITION_LINE_RE.search(txt):
                excluded.add(i)
                bi = ocr_spans[i].get("bbox", [])
                for j, otxt in enumerate(spans_clean):
                    if j == i or not otxt or explicit_lm_re.search(otxt):
                        continue
                    bj = ocr_spans[j].get("bbox", [])
                    same_row = self._bbox_row_overlap(bi, bj)
                    seq_val = (0 < j - i <= 2) and bool(bare_val_re.match(otxt))
                    if (same_row and bare_val_re.match(otxt)) or seq_val:
                        excluded.add(j)
        return excluded

    def _has_contact_signal(self, text: str) -> bool:
        if not text:
            return False
        if self._EMAIL_OR_URL_RE.search(text):
            return True
        for m in self._PHONE_RE.finditer(text):
            digits = re.sub(r"[^0-9]", "", m.group(0))
            if 8 <= len(digits) <= 13:
                return True
        return False

    @staticmethod
    def _is_valid_manufacturer_payload(text: str) -> bool:
        if not text:
            return False
        stripped = re.sub(
            r"\b(?:manufactured|marketed|packed|pkgd|imported|distributed|brand\s*owned|mfg|pkd|mfd|"
            r"by|and|for|consumer|customer|care|cell|complaints?|feedback|queries|contact|"
            r"address|executive|regd|office|at|see|above|below|pack|panel|please|refer)\b",
            " ",
            text,
            flags=re.IGNORECASE,
        )
        alpha_chars = re.findall(r"[A-Za-z]", stripped)
        if len(alpha_chars) < 3:
            return False
        # Reject pure date/batch text pretending to be manufacturer
        if re.fullmatch(r"[\d\s./:\-]+", stripped.strip()):
            return False
        return True

    def _parse_comparable_date(self, val: str) -> Optional[tuple]:
        """Parse calendar dates to (year, month, day) for chronological ordering only."""
        if not val:
            return None
        s = val.strip().lower()
        if re.search(r"\b(?:months?|days?|years?)\b", s):
            return None
        toks = [t for t in re.split(r"[^a-z0-9]+", s) if t]

        def _norm_y(tok: str) -> Optional[int]:
            if not tok.isdigit():
                return None
            if len(tok) == 2:
                return 2000 + int(tok)
            if len(tok) == 4:
                return int(tok)
            return None

        def _norm_m(tok: str) -> Optional[int]:
            if tok.isdigit():
                m = int(tok)
                return m if 1 <= m <= 12 else None
            return self._MONTH_NAME_MAP.get(tok)

        if len(toks) >= 3:
            a, b, c = toks[0], toks[1], toks[2]
            if a.isdigit() and len(a) == 4:
                m, d = _norm_m(b), (int(c) if c.isdigit() else None)
                if m and d and 1 <= d <= 31:
                    return (int(a), m, d)
            y = _norm_y(c)
            m = _norm_m(b)
            d = int(a) if a.isdigit() else None
            if y and m and d and 1 <= d <= 31:
                return (y, m, d)
        if len(toks) >= 2:
            a, b = toks[0], toks[1]
            if a.isdigit() and len(a) == 4:
                m = _norm_m(b)
                if m:
                    return (int(a), m, 15)
            y = _norm_y(b)
            m = _norm_m(a)
            if y and m:
                return (y, m, 15)
        return None

    def extract_from_spans(self, ocr_spans: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Processes OCR spans and extracts typed Legal Metrology declarations.
        """
        extracted_declarations: List[Dict[str, Any]] = []
        found_fields: Dict[str, float] = {}
        has_explicit_mrp = False
        has_explicit_net_qty = False

        spans_clean: List[str] = [
            self._deglue_ocr_text(self._clean_inkjet_text(s.get("text", "").strip()))
            if s.get("text", "").strip()
            else ""
            for s in ocr_spans
        ]
        nutrition_excluded_indices = self._build_nutrition_excluded_indices(spans_clean, ocr_spans)
        # Also mark bare decimals right below/next to an explicit USP header span (e.g. "PER g")
        usp_adjacent_indices = set()
        for i, txt in enumerate(spans_clean):
            if txt and self._USP_LINE_RE.search(txt):
                usp_adjacent_indices.add(i)
                for j in range(i + 1, min(i + 3, len(spans_clean))):
                    if re.fullmatch(r"(?:rs\.?|inr|₹)?\s*[0-9]+(?:\.[0-9]{1,4})?", spans_clean[j], re.IGNORECASE):
                        usp_adjacent_indices.add(j)

        # Pre-scan: Check if any span in the entire document explicitly mentions taxes inclusive
        doc_has_taxes_inclusive = any(bool(self.TAXES_INCL_PATTERN.search(t)) for t in spans_clean)

        # Track indices where MRP/Date/Batch anchors were detected
        mrp_span_indices: List[int] = []
        batch_span_indices: List[int] = []
        mfg_anchor_indices: List[int] = []
        expiry_anchor_indices: List[int] = []
        inline_mfg_indices = set()
        inline_exp_indices = set()

        for idx, span in enumerate(ocr_spans):
            raw_text = span.get("text", "").strip()
            bbox = span.get("bbox", [])
            confidence = float(span.get("confidence", 0.9))
            image_id = span.get("image_id")

            if not raw_text:
                continue

            text = spans_clean[idx]

            # Check Composite MRP + USP pattern (e.g. 170.00(Rs.0.85/g))
            comp_match = self.COMPOSITE_MRP_USP_PATTERN.search(text)
            if comp_match:
                mrp_amt = comp_match.group(1)
                usp_amt = comp_match.group(2)
                usp_unit = comp_match.group(3).lower()
                has_taxes = bool(self.TAXES_INCL_PATTERN.search(text)) or doc_has_taxes_inclusive
                if "mrp" not in found_fields or not has_explicit_mrp:
                    extracted_declarations.append({
                        "field_name": "mrp",
                        "detected_value": raw_text,
                        "normalized_value": f"₹ {float(mrp_amt):.2f}" + (" (Incl. of all taxes)" if has_taxes else " (Taxes note missing)"),
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX_COMPOSITE",
                        "has_tax_inclusive": has_taxes,
                        "numeric_value": float(mrp_amt)
                    })
                    found_fields["mrp"] = confidence
                    has_explicit_mrp = True
                if "unit_sale_price" not in found_fields:
                    extracted_declarations.append({
                        "field_name": "unit_sale_price",
                        "detected_value": raw_text,
                        "normalized_value": f"₹ {usp_amt} / {usp_unit}",
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX_COMPOSITE",
                        "price": float(usp_amt),
                        "unit": usp_unit
                    })
                    found_fields["unit_sale_price"] = confidence

            # Check if this span is a Unit Sale Price (USP) line or nutrition-table line
            is_usp_line = bool(
                idx in usp_adjacent_indices or
                self.UNIT_SALE_PRICE_PATTERN.search(text) or
                self._USP_LINE_RE.search(text)
            )
            is_nutrition_line = idx in nutrition_excluded_indices

            # Check if this span is a pure batch/lot line or pure quantity line
            is_pure_batch_or_qty = bool(
                any(text.lower().startswith(b) for b in ["batch no", "b.no", "b. no", "lot no", "pwm reg"]) or
                re.search(r"^([0-9]+(?:\.[0-9]+)?\s*(?:g|gm|kg|ml|l|litre|cm|mm|n|units?|pcs?)|3nx[0-9]+g=)$", text.replace(" ", ""), re.IGNORECASE)
            )

            # -----------------------------------------------------------------
            # 1. Check Unit Sale Price (USP) first to prevent USP numbers from being confused with MRP
            # -----------------------------------------------------------------
            if is_usp_line and "unit_sale_price" not in found_fields:
                usp_match = self.UNIT_SALE_PRICE_PATTERN.search(text)
                if usp_match:
                    price = usp_match.group(1)
                    unit = usp_match.group(2).lower()
                    extracted_declarations.append({
                        "field_name": "unit_sale_price",
                        "detected_value": raw_text,
                        "normalized_value": f"₹ {price} / {unit}",
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX",
                        "price": float(price),
                        "unit": unit
                    })
                    found_fields["unit_sale_price"] = confidence

            # -----------------------------------------------------------------
            # 2. Check MRP (Explicit pattern, Standalone Rs/₹/20/-, Multi-line lookahead)
            # -----------------------------------------------------------------
            if not is_usp_line and not is_nutrition_line and not is_pure_batch_or_qty:
                # 2a. Explicit MRP keyword match (e.g. MRP Rs. 149.00 or MRP ₹ 20)
                explicit_match = self.EXPLICIT_MRP_PATTERN.search(text)
                if explicit_match:
                    raw_amount = explicit_match.group(1)
                    if float(raw_amount) > 0:
                        has_taxes = bool(self.TAXES_INCL_PATTERN.search(text)) or doc_has_taxes_inclusive
                        normalized = f"₹ {float(raw_amount):.2f}" + (" (Incl. of all taxes)" if has_taxes else " (Taxes note missing)")
                        
                        if "mrp" in found_fields and not has_explicit_mrp:
                            extracted_declarations = [d for d in extracted_declarations if d["field_name"] != "mrp"]
                        
                        if "mrp" not in found_fields or not has_explicit_mrp:
                            extracted_declarations.append({
                                "field_name": "mrp",
                                "detected_value": raw_text,
                                "normalized_value": normalized,
                                "confidence": confidence,
                                "bbox": bbox,
                                "image_id": image_id,
                                "extraction_method": "REGEX",
                                "has_tax_inclusive": has_taxes,
                                "numeric_value": float(raw_amount)
                            })
                            found_fields["mrp"] = confidence
                            has_explicit_mrp = True
                            mrp_span_indices.append(idx)

                # 2b. Standalone Currency/Rupee match (e.g. Rs 20, ₹20, 20/-, Rs.. 175.00)
                elif "mrp" not in found_fields:
                    for pat in self.CURRENCY_MRP_PATTERNS:
                        curr_match = pat.search(text)
                        if curr_match:
                            raw_amount = curr_match.group(1)
                            # Guard: if amount is 0, skip
                            if float(raw_amount) > 0:
                                has_taxes = bool(self.TAXES_INCL_PATTERN.search(text)) or doc_has_taxes_inclusive
                                normalized = f"₹ {float(raw_amount):.2f}" + (" (Incl. of all taxes)" if has_taxes else " (Taxes note missing)")
                                extracted_declarations.append({
                                    "field_name": "mrp",
                                    "detected_value": raw_text,
                                    "normalized_value": normalized,
                                    "confidence": confidence,
                                    "bbox": bbox,
                                    "image_id": image_id,
                                    "extraction_method": "REGEX_CURRENCY",
                                    "has_tax_inclusive": has_taxes,
                                    "numeric_value": float(raw_amount)
                                })
                                found_fields["mrp"] = confidence
                                mrp_span_indices.append(idx)
                                break

                # 2c. Guarded Multi-line MRP lookahead: Line has MRP/Rs header without number
                if "mrp" not in found_fields:
                    if any(k in text.lower() for k in ["mrp", "m.r.p", "retail price", "rsp"]):
                        mrp_span_indices.append(idx)
                        if idx + 1 < len(ocr_spans) and (idx + 1) not in nutrition_excluded_indices and (idx + 1) not in usp_adjacent_indices:
                            next_span = ocr_spans[idx + 1]
                            next_t = spans_clean[idx + 1]
                            is_barrier = any(next_t.lower().startswith(b) for b in self.HEADER_BARRIERS)
                            if not is_barrier and not self._USP_LINE_RE.search(next_t):
                                num_match = re.search(r"^(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/-)?$", next_t, re.IGNORECASE)
                                if num_match and num_match.group(1) and float(num_match.group(1)) > 0:
                                    raw_amount = num_match.group(1)
                                    combined_text = f"{raw_text} {next_span.get('text', '')}".strip()
                                    has_taxes = bool(self.TAXES_INCL_PATTERN.search(combined_text)) or doc_has_taxes_inclusive
                                    normalized = f"₹ {float(raw_amount):.2f}" + (" (Incl. of all taxes)" if has_taxes else " (Taxes note missing)")
                                    extracted_declarations.append({
                                        "field_name": "mrp",
                                        "detected_value": combined_text,
                                        "normalized_value": normalized,
                                        "confidence": confidence,
                                        "bbox": bbox or next_span.get("bbox", []),
                                        "image_id": image_id,
                                        "extraction_method": "REGEX_LOOKAHEAD",
                                        "has_tax_inclusive": has_taxes,
                                        "numeric_value": float(raw_amount)
                                    })
                                    found_fields["mrp"] = confidence
                                    has_explicit_mrp = True

            # -----------------------------------------------------------------
            # 3. Check Net Quantity (with multi-line aggregation & nutrition guard)
            # -----------------------------------------------------------------
            if not is_nutrition_line and not is_usp_line:
                combined_q_text = text
                if any(text.lower().startswith(p) for p in ["net", "amox", "approx", "content", "quantity", "weight", "qty"]) and idx + 1 < len(ocr_spans):
                    for ahead_idx in range(idx + 1, min(idx + 4, len(ocr_spans))):
                        if ahead_idx in nutrition_excluded_indices:
                            break
                        ahead_t = spans_clean[ahead_idx]
                        if self._SECTION_STOP_RE.search(ahead_t) and not re.match(r"^[0-9]+", ahead_t):
                            break
                        combined_q_text += f" {ahead_t}"

                for pat_idx, pat in enumerate(self.NET_QTY_PATTERNS):
                    is_explicit_pat = pat_idx < 2
                    if has_explicit_net_qty and not is_explicit_pat:
                        continue
                    match = pat.search(combined_q_text)
                    if match:
                        qty_num = match.group(1)
                        int_part = qty_num.split(".")[0]
                        if len(int_part) > 5 or float(qty_num) <= 0:
                            continue
                        unit_str = match.group(2).lower()
                        norm_unit = self._normalize_unit(unit_str)
                        should_accept = (
                            "net_quantity" not in found_fields
                            or (is_explicit_pat and not has_explicit_net_qty)
                            or ((is_explicit_pat == has_explicit_net_qty) and found_fields.get("net_quantity", 0.0) < confidence)
                        )
                        if should_accept:
                            if "net_quantity" in found_fields:
                                extracted_declarations = [d for d in extracted_declarations if d["field_name"] != "net_quantity"]
                            normalized = f"{qty_num} {norm_unit}"
                            extracted_declarations.append({
                                "field_name": "net_quantity",
                                "detected_value": combined_q_text.strip(),
                                "normalized_value": normalized,
                                "confidence": confidence,
                                "bbox": bbox,
                                "image_id": image_id,
                                "extraction_method": "REGEX",
                                "quantity": float(qty_num),
                                "unit": norm_unit
                            })
                            found_fields["net_quantity"] = confidence
                            if is_explicit_pat:
                                has_explicit_net_qty = True
                            break

            # -----------------------------------------------------------------
            # 4. Check Dates (Mfg / Expiry explicitly by pattern type)
            # -----------------------------------------------------------------
            for pat in self.MFG_DATE_PATTERNS:
                match = pat.search(text)
                if match and "manufacturing_date" not in found_fields:
                    date_val = match.group(1).strip()
                    extracted_declarations.append({
                        "field_name": "manufacturing_date",
                        "detected_value": raw_text,
                        "normalized_value": date_val,
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX"
                    })
                    found_fields["manufacturing_date"] = confidence
                    inline_mfg_indices.add(idx)

            for pat in self.EXPIRY_DATE_PATTERNS:
                match = pat.search(text)
                if match and "expiry_date" not in found_fields:
                    date_val = match.group(1).strip()
                    extracted_declarations.append({
                        "field_name": "expiry_date",
                        "detected_value": raw_text,
                        "normalized_value": date_val,
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX"
                    })
                    found_fields["expiry_date"] = confidence
                    inline_exp_indices.add(idx)

            if re.search(r"\b(?:mfd|mfg(?:\.?\s*on|\s*date)?|pkd|packed|pkg|date\s*of\s*(?:mfg|manufactur(?:e|ing)|pkg|packag(?:e|ing))|mfg\.?\s*month)\b", text, re.IGNORECASE):
                mfg_anchor_indices.append(idx)
            if re.search(r"\b(?:best\s*before|use[\s-]*by|useby|exp(?:iry)?\.?\s*(?:date)?|date\s*of\s*expiry|bb)\b", text, re.IGNORECASE) and "below4c" not in text.lower().replace(" ", ""):
                expiry_anchor_indices.append(idx)

            # Track Batch / Mfd markers for multi-line lookahead
            if any(k in text.lower() for k in ["batch", "mfd", "mfg", "use by", "useby", "pkd", "b.no", "b. no", "lot no", "lotno"]):
                batch_span_indices.append(idx)

            # -----------------------------------------------------------------
            # 5. Check Manufacturer / Packer (cue-header lookahead + payload guard)
            # -----------------------------------------------------------------
            if "manufacturer" not in found_fields:
                for pat in self.MFG_PATTERNS:
                    match = pat.search(text)
                    if match:
                        mfg_val = re.sub(r"^[,:\s\-\&]+", "", match.group(1)).strip()
                        combined_mfg = [mfg_val] if mfg_val else []
                        for next_idx in range(idx + 1, min(idx + 5, len(ocr_spans))):
                            next_t = spans_clean[next_idx]
                            if not next_t:
                                break
                            if self._SECTION_STOP_RE.search(next_t):
                                break
                            # Stop if we encounter standalone contact/date/price lines unrelated to entity name
                            if self._EMAIL_OR_URL_RE.search(next_t) or re.match(r"^(?:rs\.?|₹|\+91|1800)", next_t, re.IGNORECASE):
                                break
                            if len(next_t) > 2:
                                combined_mfg.append(next_t)

                        final_mfg = ", ".join(p for p in combined_mfg if p).strip(", ")
                        if self._is_valid_manufacturer_payload(final_mfg):
                            extracted_declarations.append({
                                "field_name": "manufacturer",
                                "detected_value": final_mfg,
                                "normalized_value": final_mfg,
                                "confidence": confidence,
                                "bbox": bbox,
                                "image_id": image_id,
                                "extraction_method": "REGEX"
                            })
                            found_fields["manufacturer"] = confidence
                        break

            # -----------------------------------------------------------------
            # 6. Check Country of Origin
            # -----------------------------------------------------------------
            if "country_of_origin" not in found_fields:
                match = self.COUNTRY_PATTERNS[0].search(text)
                if match:
                    coo = match.group(1).strip()
                    extracted_declarations.append({
                        "field_name": "country_of_origin",
                        "detected_value": raw_text,
                        "normalized_value": coo,
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX"
                    })
                    found_fields["country_of_origin"] = confidence

            # -----------------------------------------------------------------
            # 7. Check Consumer Care (multi-line lookahead + contact payload validation)
            # -----------------------------------------------------------------
            if "consumer_care" not in found_fields:
                for pat_idx, pat in enumerate(self.CONSUMER_CARE_PATTERNS):
                    match = pat.search(text)
                    if match:
                        care_parts: List[str] = []
                        tail_val = re.sub(r"^[,:\s\-\&]+", "", match.group(1) if match.lastindex else "").strip()
                        if pat_idx == 0 and tail_val:
                            care_parts.append(tail_val)
                        elif pat_idx == 0:
                            care_parts.append(text)
                        else:
                            care_parts.append(text)

                        joined = " ".join(care_parts)
                        # Always inspect following lines if cue header has no contact signal yet (or lacks email/phone)
                        if pat_idx == 0 or not self._has_contact_signal(joined):
                            for next_idx in range(idx + 1, min(idx + 6, len(ocr_spans))):
                                next_t = spans_clean[next_idx]
                                if not next_t:
                                    break
                                if self._SECTION_STOP_RE.search(next_t) and not any(
                                    k in next_t.lower() for k in ("consumer", "customer", "care", "feedback", "complaint", "toll", "helpline", "email", "e-mail", "website", "phone", "tel")
                                ):
                                    break
                                care_parts.append(next_t)
                                if self._has_contact_signal(" ".join(care_parts)) and len(care_parts) >= 2:
                                    # Check one extra adjacent line in case both phone and email sit on consecutive lines
                                    if next_idx + 1 < len(ocr_spans):
                                        peek_t = spans_clean[next_idx + 1]
                                        if self._has_contact_signal(peek_t) and not self._SECTION_STOP_RE.search(peek_t):
                                            care_parts.append(peek_t)
                                    break

                        care_info = ", ".join(p for p in care_parts if p).strip(", ")
                        if self._has_contact_signal(care_info):
                            extracted_declarations.append({
                                "field_name": "consumer_care",
                                "detected_value": care_info,
                                "normalized_value": care_info,
                                "confidence": confidence,
                                "bbox": bbox,
                                "image_id": image_id,
                                "extraction_method": "REGEX"
                            })
                            found_fields["consumer_care"] = confidence
                        break

            # -----------------------------------------------------------------
            # 8. Check Generic Name / Ingredients (with lookahead)
            # -----------------------------------------------------------------
            if "generic_name" not in found_fields:
                match = self.GENERIC_NAME_PATTERNS[0].search(text)
                if match:
                    raw_gname = match.group(1).strip().lstrip(":").strip()
                    if not raw_gname and idx + 1 < len(ocr_spans):
                        raw_gname = ocr_spans[idx + 1].get("text", "").strip()

                    if raw_gname:
                        clean_name = re.split(r"[\(;,%]", raw_gname)[0].strip()
                        gname = clean_name if len(clean_name) > 2 else raw_gname
                        extracted_declarations.append({
                            "field_name": "generic_name",
                            "detected_value": raw_text if raw_text != "INGREDIENTS:" else f"INGREDIENTS: {gname}",
                            "normalized_value": gname,
                            "confidence": confidence,
                            "bbox": bbox,
                            "image_id": image_id,
                            "extraction_method": "REGEX"
                        })
                        found_fields["generic_name"] = confidence

            # -----------------------------------------------------------------
            # 9. Check FSSAI 14-Digit Licence Number
            # -----------------------------------------------------------------
            if "fssai_license" not in found_fields:
                compact_t = text.replace(" ", "")
                for f_pat in self.FSSAI_PATTERNS:
                    f_match = f_pat.search(compact_t)
                    if f_match:
                        lic_no = f_match.group(1)
                        if len(lic_no) == 14:
                            extracted_declarations.append({
                                "field_name": "fssai_license",
                                "detected_value": raw_text,
                                "normalized_value": f"FSSAI Lic. No. {lic_no}",
                                "confidence": confidence,
                                "bbox": bbox,
                                "image_id": image_id,
                                "extraction_method": "REGEX",
                                "license_number": lic_no
                            })
                            found_fields["fssai_license"] = confidence
                            break

            # -----------------------------------------------------------------
            # 10. Check Indian 6-Digit PIN Code
            # -----------------------------------------------------------------
            if "pin_code" not in found_fields:
                pin_match = self.PIN_CODE_PATTERN.search(text)
                if pin_match:
                    pin_val = pin_match.group(1)
                    extracted_declarations.append({
                        "field_name": "pin_code",
                        "detected_value": raw_text,
                        "normalized_value": pin_val,
                        "confidence": confidence,
                        "bbox": bbox,
                        "image_id": image_id,
                        "extraction_method": "REGEX"
                    })
                    found_fields["pin_code"] = confidence

            # -----------------------------------------------------------------
            # 11. Check Vegetarian / Non-Vegetarian Mark
            # -----------------------------------------------------------------
            if "veg_status" not in found_fields:
                for v_status, v_pat in self.VEG_STATUS_PATTERNS:
                    if v_pat.search(text):
                        extracted_declarations.append({
                            "field_name": "veg_status",
                            "detected_value": raw_text,
                            "normalized_value": v_status,
                            "confidence": confidence,
                            "bbox": bbox,
                            "image_id": image_id,
                            "extraction_method": "REGEX"
                        })
                        found_fields["veg_status"] = confidence
                        break

        # ---------------------------------------------------------------------
        # Post-Pass 1: Standalone Dates & Cross-Span Anchor Pairing (Mfg / Expiry)
        # ---------------------------------------------------------------------
        standalone_date_hits: List[Dict[str, Any]] = []
        for s_idx, s in enumerate(ocr_spans):
            t = spans_clean[s_idx]
            if not t:
                continue
            raw_t = s.get("text", "").strip()
            for d_pat in self.STANDALONE_DATE_PATTERNS:
                d_match = d_pat.search(t)
                if d_match:
                    date_val = d_match.group(1).strip()
                    standalone_date_hits.append({
                        "idx": s_idx,
                        "value": date_val,
                        "parsed": self._parse_comparable_date(date_val),
                        "raw": raw_t,
                        "conf": float(s.get("confidence", 0.90)),
                        "bbox": s.get("bbox", []),
                        "image_id": s.get("image_id"),
                    })
                    break

        def _bbox_dist(b1: List[float], b2: List[float]) -> float:
            if len(b1) == 4 and len(b2) == 4:
                cx1, cy1 = (b1[0] + b1[2]) / 2.0, (b1[1] + b1[3]) / 2.0
                cx2, cy2 = (b2[0] + b2[2]) / 2.0, (b2[1] + b2[3]) / 2.0
                return ((cx1 - cx2) ** 2 + (cy1 - cy2) ** 2) ** 0.5
            return 1e9

        def _pair_score(a_idx: int, hit: Dict[str, Any], allow_before: bool = False) -> Optional[float]:
            a_bbox = ocr_spans[a_idx].get("bbox", [])
            dist = _bbox_dist(a_bbox, hit["bbox"])
            idx_diff = hit["idx"] - a_idx
            abs_diff = abs(idx_diff)
            in_range = (dist < 480) or (abs_diff <= 4 if allow_before else 0 <= idx_diff <= 4)
            if not in_range:
                return None
            return dist if dist < 600 else (abs_diff * 150.0)

        used_date_indices = set(inline_mfg_indices | inline_exp_indices)

        # Joint pairing when BOTH Mfg and Expiry need cross-span assignment
        if (
            "manufacturing_date" not in found_fields
            and "expiry_date" not in found_fields
            and mfg_anchor_indices
            and expiry_anchor_indices
            and len(standalone_date_hits) >= 2
        ):
            best_joint = None
            best_joint_rank = (2, 1e9)  # (0 if chronologically valid else 1, total_dist)
            for h_m in standalone_date_hits:
                if h_m["idx"] in used_date_indices:
                    continue
                m_cands = [(_pair_score(a, h_m, allow_before=False), a) for a in mfg_anchor_indices]
                m_cands = [c for c in m_cands if c[0] is not None]
                if not m_cands:
                    continue
                sc_m, anc_m = min(m_cands, key=lambda x: x[0])
                for h_e in standalone_date_hits:
                    if h_e["idx"] == h_m["idx"] or h_e["idx"] in used_date_indices:
                        continue
                    e_cands = [(_pair_score(a, h_e, allow_before=True), a) for a in expiry_anchor_indices]
                    e_cands = [c for c in e_cands if c[0] is not None]
                    if not e_cands:
                        continue
                    sc_e, anc_e = min(e_cands, key=lambda x: x[0])
                    chrono_bad = 0
                    if h_m["parsed"] is not None and h_e["parsed"] is not None and h_m["parsed"] > h_e["parsed"]:
                        chrono_bad = 1
                    rank = (chrono_bad, sc_m + sc_e)
                    if rank < best_joint_rank:
                        best_joint_rank = rank
                        best_joint = (anc_m, h_m, anc_e, h_e)

            if best_joint is not None:
                anc_m, h_m, anc_e, h_e = best_joint
                extracted_declarations.append({
                    "field_name": "manufacturing_date",
                    "detected_value": f"{ocr_spans[anc_m].get('text', '')} -> {h_m['raw']}".strip(),
                    "normalized_value": h_m["value"],
                    "confidence": h_m["conf"],
                    "bbox": h_m["bbox"],
                    "image_id": h_m["image_id"],
                    "extraction_method": "DATE_ANCHOR_JOINT_PROXIMITY",
                })
                found_fields["manufacturing_date"] = h_m["conf"]
                used_date_indices.add(h_m["idx"])

                extracted_declarations.append({
                    "field_name": "expiry_date",
                    "detected_value": f"{ocr_spans[anc_e].get('text', '')} -> {h_e['raw']}".strip(),
                    "normalized_value": h_e["value"],
                    "confidence": h_e["conf"],
                    "bbox": h_e["bbox"],
                    "image_id": h_e["image_id"],
                    "extraction_method": "EXPIRY_ANCHOR_JOINT_PROXIMITY",
                })
                found_fields["expiry_date"] = h_e["conf"]
                used_date_indices.add(h_e["idx"])

        # Match Mfg anchors to nearest spatially close / sequential date span
        if "manufacturing_date" not in found_fields and mfg_anchor_indices and standalone_date_hits:
            existing_exp_dt = None
            for d in extracted_declarations:
                if d["field_name"] == "expiry_date":
                    existing_exp_dt = self._parse_comparable_date(d["normalized_value"])
                    break
            best_hit = None
            best_rank = (2, 1e9)
            best_anchor = None
            for a_idx in mfg_anchor_indices:
                for hit in standalone_date_hits:
                    if hit["idx"] in used_date_indices:
                        continue
                    sc = _pair_score(a_idx, hit, allow_before=False)
                    if sc is None:
                        continue
                    chrono_bad = 1 if (existing_exp_dt and hit["parsed"] and hit["parsed"] > existing_exp_dt) else 0
                    rank = (chrono_bad, sc)
                    if rank < best_rank:
                        best_rank = rank
                        best_hit = hit
                        best_anchor = a_idx
            if best_hit:
                extracted_declarations.append({
                    "field_name": "manufacturing_date",
                    "detected_value": f"{ocr_spans[best_anchor].get('text', '')} -> {best_hit['raw']}".strip(),
                    "normalized_value": best_hit["value"],
                    "confidence": best_hit["conf"],
                    "bbox": best_hit["bbox"],
                    "image_id": best_hit["image_id"],
                    "extraction_method": "DATE_ANCHOR_PROXIMITY",
                })
                found_fields["manufacturing_date"] = best_hit["conf"]
                used_date_indices.add(best_hit["idx"])

        # Match Expiry anchors to remaining unused date spans (respecting chronology mfg <= exp)
        if "expiry_date" not in found_fields and expiry_anchor_indices and standalone_date_hits:
            existing_mfg_dt = None
            for d in extracted_declarations:
                if d["field_name"] == "manufacturing_date":
                    existing_mfg_dt = self._parse_comparable_date(d["normalized_value"])
                    break
            candidates = [h for h in standalone_date_hits if h["idx"] not in used_date_indices] or standalone_date_hits
            best_hit = None
            best_rank = (2, 1e9)
            best_anchor = None
            for a_idx in expiry_anchor_indices:
                for hit in candidates:
                    if hit["idx"] in used_date_indices and len(candidates) > 1:
                        continue
                    sc = _pair_score(a_idx, hit, allow_before=True)
                    if sc is None:
                        continue
                    chrono_bad = 1 if (existing_mfg_dt and hit["parsed"] and hit["parsed"] < existing_mfg_dt) else 0
                    rank = (chrono_bad, sc)
                    if rank < best_rank:
                        best_rank = rank
                        best_hit = hit
                        best_anchor = a_idx
            if best_hit and best_hit["idx"] not in used_date_indices:
                extracted_declarations.append({
                    "field_name": "expiry_date",
                    "detected_value": f"{ocr_spans[best_anchor].get('text', '')} -> {best_hit['raw']}".strip(),
                    "normalized_value": best_hit["value"],
                    "confidence": best_hit["conf"],
                    "bbox": best_hit["bbox"],
                    "image_id": best_hit["image_id"],
                    "extraction_method": "EXPIRY_ANCHOR_PROXIMITY",
                })
                found_fields["expiry_date"] = best_hit["conf"]
                used_date_indices.add(best_hit["idx"])

        # Fallback standalone manufacturing_date from unused date hits (prefer earliest calendar date <= expiry)
        if "manufacturing_date" not in found_fields:
            existing_exp_dt = None
            for d in extracted_declarations:
                if d["field_name"] == "expiry_date":
                    existing_exp_dt = self._parse_comparable_date(d["normalized_value"])
                    break
            avail = [h for h in standalone_date_hits if h["idx"] not in used_date_indices]
            if existing_exp_dt is not None:
                avail = [h for h in avail if h["parsed"] is None or h["parsed"] <= existing_exp_dt]
            avail.sort(key=lambda h: (h["parsed"] is None, h["parsed"] or (9999, 12, 31), h["idx"]))
            if avail:
                hit = avail[0]
                extracted_declarations.append({
                    "field_name": "manufacturing_date",
                    "detected_value": hit["raw"],
                    "normalized_value": hit["value"],
                    "confidence": hit["conf"],
                    "bbox": hit["bbox"],
                    "image_id": hit["image_id"],
                    "extraction_method": "STANDALONE_DATE_HEURISTIC"
                })
                found_fields["manufacturing_date"] = hit["conf"]
                used_date_indices.add(hit["idx"])

        # Chronological sanity check: if both mfg and expiry are calendar dates with mfg > expiry, swap
        mfg_decl = next((d for d in extracted_declarations if d["field_name"] == "manufacturing_date"), None)
        exp_decl = next((d for d in extracted_declarations if d["field_name"] == "expiry_date"), None)
        if mfg_decl and exp_decl:
            mfg_dt = self._parse_comparable_date(mfg_decl.get("normalized_value", ""))
            exp_dt = self._parse_comparable_date(exp_decl.get("normalized_value", ""))
            if mfg_dt is not None and exp_dt is not None and mfg_dt > exp_dt:
                for key in ("detected_value", "normalized_value", "confidence", "bbox", "image_id"):
                    mfg_decl[key], exp_decl[key] = exp_decl.get(key), mfg_decl.get(key)

        # Post-Pass 1b: MRP proximity fallback when MRP header span found without price on same line
        if "mrp" not in found_fields and mrp_span_indices:
            for m_idx in mrp_span_indices:
                m_bbox = ocr_spans[m_idx].get("bbox", [])
                for s_idx, span in enumerate(ocr_spans):
                    if s_idx in nutrition_excluded_indices or s_idx in usp_adjacent_indices:
                        continue
                    if abs(s_idx - m_idx) > 6 and _bbox_dist(m_bbox, span.get("bbox", [])) > 420:
                        continue
                    t_clean = spans_clean[s_idx]
                    if self._USP_LINE_RE.search(t_clean):
                        continue
                    if re.search(r"(?:date|pkg|pkd|use\s*by|exp|batch|lot|g$|kg$|ml$|%|:)", t_clean, re.IGNORECASE):
                        continue
                    pm = re.match(r"^(?:rs\.?|₹)?\s*([0-9]{2,4}(?:\.[0-9]{1,2})?)\s*(?:/-)?$", t_clean, re.IGNORECASE)
                    if pm:
                        amt = float(pm.group(1))
                        if 5.0 <= amt <= 5000.0 and not (2020 <= amt <= 2035):
                            extracted_declarations.append({
                                "field_name": "mrp",
                                "detected_value": f"{ocr_spans[m_idx].get('text', '')} -> {span.get('text', '')}".strip(),
                                "normalized_value": f"₹ {amt:.2f}" + (" (Incl. of all taxes)" if doc_has_taxes_inclusive else " (Taxes note missing)"),
                                "confidence": float(span.get("confidence", 0.90)),
                                "bbox": span.get("bbox", []),
                                "image_id": span.get("image_id"),
                                "extraction_method": "MRP_ANCHOR_PROXIMITY",
                                "has_tax_inclusive": doc_has_taxes_inclusive,
                                "numeric_value": amt,
                            })
                            found_fields["mrp"] = float(span.get("confidence", 0.90))
                            break
                if "mrp" in found_fields:
                    break

        # ---------------------------------------------------------------------
        # Post-Pass 2: Batch Header Lookahead & Fallback Inkjet Code Classification
        # ---------------------------------------------------------------------
        for b_idx in batch_span_indices:
            for next_idx in range(b_idx + 1, min(b_idx + 4, len(ocr_spans))):
                span = ocr_spans[next_idx]
                raw_t = span.get("text", "").strip()
                t = self._clean_inkjet_text(raw_t)
                if any(t.lower().startswith(p) for p in ["net", "mrp", "mfg", "manufactured", "marketed", "use by", "useby"]):
                    continue
                
                # Check for date in lookahead
                if "manufacturing_date" not in found_fields and next_idx not in used_date_indices:
                    for d_pat in self.STANDALONE_DATE_PATTERNS:
                        d_match = d_pat.search(t)
                        if d_match:
                            date_val = d_match.group(1).strip()
                            extracted_declarations.append({
                                "field_name": "manufacturing_date",
                                "detected_value": f"{ocr_spans[b_idx].get('text', '')} -> {raw_t}".strip(),
                                "normalized_value": date_val,
                                "confidence": float(span.get("confidence", 0.9)),
                                "bbox": span.get("bbox", []),
                                "image_id": span.get("image_id"),
                                "extraction_method": "BATCH_HEADER_LOOKAHEAD"
                            })
                            found_fields["manufacturing_date"] = 0.9
                            break
                
                # Check for batch_number in lookahead
                if "batch_number" not in found_fields and len(raw_t) >= 2:
                    extracted_declarations.append({
                        "field_name": "batch_number",
                        "detected_value": f"{ocr_spans[b_idx].get('text', '')} -> {raw_t}".strip(),
                        "normalized_value": raw_t,
                        "confidence": float(span.get("confidence", 0.92)),
                        "bbox": span.get("bbox", []),
                        "image_id": span.get("image_id"),
                        "extraction_method": "BATCH_INKJET_CODE"
                    })
                    found_fields["batch_number"] = 0.92
                    break

        return extracted_declarations

    def _normalize_unit(self, unit_raw: str) -> str:
        u = unit_raw.lower().strip()
        if u in ["g", "gm", "gms", "gram", "grams", "gg"]:
            return "g"
        if u in ["kg", "kgs", "kilogram", "kilograms"]:
            return "kg"
        if u in ["ml", "millilitre", "millilitres"]:
            return "ml"
        if u in ["l", "lt", "ltr", "litre", "litres"]:
            return "L"
        if u in ["m", "meter", "metre", "mtr"]:
            return "m"
        if u in ["cm", "centimetre", "centimeter"]:
            return "cm"
        if u in ["mm", "millimetre", "millimeter"]:
            return "mm"
        if u in ["n", "u", "unit", "units", "pc", "pcs", "piece", "pieces", "nos", "no"]:
            return "N"
        return u

    def merge_multi_view_declarations(
        self,
        declarations_by_image: List[Any],
        images_metadata: Optional[List[Dict[str, Any]]] = None
    ) -> List[Dict[str, Any]]:
        """
        Merges statutory declarations extracted across multiple views/images of the same product.
        - Preserves provenance (source image_id, surface_type, bbox).
        - Resolves conflicting duplicates by picking the highest confidence and most complete declaration.
        - Surfaces complementary details (e.g. manufacturer name from one image, PIN from another).
        """
        all_decls: List[Dict[str, Any]] = []
        for item in declarations_by_image:
            if isinstance(item, list):
                all_decls.extend(item)
            elif isinstance(item, dict):
                all_decls.append(item)

        meta_map: Dict[str, str] = {}
        if images_metadata:
            for m in images_metadata:
                mid = m.get("id") or m.get("image_id")
                if mid:
                    meta_map[str(mid)] = m.get("surface_type", "UNKNOWN")

        by_field: Dict[str, List[Dict[str, Any]]] = {}
        for d in all_decls:
            fn = d.get("field_name")
            if fn:
                img_id = d.get("image_id")
                if img_id and str(img_id) in meta_map and "surface_type" not in d:
                    d["surface_type"] = meta_map[str(img_id)]
                by_field.setdefault(fn, []).append(d)

        merged: List[Dict[str, Any]] = []
        for fn, candidates in by_field.items():
            candidates.sort(
                key=lambda c: (
                    float(c.get("confidence", 0.0)),
                    len(str(c.get("normalized_value", ""))),
                    1 if c.get("surface_type") == "FRONT" else 0
                ),
                reverse=True
            )
            best = dict(candidates[0])
            best["all_sources"] = [
                {
                    "image_id": c.get("image_id"),
                    "surface_type": c.get("surface_type"),
                    "detected_value": c.get("detected_value"),
                    "normalized_value": c.get("normalized_value"),
                    "confidence": c.get("confidence")
                }
                for c in candidates
            ]
            merged.append(best)

        return merged

    @staticmethod
    def evaluate_font_size_compliance(
        net_quantity_g: float,
        numeral_height_px: float,
        img_height_px: int,
        pack_height_mm: float = 180.0
    ) -> Dict[str, Any]:
        """
        Rule 7 Table Font-Size Readability Evaluation.
        Approximates numeral height in mm based on image resolution and known or standard pack height.
        Statutory minimum numeral height:
          <= 50g: 1.0 mm
          50g - 200g: 2.0 mm
          200g - 1000g: 4.0 mm
          > 1000g: 6.0 mm
        """
        if net_quantity_g <= 50.0:
            statutory_min_mm = 1.0
        elif net_quantity_g <= 200.0:
            statutory_min_mm = 2.0
        elif net_quantity_g <= 1000.0:
            statutory_min_mm = 4.0
        else:
            statutory_min_mm = 6.0

        mm_per_px = pack_height_mm / max(float(img_height_px), 1.0)
        approx_height_mm = round(numeral_height_px * mm_per_px, 2)
        is_compliant = approx_height_mm >= statutory_min_mm

        return {
            "statutory_min_height_mm": statutory_min_mm,
            "approx_numeral_height_mm": approx_height_mm,
            "is_compliant": is_compliant,
            "legal_reference": "Rule 7 Table 1, Legal Metrology (Packaged Commodities) Rules, 2011"
        }

declaration_extractor = DeclarationExtractor()
