# ParakhMaan Test-Set Failure & Confidence Analysis

**Analysis Scope & Constraints:** Read-only analysis of saved outputs from tag `final-test-result` ([user_eval_test_accurate.json](file:///c:/Users/Amay/Downloads/ParakhMaan-main/ParakhMaan-main/backend/storage/benchmarks/user_eval_test_accurate.json), [user_failure_gallery_test_accurate.html](file:///c:/Users/Amay/Downloads/ParakhMaan-main/ParakhMaan-main/backend/storage/benchmarks/user_failure_gallery_test_accurate.html), `backend/storage/benchmarks/user_failure_crops_test/`, [ocr_ground_truth_corrected.csv](file:///c:/Users/Amay/Downloads/ParakhMaan-main/ParakhMaan-main/dataset_user/ocr_ground_truth_corrected.csv), and pre-test saved [user_ocr_cache.json](file:///c:/Users/Amay/Downloads/ParakhMaan-main/ParakhMaan-main/backend/storage/benchmarks/user_ocr_cache.json)). No OCR or evaluation was re-run, and no code under `backend/app/` was modified.

- **Evaluated Test Set:** 60 random unseen photos (`seed=7`), `420` rows, `224` visible+readable cells (`221` STRICT-scoreable, `3` unscoreable).
- **Headline Result (STRICT, all cells):** Precision `0.414` [0.341, 0.491] (`67/162`; `TP=67, FP=95`), Recall `0.303` [0.246, 0.367] (`67/221`; `FN=154`), mean scan latency `8,251.3 ms`, $P_{95}$ `15,176.1 ms`.
- **Failure Tally in `user_eval_test_accurate.json`:** `169` entries across `WRONG_VALUE=83`, `MISSED_EXTRACTION=71`, `FALSE_POSITIVE_NOT_VISIBLE=12`, and `UNSCOREABLE_LABEL=3`.

---

## 1. Per-Field Root-Cause Breakdown (`169` STRICT Failure Entries)

Each failure entry in `user_eval_test_accurate.json` is mapped to one mutually exclusive root-cause category:

| Field | Total Fails | Text Not Read by OCR | Digits Misread | Wrong Span / Wrong Entity Extracted | Value Right, Label Has Alternatives / Extra Words | Format Mismatch | Other (Unscoreable GT) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `manufacturer` | **40** | 11 | 0 | 22 (`17` wrong + `5` FP not-vis) | 1 | 6 | 0 |
| `consumer_care` | **33** | 12 | 1 | 20 (`19` header-only + `1` FP not-vis) | 0 | 0 | 0 |
| `mrp` | **27** | 14 | 2 | 11 (`9` wrong num + `2` FP not-vis) | 0 | 0 | 0 |
| `manufacturing_date` | **20** | 10 | 2 | 7 (`6` swapped/wrong + `1` FP not-vis) | 0 | 0 | 1 |
| `expiry_date` | **19** | 14 | 1 | 2 | 0 | 1 | 1 |
| `net_quantity` | **17** | 3 | 0 | 13 (`10` nutrition/dim/barcode + `3` FP not-vis) | 0 | 0 | 1 |
| `fssai_license` | **13** | 7 | 1 | 5 | 0 | 0 | 0 |
| **Total** | **169** | **71 (42.0%)** | **7 (4.1%)** | **80 (47.3%)** | **1 (0.6%)** | **7 (4.1%)** | **3 (1.8%)** |

> **Core Diagnosis:** Nearly half (**47.3%**, `80/169`) of all STRICT failures occur **after OCR already read text cleanly** — the parser picked the wrong line/entity, stopped on a boilerplate cue header (`For Customer Complaints`, `Manufactured By:`), or pulled digits from a nutrition table or unit-sale-price column. Another **42.0%** (`71/169`) are missed reads (small print, specular glare, curved foil, or faint dot-matrix stamps).

---

### Deep Dives: Top Three Bottlenecks

#### A. `manufacturer` — STRICT `1/36` (`2.8%`) vs LENIENT `9/36` (`25.0%`) (`40` failures)
1. **Why 8 extra matches passed LENIENT (`9` vs `1`) but failed STRICT:**
   - **OCR word-glueing / format mismatch (`6` cases):** `BY:VARUNBEVERAGESLTD.` (`IMG_5453`), `ABBOTTHEALTHCAREPVT.LTD.` (`IMG_5459`), `NIVEAIndiaPvt.Ltd` (`IMG_5549`), `AGRAWALFAMILYFOODINDIA` (`IMG_5556`), `ITCLIMITED.` (`IMG_5646`), and 1-char typo `Shubhkar India Pvt. Ltd.` (`IMG_5537`). LENIENT matched via Python substring containment (`'varun' in 'by varunbeveragesltd'`) or generic token overlap (`india`, `pvt`, `ltd`), whereas STRICT requires separated distinctive non-generic tokens with `recall >= 0.6`.
   - **Label extra-word / partial match (`1` case):** `IMG_5645` extracted `'MARKETED BY&CUSTOMER, CAREEXECUTIVEADDRESS:, Avenue Supermarts Ltd.'` against `'Avenue Supermarts Ltd. Anjaneya CHS Limited'` (`2/4` distinctive tokens = `0.50 < 0.60` under STRICT).
   - **Partial generic overlap (`1` case):** `IMG_5467` extracted `'Das, Superfoods Private Limited'` against `'Das Foodtech Private Limited'` (`1/2 = 0.50` distinctive under STRICT, `3/4 = 0.75` under LENIENT because `Private` and `Limited` counted).
2. **Cue-header-only captures (`10+` cases):** Regex stopped on `'Manufactured By:'` (`IMG_5451`, `5586`, `5641`), `'MARKETED BY& CUSTOMER CARE, EXECUTIVEADDRESS:'` (`IMG_5543`), or matched adjacent lines (`'MFD.:, USEBY:'`, `'14/08/26'`, `'B.NO.:SEABOVE↑, EXPIRY36MONTHSFROMMANUFACTURED'`).
3. **Wrong company role (`2+` cases):** Contract packager or marketer extracted instead of manufacturer (`CONVERTEX INDIA PVT.LTD.` vs `AVENUE SUPERMARTS` on `IMG_5622`; `Dabur India Limited` vs `NG Electric Products` on `IMG_5582`), plus `5` `FALSE_POSITIVE_NOT_VISIBLE` detections and `11` complete OCR misses.

#### B. `consumer_care` — STRICT `5/37` (`13.5%`) vs LENIENT `8/37` (`21.6%`) (`33` failures)
- **Single dominant bug (`19/20` wrong-value failures):** The `consumer_care` extractor matched the **introductory boilerplate cue line** (`ForCustomerComplaints`, `INCASEOFCONSUMERCOMPLAINTS,CONTACTCONSUMER`, `CUSTOMERCARECELL`, `Marketed by/for... contact Reckitt Consumer care at:`) and emitted that single line instead of pulling the phone number (`1800...`, `022-...`) or `@` email printed on the next 1–3 lines (confirmed visually in `IMG_5535_consumer_care_WRONG_VALUE.jpg`).
- **Minor OCR / miss causes:** `1` single-char email typo (`suggestion@dmatindia.comhoneNo0` on `IMG_5451`, which passed LENIENT token overlap), `1` FP on a non-visible photo (`IMG_5524`), and `12` complete OCR misses (`pred=None`).

#### C. `mrp` — STRICT `12/37` (`32.4%`) (`27` failures)
- **Text not read by OCR (`14` cases):** Faint dot-matrix/inkjet price stamps next to clean printed `MRP ₹` headers (confirmed visually in `IMG_5579_mrp_WRONG_VALUE.jpg`, where `MRP ₹` is clear and `210` is unreadable/missing, causing fallback `₹ 0.00` or `None`).
- **Wrong numeral captured (`11` cases, `9` wrong span + `2` digits misread):**
  - Nutrition table decimals grabbed as `MRP` (confirmed in `IMG_5522_mrp_WRONG_VALUE.jpg`, extracting `₹ 13.09` from a stacked `0 / 13.09 / 6.72` column instead of `140`).
  - Unit Sale Price (`₹ PER g` / per ml) grabbed (`₹ 3.00` instead of `249` on `IMG_5535` / `4805` on `IMG_5540`; `₹ 8.00` instead of `720.00` on `IMG_5459` where `BATCH NO. / MRP ₹ / ₹ PER g` sits above a dark foil price panel).
  - Wrong digits (`222` → `₹ 4476.00`, `60` → `₹ 65.00`, `210` → `₹ 0.00`), plus `2` `FALSE_POSITIVE_NOT_VISIBLE` (`₹ 1.00`, `₹ 57.00`).

---

### Concrete Examples (5 per Field)

- **`manufacturer` (`40` fails):**
  1. `IMG_5453.HEIC`: GT `'VARUN BEVERAGES LTD. / PEPSICO INDIA HOLDINGS PVT. LTD.'` vs Extracted `'BY:VARUNBEVERAGESLTD., ALIC.NO.10012051000204'` *(format mismatch — OCR merged spaces)*
  2. `IMG_5459.HEIC`: GT `'ABBOTT HEALTHCARE PVT. LTD.'` vs Extracted `'ABBOTTHEALTHCAREPVT.LTD.REGD.OFFICE, 3,CORORATEPARK...'` *(format mismatch — OCR merged spaces)*
  3. `IMG_5451.HEIC`: GT `'ALIGN RETAIL TRADES PVT. LTD./ Avenue Supermarts Ltd. (ASL)'` vs Extracted `'23/08/26, Manufactured By:'` *(wrong span — cue header only)*
  4. `IMG_5622.HEIC`: GT `'AVENUE SUPERMARTS LIMITED (ASL) , ANJANEYA CHS LIMITED'` vs Extracted `'CONVERTEX INDIA PVT.LTD.,GAT NO.-840...'` *(wrong entity — converter vs marketer)*
  5. `IMG_5645.HEIC`: GT `'Avenue Supermarts Ltd. Anjaneya CHS Limited'` vs Extracted `'MARKETED BY&CUSTOMER, CAREEXECUTIVEADDRESS:, Avenue Supermarts Ltd.'` *(extra words / partial match)*
- **`consumer_care` (`33` fails):**
  1. `IMG_5535.HEIC`: GT `'18001027245 / Consumercare_IN@reckitt.com'` vs Extracted `'Marketed by/forumercomplaintscontactReckittConsumercareat:'` *(wrong span — cue header without contact)*
  2. `IMG_5543.HEIC`: GT `'022-71230555 / suggestion@dmartindia.com'` vs Extracted `'ForCustomerComplaints'` *(wrong span — cue header only)*
  3. `IMG_5646.HEIC`: GT `'itscares@itc.in'` vs Extracted `'FORFEEDBACK/COMPLAINT CONTACT:CONSUMER CARE'` *(wrong span — cue header only)*
  4. `IMG_5451.HEIC`: GT `'suggestion@dmartindia.com'` vs Extracted `'suggestion@dmatindia.comhoneNo0'` *(digits/char misread — `dmat` vs `dmart`)*
  5. `IMG_5453.HEIC`: GT `'CONSUMER.FEEDBACK@PEPSICO.COM / 1800224020'` vs Extracted `None` *(text not read by OCR)*
- **`mrp` (`27` fails):**
  1. `IMG_5522.HEIC`: GT `'140'` vs Extracted `'₹ 13.09 (Incl. of all taxes)'` *(wrong span — nutrition table decimal)*
  2. `IMG_5459.HEIC`: GT `'720.00'` vs Extracted `'₹ 8.00 (Incl. of all taxes)'` *(wrong span — stray numeral / USP)*
  3. `IMG_5540.HEIC`: GT `'4805'` vs Extracted `'₹ 3.00 (Incl. of all taxes)'` *(wrong span — unit numeral)*
  4. `IMG_5579.HEIC`: GT `'210'` vs Extracted `'₹ 0.00 (Incl. of all taxes)'` *(digits misread / missed stamp)*
  5. `IMG_5472.HEIC`: GT `'15'` vs Extracted `None` *(text not read by OCR)*
- **`net_quantity` (`17` fails):**
  1. `IMG_5451.HEIC`: GT `'500'` vs Extracted `'55.05 g'` *(wrong span — nutrition table grams)*
  2. `IMG_5522.HEIC`: GT `'100g'` vs Extracted `'7.40 g'` *(wrong span — nutrition table grams)*
  3. `IMG_5622.HEIC`: GT `'5 unit'` vs Extracted `'8903363006554 mrprs'` *(wrong span — EAN-13 barcode)*
  4. `IMG_5535.HEIC`: GT `'1L'` vs Extracted `None` *(text not read by OCR)*
  5. `IMG_5514.HEIC`: GT `'2.00 per g'` vs Extracted `None` *(other — unscoreable GT rate unit)*
- **`manufacturing_date` (`20` fails):**
  1. `IMG_5582.HEIC`: GT `'05/26'` vs Extracted `'04/28'` *(wrong entity — swapped with `expiry_date`)*
  2. `IMG_5556.HEIC`: GT `'13/08/2026'` vs Extracted `'28/09/2026'` *(wrong entity — grabbed `expiry_date`)*
  3. `IMG_5561.HEIC`: GT `'4/08/26'` vs Extracted `'14/08/26'` *(digits misread — extra `1`)*
  4. `IMG_5516.HEIC`: GT `'06/05/26'` vs Extracted `'05/26'` *(digits misread — day dropped)*
  5. `IMG_5514.HEIC`: GT `'13/06/26'` vs Extracted `None` *(text not read by OCR)*
- **`expiry_date` (`19` fails):**
  1. `IMG_5550.HEIC`: GT `'36 months from manufactured'` vs Extracted `'36MONTHSFROMMANUFACTURE'` *(format mismatch — missing spaces broke `\b` regex boundary)*
  2. `IMG_5459.HEIC`: GT `'05/01/28'` vs Extracted `'05/01/2891'` *(digits misread — trailing `91` glued to year)*
  3. `IMG_5648.HEIC`: GT `'10 may 27'` vs Extracted `'11 MAY.26'` *(wrong entity — grabbed `manufacturing_date`)*
  4. `IMG_5522.HEIC`: GT `'10/05/2027'` vs Extracted `None` *(text not read by OCR)*
  5. `IMG_5646.HEIC`: GT `'24/03/207'` vs Extracted `None` *(other — unscoreable 3-digit year GT typo)*
- **`fssai_license` (`13` fails):**
  1. `IMG_5453.HEIC`: GT `'10014064000435'` vs Extracted `'FSSAI Lic. No. 10012051000204'` *(wrong entity — bottler's FSSAI instead of PepsiCo's)*
  2. `IMG_5451.HEIC`: GT `'10018022008191'` vs Extracted `'FSSAI Lic. No. 10016022005432'` *(wrong entity — co-packer's FSSAI)*
  3. `IMG_5579.HEIC`: GT `'114177850000056'` vs Extracted `'FSSAI Lic. No. 11414850000121'` *(digits misread / 15-digit GT typo)*
  4. `IMG_5522.HEIC`: GT `'10018022008191'` vs Extracted `'FSSAI Lic. No. 11521998000014'` *(wrong entity — second FSSAI on pack)*
  5. `IMG_5531.HEIC`: GT `'10014063000346'` vs Extracted `None` *(text not read by OCR)*

---

## 2. POST-HOC Confidence Analysis (`POST-HOC`)

- **Does regex extraction have its own confidence score?** **No.** In `backend/app/services/declaration_service.py` (line 139), every extracted declaration inherits the **OCR span/line confidence** directly (`float(span.get("confidence", 0.9))`). In `backend/app/services/rule_engine.py` (lines 219, 291), `mrp` and `net_quantity` use `conf < 0.70` to route low-confidence detections to `REVIEW`.
- **Provenance Note:** `user_eval_test_accurate.json` did not record per-declaration confidence from the `accurate` pass. To avoid re-running OCR on test photos, the table below evaluates the **pre-existing saved `quick`-mode cache (`backend/storage/benchmarks/user_ocr_cache.json`, `158` declarations across the same 60 test photos; `107/169` failure predictions match `accurate` verbatim)** under STRICT rules.

### Overall Confidence Curve (POST-HOC, Saved `quick`-Mode Cache, `N = 221` Scoreable Visible Cells)

| OCR Confidence Threshold | Declarations Kept (`TP+FP`) | `TP` | `FP` | STRICT Precision | STRICT Recall (`TP/221`) | Extraction Coverage (`(TP+FP)/221`) |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `>= 0.00` (all) | 157 | 69 | 88 | `0.439` | `0.312` | `0.710` |
| `>= 0.70` *(Rule Engine gate)* | 156 | 69 | 87 | `0.442` | `0.312` | `0.706` |
| `>= 0.80` | 154 | 69 | 85 | `0.448` | `0.312` | `0.697` |
| `>= 0.85` | 148 | 69 | 79 | `0.466` | `0.312` | `0.670` |
| `>= 0.90` | 132 | 59 | 73 | `0.447` | `0.267` | `0.597` |
| `>= 0.95` | 96 | 48 | 48 | `0.500` | `0.217` | `0.434` |
| `>= 0.98` | 57 | 32 | 25 | `0.561` | `0.145` | `0.258` |

### Per-Field Precision & Coverage at Key Confidence Thresholds (POST-HOC, Saved `quick`-Mode Cache)

| Field (`Vis Scoreable`) | `@0.00` Prec / Cov | `@0.70` *(Rule Engine)* Prec / Rec | `@0.90` Prec / Rec | `@0.95` Prec / Rec |
| :--- | :--- | :--- | :--- | :--- |
| `mrp` (`37`) | `0.50` (`11/22`) / `59.5%` | `0.52` (`11/21`) / `11/37` | `0.44` (`7/16`) / `7/37` | `0.50` (`4/8`) / `4/37` |
| `net_quantity` (`37`) | `0.58` (`21/36`) / `97.3%` | `0.58` (`21/36`) / `21/37` | `0.59` (`20/34`) / `20/37` | `0.56` (`15/27`) / `15/37` |
| `manufacturing_date` (`33`) | `0.74` (`17/23`) / `69.7%` | `0.74` (`17/23`) / `17/33` | `0.76` (`16/21`) / `16/33` | `0.78` (`14/18`) / `14/33` |
| `expiry_date` (`23`) | `0.64` (`7/11`) / `47.8%` | `0.64` (`7/11`) / `7/23` | `0.60` (`6/10`) / `6/23` | `0.67` (`6/9`) / `6/23` |
| `manufacturer` (`36`) | `0.07` (`2/30`) / `83.3%` | `0.07` (`2/30`) / `2/36` | `0.09` (`2/23`) / `2/36` | `0.11` (`1/9`) / `1/36` |
| `consumer_care` (`37`) | `0.28` (`7/25`) / `67.6%` | `0.28` (`7/25`) / `7/37` | `0.21` (`4/19`) / `4/37` | `0.24` (`4/17`) / `4/37` |
| `fssai_license` (`18`) | `0.40` (`4/10`) / `55.6%` | `0.40` (`4/10`) / `4/18` | `0.44` (`4/9`) / `4/18` | `0.50` (`4/8`) / `4/18` |

> **Takeaway:** OCR line confidence does **not** separate right from wrong fields because OCR reads wrong spans cleanly (`156/157` declarations already exceed the rule engine's `0.70` gate; range `0.6612–0.9988`, median `0.9692`). Raising the threshold to `>= 0.95` drops recall from `0.312` to `0.217` while only raising precision from `0.439` to `0.500`.

---

## 3. Candidate Demo Photos & 10 Worst Photos (From `user_eval_test_accurate.json`)

### Photos Where Every Visible Field Was Extracted Correctly (Candidate Demo Photos)
- **Strict match (`vis > 0` and `0` STRICT errors):** **`2` photos** (`100%` of visible fields matched AND `0` false positives):
  - `IMG_5477.HEIC`: `1/1` (`net_quantity='1L (906g)'`)
  - `IMG_5577.HEIC`: `2/2` (`net_quantity='40g'`, `fssai_license='10014022002711'`)
- **Strong multi-field runner-ups** (useful alongside `IMG_5577` when demonstrating dense labels):
  - `IMG_5470.HEIC` (`TP=3/4`, `1` error), `IMG_5465.HEIC` (`TP=4/7`, `3` errors), `IMG_5537.HEIC` (`TP=3/5`, `2` errors), `IMG_5620.HEIC` (`TP=3/5`, `2` errors), `IMG_5641.HEIC` (`TP=3/5`, `2` errors), `IMG_5645.HEIC` (`TP=3/5`, `2` errors).
- **Empty-face control photos (`0` visible fields, `0` false positives):** `10` of the `13` zero-field photos had `0` false extractions.

### 10 Worst Test Photos (by Total STRICT Errors)

| Rank | Photo | Total Errors (`Vis Fail + FP Not-Vis`) | `TP / Scoreable Visible` | Key Failure Notes |
| :---: | :--- | :---: | :---: | :--- |
| 1 | `IMG_5579.HEIC` | **7** (`7 + 0`) | `0 / 7` | Faint dot-matrix MRP (`₹ 0.00`), missed dates, nutrition `15.01 g` as qty, cue-only care/mfr, 15-digit flagged FSSAI |
| 2 | `IMG_5522.HEIC` | **6** (`6 + 0`) | `1 / 7` | Nutrition `13.09` as MRP, `7.40 g` as qty, missed mfg/exp/mfr, co-packer FSSAI |
| 3 | `IMG_5556.HEIC` | **6** (`6 + 0`) | `1 / 7` | `2.15 g` as qty, mfg swapped with exp, cue-only care, missed exp |
| 4 | `IMG_5569.HEIC` | **6** (`6 + 0`) | `1 / 7` | Swapped mfg date, missed MRP/exp/mfr/care/FSSAI |
| 5 | `IMG_5580.HEIC` | **6** (`6 + 0`) | `0 / 6` | Missed all 6 scoreable fields (+ `1` unscoreable GT `'01SEO2026'`) |
| 6 | `IMG_5535.HEIC` | **5** (`5 + 0`) | `1 / 6` | `₹ 3.00` as MRP, cue-only care, missed qty/exp, partial mfr |
| 7 | `IMG_5546.HEIC` | **5** (`5 + 0`) | `1 / 6` | Missed MRP/mfg/exp, cue-only care, noise span mfr |
| 8 | `IMG_5549.HEIC` | **5** (`5 + 0`) | `1 / 6` | `₹ 8.00` as MRP, missed mfg/exp, glued mfr, cue-only care |
| 9 | `IMG_5550.HEIC` | **5** (`5 + 0`) | `1 / 6` | Glued `'36MONTHSFROMMANUFACTURE'`, cue-only care/mfr, missed MRP/mfg |
| 10 | `IMG_5561.HEIC` | **5** (`5 + 0`) | `2 / 7` | `45 L` qty, `14/08/26` mfg (`1` inserted), co-packer FSSAI, cue-only care/mfr |

---

## 4. Proposed Generalizable Fixes (Not Implemented)

The following **5 generalizable fixes** are proposed purely from the root-cause breakdown above (no code edited in `backend/app/`):

| # | Proposed Fix | Target Root Cause & Expected Effect | Effort & Safety |
| :---: | :--- | :--- | :--- |
| 1 | **Require payload validation before accepting cue-line spans** (`consumer_care` must contain an email/phone/URL; `manufacturer` must contain non-cue text; mask out Nutrition Facts `kcal/protein/fat/sugar/sodium` lines and `₹ per g/ml` USP lines from `mrp` and `net_quantity`) | Eliminates header-only `consumer_care`/`manufacturer` captures and nutrition-table false positives across **~30+** wrong-span/FP cases (`12` not-visible FPs, `~10` `net_quantity`, `~6` `mrp`). | **Low effort — Cheap & Safe** (pure deterministic filtering on already-read text) |
| 2 | **De-glue OCR merged text at CamelCase / punctuation / statutory-keyword boundaries** (`ABBOTTHEALTHCAREPVT.LTD.`, `VARUNBEVERAGESLTD.`, `ITCLIMITED`, `36MONTHSFROMMANUFACTURE`) | Fixes **6/7** STRICT `format mismatch` failures across `manufacturer` and relative `expiry_date` without relaxing thresholds. | **Low effort — Cheap & Safe** (string normalization helper before regex & token splitting) |
| 3 | **Multi-line / geometric next-span stitching after cue headers** (look right and 1–3 lines vertically below `Manufactured By:`, `For Consumer Complaints...`, `MRP ₹`) | Fixes **19/20** cue-only `consumer_care` misses, **~10** header-only `manufacturer` misses, and bottom-stamped `mrp` panels like `IMG_5459`. | **Medium effort** (layout-box grouping in `declaration_service` / `inspection_pipeline`, needs dev-set validation) |
| 4 | **Chronological & role disambiguation for dates and entities** (`MFG/PKD` vs `EXP` ordering `exp >= mfg` when 2 dates co-occur; extract both `Mfg by` and `Marketed by` separately instead of picking first arbitrary line) | Addresses **5–6** `mfg`/`expiry` swaps and co-packer/marketer role swaps in `manufacturer` and `fssai_license`. | **Low effort — Cheap & Safe** (deterministic post-extraction pairing rules) |
| 5 | **Localized adaptive-contrast ROI OCR below `MRP ₹` / `PKD` / `EXP` header boxes** | Targets the **71 `text not read by OCR`** misses (`mrp=14`, `expiry=14`, `mfg=10`) caused by faint dot-matrix/inkjet stamps right below clear headers (`IMG_5579`). | **Higher effort** (+latency budget & adaptive preprocessing tuning on `dev` split) |

---

## 5. Implemented Generic Fixes (`post-fixes` — POST-HOC, IN-SAMPLE)

> **Evaluation Provenance Warning:** All after-fix metrics below were measured offline via `python scripts/rescore_from_spans.py` on cached `accurate`-mode raw OCR spans from the same `60` test photos (`final-test-result` baseline remains **`0.414`** STRICT Precision / **`0.303`** STRICT Recall on unseen data). Because these three generic fixes were implemented after viewing the `final-test-result` failure gallery, the after-fix scores are **`POST-HOC, IN-SAMPLE (tuned after viewing these photos)`** and should not be cited as an unbiased held-out estimate.

### Fixes Implemented (Single Round, Generic Legal Metrology Rules Only)
1. **Cue-header lookahead & Nutrition/USP guards ([declaration_service.py](file:///c:/Users/Amay/Downloads/ParakhMaan-main/ParakhMaan-main/backend/app/services/declaration_service.py)):** Multi-line lookahead up to section stop headers for `manufacturer` and `consumer_care`; rejects bare cue-only boilerplate lacking real entity text (`manufacturer`) or a phone/email/URL (`consumer_care`); prevents `MFD:`/`PKD:` date lines from triggering `manufacturer`; suppresses Nutrition Facts rows/adjacent numeric cells and Unit Sale Price (`per g`/`per ml`) spans from contaminating `mrp` or `net_quantity` (while prioritizing explicit `Net Qty`/`Weight` over standalone `[0-9]+ g`).
2. **OCR de-gluing:** Separates CamelCase boundaries, punctuation-to-letter transitions (`:`/`;`/`.`), corporate suffixes (`PVT`, `LTD`, `LIMITED`, `LLP`), and generic Legal Metrology statutory keywords (`MONTHS`, `DAYS`, `YEARS`, `FROM`, `BEST BEFORE`, `USE BY`, `MANUFACTURED`, `MARKETED`, `CUSTOMER`, `CONSUMER`, `COMPLAINTS`, `QUANTITY`) before regex extraction while keeping email addresses, URLs, and date-month tokens intact.
3. **Date role pairing & chronology guard:** Replaces greedy single-role cross-span matching with joint `mfg` + `expiry` proximity assignment enforcing `manufacturing_date <= expiry_date` for calendar dates, prefers the earliest chronological standalone fallback date, and swaps reversed calendar date pairs if `mfg > expiry`.

### Frozen STRICT Before vs After (`POST-HOC, IN-SAMPLE`, Unchanged Evaluator Rules)

| Field | Before Prec (`TP/Den`) | After Prec (`TP/Den`) | Before Rec (`TP/221` parts) | After Rec (`TP/221` parts) | `ΔPrec` | `ΔRec` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `mrp` | `0.480` (`12/25`) | **`0.600`** (`12/20`) | `0.324` (`12/37`) | `0.324` (`12/37`) | `+0.120` | `+0.000` |
| `net_quantity` | `0.649` (`24/37`) | `0.649` (`24/37`) | `0.649` (`24/37`) | `0.649` (`24/37`) | `+0.000` | `+0.000` |
| `manufacturing_date` | `0.625` (`15/24`) | **`0.708`** (`17/24`) | `0.455` (`15/33`) | **`0.515`** (`17/33`) | `+0.083` | `+0.061` |
| `expiry_date` | `0.556` (`5/9`) | **`0.875`** (`7/8`) | `0.217` (`5/23`) | **`0.304`** (`7/23`) | `+0.319` | `+0.087` |
| `manufacturer` | `0.033` (`1/30`) | **`0.280`** (`7/25`) | `0.028` (`1/36`) | **`0.194`** (`7/36`) | `+0.247` | `+0.167` |
| `consumer_care` | `0.192` (`5/26`) | **`0.667`** (`16/24`) | `0.135` (`5/37`) | **`0.432`** (`16/37`) | `+0.474` | `+0.297` |
| `fssai_license` | `0.455` (`5/11`) | `0.455` (`5/11`) | `0.278` (`5/18`) | `0.278` (`5/18`) | `+0.000` | `+0.000` |
| **Overall (`STRICT`)** | **`0.414` (`67/162`)** | **`0.591` (`88/149`)** | **`0.303` (`67/221`)** | **`0.398` (`88/221`)** | **`+0.177`** | **`+0.095`** |

- **Pre-registered revert check (`> 3` points absolute precision drop):** **No reverts triggered** (zero fields showed negative precision delta).
- **Overall counts (`POST-HOC, IN-SAMPLE`):** `TP=88`, `FP=61`, `FN=133`, `unscoreable=3`. `STRICT Sensitivity`: Precision `0.599` (`88/147`), Recall `0.404` (`88/218`). Secondary `LENIENT`: Precision `0.691` (`103/149`), Recall `0.460` (`103/224`).

### 41 `TUNED/SEEN` Photos Regression Check (`raw_ocr_dump_41.json`, `IMG_5405`–`IMG_5445`)
Re-extracting all `41` previously seen photos offline changed **`22` field values across `12` photos** (unlabeled check):
- `IMG_5408.jpg` `manufacturer`: `Manufactured&Marketedby:, NO.1800-419-9000 OR CONTACT` → `NO.1800-419-9000 OR CONTACT`
- `IMG_5408.jpg` `consumer_care`: `Write tous:customercare@milkymist.com` → `/QUERIESCONTACTOUR, MILKYMISTDAIRYFOOD PRIVATE LIMITED, Manufactured&Marketedby:, NO.1800-419-9000 OR CONTACT`
- `IMG_5415.jpg` `manufacturer`: `PARAGMILK FOODS LTD., At Post Awasari Phata,Tal.Ambegoan` → `PARAGMILK FOODS LTD., At Post Awasari Phata,Tal. Ambegoan`
- `IMG_5418.jpg` `net_quantity`: `100 g` → `None`
- `IMG_5418.jpg` `manufacturer`: `Mktd.By, DIFF!` → `None`
- `IMG_5420.jpg` `manufacturer`: `Marketed By:, Qnce brought torom` → `Qnce brought torom, KSANCHI, erature, codecharac`
- `IMG_5421.jpg` `manufacturer`: `Marketed By:, paneer` → `paneer, rature, cobecha, see /rst`
- `IMG_5423.jpg` `net_quantity`: `20 g` → `1 kg`
- `IMG_5423.jpg` `manufacturer`: `Marketedby:, We appreciateyourfeedbackContactourCustomerCareExecutiveat` → `We appreciateyourfeedback Contactour Customer Care Executiveat, and scan the Ocode., Gujarat Co-operative Miik Marketing, Federatd`
- `IMG_5423.jpg` `consumer_care`: `We appreciateyourfeedbackContactourCustomerCareExecutiveat` → `Contactour Customer Care Executiveat, and scan the Ocode., Gujarat Co-operative Miik Marketing, Federatd, 1800 2E33333(Tollfree)[6AM-9PM] customercare@amul.coop`
- `IMG_5428.jpg` `mrp`: `₹ 7.00 (Incl. of all taxes)` → `₹ 385.70 (Incl. of all taxes)`
- `IMG_5428.jpg` `manufacturer`: `*:, Issai` → `*:, Issai, Antcaling Agent(INS34(in).`
- `IMG_5428.jpg` `consumer_care`: `Customer Care Executive` → `Executive, 18002009575`
- `IMG_5430.jpg` `net_quantity`: `60 g` → `340 g`
- `IMG_5430.jpg` `manufacturer`: `By, -Trans Fat (other than` → `-Trans Fat (other than, 0.1, 0.06, naturally occurring trans fat) (g)`
- `IMG_5430.jpg` `consumer_care`: `FORFEEDBACK/COMPLAINT CONTACT:` → `itccares@itc.in 1800 425 444 444`
- `IMG_5434.jpg` `manufacturer`: `GujaratCo-operativeMilkMarketingFederationLtd,Amul, 16.2, DairoadnandGujara8800ndWsitww.amuliecreamn` → `Gujarat Co-operative Milk Marketing Federation Ltd,Amul, 16.2, 13%, Dairoadnand Gujara8800nd Wsitww. amuliecreamn, Saturated Fat(g)`
- `IMG_5434.jpg` `consumer_care`: `customercare@amul.coop` → `None`
- `IMG_5438.jpg` `manufacturer`: `BRITANNIA INDUSTRIES LTD.,, 5/1AHUNGERFORDSTREETKOLKATA700017` → `BRITANNIA INDUSTRIES LTD.,, 5/1AHUNGERFORDSTREETKOLKATA700017,, WEST BENGAL (A WADIA Enterprise), Supporthemon, Her Storetodoy!`
- `IMG_5441.jpg` `consumer_care`: `For feedbac - Contot: Executive, Consumer Care Cell` → `None`
- `IMG_5444.jpg` `manufacturer`: `Packed & Marketed By, ANUPAMDEALERSPVT.LTD.` → `ANUPAMDEALERS PVT. LTD., Gala No.8,Syndicate Ind. Estate,Opp. Vasai Hydraullics,, Golani Naka,Vasai(East),Pin-401208,Maharashtra, STELLAASSORTEDCASSEROLE2200`
- `IMG_5444.jpg` `consumer_care`: `CustomerCare addresstoForfeedback/complaints` → `addressto Forfeedback/complaints, contact Customer Care Executive at, Address:-Gala No.8,Syndicate Ind. Estate,, Opp. Vasai Hydraullics,Golani Naka Vasai（East）in-40108,Maharashta, Customer Care No.:-+919769117716, Emilid: -anupamdealers.mum@gmail.com`
