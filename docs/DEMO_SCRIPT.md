# ParakhMaan Demonstration Script & Held-Out Benchmark Notes

## 1. Quick Live Walkthrough (5 Minutes)

1. **Launch Strict Demo Stack (`start_demo.bat`):**
   - Run `start_demo.bat` from the repo root. It stops stale listeners on `8000`/`3000`, sets `REQUIRE_AUTH=true` and `DEMO_MODE=false`, runs `python scripts/seed_demo_users.py` to seed all 4 accounts, warms up **RapidOCR ONNX**, **WinOCR**, and **SceneGate** (`~0.8–1.3 s` dummy inference at startup), waits for `/api/health` (`warmed_up: true`) and frontend `:3000/login`, and opens the browser.
2. **Authentication & RBAC Enforcement (`/login`):**
   - Unauthenticated API calls (`GET` / `POST /api/v1/inspections`) return **`401 Unauthorized`**.
   - Click **Inspector** (`inspector@gov.in` / `demo`) and **Sign In** (or verify **Viewer (RO)** — `viewer@gov.in` / `demo` — is blocked with **`403 Forbidden`** on inspection creation and finalization).
3. **Legal Metrology Scan & Real Timing (`/inspections/new` → `/inspections/[id]`):**
   - Click **New Inspection**, enter product name and physical PDP dimensions in mm (Rule 7, e.g. `180 x 120` mm), and upload a retail package photo (e.g. `.HEIC` such as `IMG_5415.HEIC` or `IMG_5577.HEIC`, or `dataset_images/IMG_5434.jpg`).
   - Click **Run Statutory Compliance Analysis** (`accurate` mode):
     - **Measured browser timing (`start_demo.bat` strict production build):** **`14.57 s` median** end-to-end across 46 completed browser scans (`15.25 s` median on 38 single-image non-retake scans; `IMG_5415.HEIC` is **`~15–19 s`** warmed depending on route cache/first-compile `26.74 s`). Across the 60 held-out test photos in offline `accurate` OCR-only evaluation, mean scan time is **`8.25 s`** ($P_{50}$ `7.93 s`, $P_{95}$ `15.18 s`).
   - Note on `/inspections` list controls: the Legal Metrology inspections table supports **text search** and **outcome filter pills** (`ALL`, `PASS`, `REVIEW`, `NON_COMPLIANCE`) only (no OCR mode filter, pagination UI, or column sorting).
   - Point out the **"AI-extracted: verify against the pack"** notice next to extracted declarations and **"Decision support"** verdict banner / compliance matrix.
4. **Statutory Reports & QR Integrity Verification (`/verify`):**
   - Download **PDF** (`GET /api/v1/reports/{id}/pdf`) and **DOCX**, both carrying embedded package photos plus **"AI-extracted: verify against the pack"** and **decision support** notices; **XLSX** and **CSV** exports provide structured tables and a `Photo Evidence` metadata sheet/section with **no embedded photos** (`0` images in `.xlsx`).
   - Scan the embedded QR code (or open `http://localhost:3000/verify?inspection_id=<id>` unauthenticated) to verify the SHA-256 audit ledger and PDF integrity status.
5. **Defect Inspection & Quality Gate (`/defects`, `/defects/[id]`, `/defects/analytics`):**
   - Inspect an evidence dossier (ONNX + OpenCV fusion, ORB/RANSAC thermal $\Delta E^*$ overlay), live camera quality gate (`RETAKE` / `MANUAL REVIEW` on blur/glare), and Pareto 80/20 analytics.

---

## 2. Final Held-Out Test Set Results (`dataset_user`, 60 Random Unseen Test Photos)

Evaluated once via `python scripts/evaluate_user_dataset.py --split test --run-final-test-once --mode accurate` on the `dataset_user` held-out random test set (`seed=7`, `labels_Aditi_final.csv`, zero `TUNED/SEEN` photos):

### Headline Result: STRICT (all labeled cells)
- **Overall Precision:** **`0.414` (41.4%)**, Wilson 95% CI `[0.341, 0.491]` (`67/162`; `TP=67`, `FP=95`)
- **Overall Recall:** **`0.303` (30.3%)**, Wilson 95% CI `[0.246, 0.367]` (`67/221`; `TP=67`, `FN=154`, `unscoreable=3`)
- **False extractions on fields not marked visible:** **`12`** (`manufacturer: 5`, `net_quantity: 3`, `mrp: 2`, `consumer_care: 1`, `manufacturing_date: 1`), `retake_flagged: 1`
- **Scan time (`accurate` mode):** mean **`8,251.3 ms`**, $P_{95}$ **`15,176.1 ms`**

### Comparison Across Scoring Modes

| Mode | Scope | TP | FP | FN | Unscoreable | Precision [95% CI] | Recall [95% CI] |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- | :--- |
| **STRICT (Headline)** | All cells (`224` visible) | 67 | 95 | 154 | 3 | `0.414` [0.341, 0.491] (67/162) | `0.303` [0.246, 0.367] (67/221) |
| **STRICT Sensitivity** | Excluding 6 flagged cells | 67 | 93 | 151 | 0 | `0.419` [0.345, 0.496] (67/160) | `0.307` [0.250, 0.371] (67/218) |
| **LENIENT (Secondary)** | All cells (`224` visible) | 82 | 80 | 142 | 0 | `0.506` [0.430, 0.582] (82/162) | `0.366` [0.306, 0.431] (82/224) |

### Per-Field STRICT Breakdown (Headline)

| Field | Visible | Unsc | TP | FP | FN | Precision [95% CI] | Recall [95% CI] |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `mrp` | 37 | 0 | 12 | 13 | 25 | `0.480` [0.300, 0.665] (12/25) | `0.324` [0.196, 0.485] (12/37) |
| `net_quantity` | 38 | 1 | 24 | 13 | 13 | `0.649` [0.488, 0.782] (24/37) | `0.649` [0.488, 0.782] (24/37) |
| `manufacturing_date` | 34 | 1 | 15 | 9 | 18 | `0.625` [0.427, 0.788] (15/24) | `0.455` [0.298, 0.620] (15/33) |
| `expiry_date` | 24 | 1 | 5 | 4 | 18 | `0.556` [0.267, 0.811] (5/9) | `0.217` [0.097, 0.419] (5/23) |
| `manufacturer` | 36 | 0 | 1 | 29 | 35 | `0.033` [0.006, 0.167] (1/30) | `0.028` [0.005, 0.142] (1/36) |
| `consumer_care` | 37 | 0 | 5 | 21 | 32 | `0.192` [0.085, 0.379] (5/26) | `0.135` [0.059, 0.280] (5/37) |
| `fssai_license` | 18 | 0 | 5 | 6 | 13 | `0.455` [0.213, 0.720] (5/11) | `0.278` [0.125, 0.509] (5/18) |

---

## 3. Mandatory Caveats

- One labeler with no second check.
- The labeler did not recheck the flagged cells, so some labels may contain typing mistakes.
- Photos of the same pack are not independent so the intervals are optimistic.
- One shop and one phone.
- 60 random test photos (`dataset_user` held-out test split).
- Recall counts only visible and readable fields.
