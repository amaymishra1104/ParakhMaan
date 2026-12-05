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
        re.compile(r"(?:manufactured|mfd|packed|pkd|marketed|imported|bumjfactured|brand\s*owned)\s*(?:&|and|a)?\s*(?:packed|marketed|brand\s*owned)?\s*(?:by)?\s*[:.-]?\s*([^\n\r]+)", re.IGNORECASE),
        re.compile(r"(?:mfg\s*by|marketed\s*by|packed\s*by)\s*[:.-]?\s*([^\n\r]+)", re.IGNORECASE),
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

    def _clean_inkjet_text(self, text: str) -> str:
        """
        Cleans common OCR dot-matrix artifacts and ligatures.
        """
        t = text.replace('fi', '/').replace('fl', '/').replace('ß', 'B').replace('`', '')
        t = re.sub(r'([0-9])S(\.|$)', r'\g<1>5\2', t)
        t = re.sub(r'(\b[0-3]?[0-9]\s*)AU[38](\s*(?:20)?[2-3][0-9]\b)', r'\g<1>AUG\g<2>', t, flags=re.IGNORECASE)
        t = re.sub(r'(\b[0-3]?[0-9]\s*)803(\s*20[2-3][0-9]\b)', r'\g<1>AUG\g<2>', t, flags=re.IGNORECASE)
        return t

    def extract_from_spans(self, ocr_spans: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Processes OCR spans and extracts typed Legal Metrology declarations.
        """
        extracted_declarations: List[Dict[str, Any]] = []
        found_fields: Dict[str, float] = {}
        has_explicit_mrp = False

        # Pre-scan: Check if any span in the entire document explicitly mentions taxes inclusive
        doc_has_taxes_inclusive = any(bool(self.TAXES_INCL_PATTERN.search(s.get("text", ""))) for s in ocr_spans)

        # Track indices where MRP/Date/Batch anchors were detected
        mrp_span_indices: List[int] = []
        batch_span_indices: List[int] = []
        mfg_anchor_indices: List[int] = []
        expiry_anchor_indices: List[int] = []

        for idx, span in enumerate(ocr_spans):
            raw_text = span.get("text", "").strip()
            bbox = span.get("bbox", [])
            confidence = float(span.get("confidence", 0.9))
            image_id = span.get("image_id")

            if not raw_text:
                continue

            text = self._clean_inkjet_text(raw_text)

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

            # Check if this span is a Unit Sale Price (USP) line (e.g. Unit Sale Price: Rs. 0.15 / g)
            is_usp_line = bool(
                self.UNIT_SALE_PRICE_PATTERN.search(text) or 
                re.search(r"(?:unit\s*sale\s*price|u\.?s\.?p\.?|/\s*(?:g|gm|kg|ml|l|litre|piece|item|unit|u|n))\b", text, re.IGNORECASE)
            )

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
            if not is_usp_line and not is_pure_batch_or_qty:
                # 2a. Explicit MRP keyword match (e.g. MRP Rs. 149.00 or MRP ₹ 20)
                explicit_match = self.EXPLICIT_MRP_PATTERN.search(text)
                if explicit_match:
                    raw_amount = explicit_match.group(1)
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
                        if idx + 1 < len(ocr_spans):
                            next_span = ocr_spans[idx + 1]
                            next_t = self._clean_inkjet_text(next_span.get("text", "").strip())
                            is_barrier = any(next_t.lower().startswith(b) for b in self.HEADER_BARRIERS)
                            if not is_barrier:
                                num_match = re.search(r"^(?:rs\.?|inr|₹)?\s*([0-9]+(?:\.[0-9]{1,2})?)\s*(?:/-)?$", next_t, re.IGNORECASE)
                                if num_match and num_match.group(1):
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
            # 3. Check Net Quantity (with multi-line aggregation)
            # -----------------------------------------------------------------
            if "net_quantity" not in found_fields or found_fields.get("net_quantity", 0.0) < confidence:
                combined_q_text = text
                if any(text.lower().startswith(p) for p in ["net", "amox", "approx", "content", "quantity", "weight", "qty"]) and idx + 1 < len(ocr_spans):
                    for ahead_idx in range(idx + 1, min(idx + 4, len(ocr_spans))):
                        ahead_t = ocr_spans[ahead_idx].get("text", "").strip()
                        combined_q_text += f" {ahead_t}"

                for pat in self.NET_QTY_PATTERNS:
                    match = pat.search(combined_q_text)
                    if match:
                        qty_num = match.group(1)
                        unit_str = match.group(2).lower()
                        norm_unit = self._normalize_unit(unit_str)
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

            if re.search(r"\b(?:mfd|mfg(?:\.?\s*on|\s*date)?|pkd|packed|pkg|date\s*of\s*(?:mfg|manufactur(?:e|ing)|pkg|packag(?:e|ing))|mfg\.?\s*month)\b", text, re.IGNORECASE):
                mfg_anchor_indices.append(idx)
            if re.search(r"\b(?:best\s*before|use[\s-]*by|useby|exp(?:iry)?\.?\s*(?:date)?|date\s*of\s*expiry|bb)\b", text, re.IGNORECASE) and "below4c" not in text.lower().replace(" ", ""):
                expiry_anchor_indices.append(idx)

            # Track Batch / Mfd markers for multi-line lookahead
            if any(k in text.lower() for k in ["batch", "mfd", "mfg", "use by", "useby", "pkd", "b.no", "b. no", "lot no", "lotno"]):
                batch_span_indices.append(idx)

            # -----------------------------------------------------------------
            # 5. Check Manufacturer / Packer (with multiline aggregation)
            # -----------------------------------------------------------------
            if "manufacturer" not in found_fields:
                for pat in self.MFG_PATTERNS:
                    match = pat.search(text)
                    if match:
                        mfg_val = re.sub(r"^[,:\s\-\&]+", "", match.group(1)).strip()
                        combined_mfg = [mfg_val] if mfg_val else [raw_text.strip()]
                        for next_idx in range(idx + 1, min(idx + 4, len(ocr_spans))):
                            next_t = ocr_spans[next_idx].get("text", "").strip()
                            if any(k in next_t.lower() for k in ["ltd", "pvt", "road", "industrial", "kota", "nagar", "delhi", "mumbai", "india", "pvt.", "floor", "highway", "hw"]):
                                combined_mfg.append(next_t)
                            elif next_idx == idx + 1 and len(next_t) > 3 and not any(k in next_t.lower() for k in ["net", "mrp", "ingredients"]):
                                combined_mfg.append(next_t)

                        final_mfg = ", ".join(combined_mfg).strip(", ")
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
            # 7. Check Consumer Care
            # -----------------------------------------------------------------
            if "consumer_care" not in found_fields:
                for pat in self.CONSUMER_CARE_PATTERNS:
                    match = pat.search(text)
                    if match:
                        care_info = raw_text
                        extracted_declarations.append({
                            "field_name": "consumer_care",
                            "detected_value": raw_text,
                            "normalized_value": care_info.strip(),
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
            raw_t = s.get("text", "").strip()
            t = self._clean_inkjet_text(raw_t)
            for d_pat in self.STANDALONE_DATE_PATTERNS:
                d_match = d_pat.search(t)
                if d_match:
                    date_val = d_match.group(1).strip()
                    standalone_date_hits.append({
                        "idx": s_idx,
                        "value": date_val,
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

        used_date_indices = set()
        # Match Mfg anchors to nearest spatially close / sequential date span
        if "manufacturing_date" not in found_fields and mfg_anchor_indices and standalone_date_hits:
            best_hit = None
            best_score = 1e9
            best_anchor = None
            for a_idx in mfg_anchor_indices:
                a_bbox = ocr_spans[a_idx].get("bbox", [])
                for hit in standalone_date_hits:
                    dist = _bbox_dist(a_bbox, hit["bbox"])
                    idx_diff = abs(hit["idx"] - a_idx)
                    score = dist if dist < 600 else (idx_diff * 150.0)
                    if (dist < 480 or 0 <= hit["idx"] - a_idx <= 4) and score < best_score:
                        best_score = score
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

        # Match Expiry anchors to remaining unused date spans (spatially or second chronological date)
        if "expiry_date" not in found_fields and expiry_anchor_indices and standalone_date_hits:
            candidates = [h for h in standalone_date_hits if h["idx"] not in used_date_indices] or standalone_date_hits
            best_hit = None
            best_score = 1e9
            best_anchor = None
            for a_idx in expiry_anchor_indices:
                a_bbox = ocr_spans[a_idx].get("bbox", [])
                for hit in candidates:
                    if hit["idx"] in used_date_indices and len(candidates) > 1:
                        continue
                    dist = _bbox_dist(a_bbox, hit["bbox"])
                    idx_diff = abs(hit["idx"] - a_idx)
                    score = dist if dist < 600 else (idx_diff * 150.0)
                    if (dist < 480 or abs(hit["idx"] - a_idx) <= 4) and score < best_score:
                        best_score = score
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

        # Fallback standalone manufacturing_date ONLY from unused date hits
        if "manufacturing_date" not in found_fields:
            for hit in standalone_date_hits:
                if hit["idx"] in used_date_indices:
                    continue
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
                break

        # Post-Pass 1b: MRP proximity fallback when MRP header span found without price on same line
        if "mrp" not in found_fields and mrp_span_indices:
            for m_idx in mrp_span_indices:
                m_bbox = ocr_spans[m_idx].get("bbox", [])
                for s_idx, span in enumerate(ocr_spans):
                    if abs(s_idx - m_idx) > 6 and _bbox_dist(m_bbox, span.get("bbox", [])) > 420:
                        continue
                    t_clean = self._clean_inkjet_text(span.get("text", "").strip())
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
