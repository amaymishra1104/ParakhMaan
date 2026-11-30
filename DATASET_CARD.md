# ParakhMaan Defect Dataset Card & Taxonomy Specification

## 1. Defect Taxonomy Mapping
ParakhMaan unifies public surface-defect benchmarks and real-world packaged commodity defects into a 5-class canonical taxonomy:

| Class ID | Canonical Class | Public Source Mappings | Defect Description | Critical Threshold |
| :--- | :--- | :--- | :--- | :--- |
| **0** | `SCRATCH` | NEU-DET `scratches`, MVTec `scratch`, GC10 `abrasion` | Linear superficial abrasions, gouges, or scoring marks on surface or packaging laminate | Length ratio $\ge 0.25$ or depth $> 3\text{mm}$ |
| **1** | `CRACK` | NEU-DET `crazing`, MVTec `crack`, KSDD2 `crack` | Fractures, structural crazing, splits, or seams threatening package integrity | Any through-crack (auto-reject) |
| **2** | `DENT` | NEU-DET `pitted_surface`, MVTec `dent`, can dents | Shading depressions, impact cavities, concave deformations on cans or cartons | Area ratio $\ge 4\%$ or depth $> 45\text{LU}$ |
| **3** | `DISCOLOURATION` | NEU-DET `patches`, `rolled-in_scale`, MVTec `contamination` | Ink burns, foreign chemical spots, oxidation, liquid oil stains, scorching | $\Delta E_{00} \ge 30$ vs golden reference |
| **4** | `DIMENSIONAL_ANOMALY` | MVTec `deformation`, contour deviations, chipped edges | Chipped corners, non-rectangular packaging collapse, edge notches | Shape distance $> 0.15$ vs CAD / spec |

---

## 2. Real-World Source Datasets & Licensing
1. **NEU Surface Defect Database (NEU-DET)**
   - *Origin*: Northeastern University (Song & Yan, 2013).
   - *License*: Academic Research License (Free for academic and non-commercial competition use).
   - *Size*: 1,800 images (200 $\times$ 200 px), 6 surface defect types across hot-rolled steel strip plates.
2. **MVTec Anomaly Detection (MVTec AD)**
   - *Origin*: MVTec Software GmbH (Bergmann et al., 2019).
   - *License*: MVTec AD Non-Commercial License (Free for educational and non-commercial research; cited in documentation).
   - *Classes Used*: Bottle, Capsule, Metal Nut, Tile, Wood (Scratch, Dent, Crack, Contamination).
3. **Packaging Hard Negatives (Clean Control Group)**
   - *Origin*: Real smartphone photos (`dataset_images/`) of defect-free cheese blocks (Milky Mist, Go Cheese) taken in Indian supermarkets, plus empty desks, walls, bookshelves, and skin tones.
   - *Mandatory Ratio*: $\ge 30\%$ of all training, validation, and testing images have empty label files to penalize and suppress false alarms on plain packaging graphics.

---

## 3. Data Splits & Leakage Prevention
- **Grouping**: Images from the same physical product specimen, camera burst, or batch are assigned strictly to the **same split** (Train, Validation, or Test). No burst photos from the same angle are allowed to leak between splits.
- **Split Ratios**: 70% Train, 15% Validation, 15% Test.
- **Negative Balance**: Every split contains $\ge 30\%$ clean negative images with zero labels.

---

## 4. Evaluation Criteria
- Metrics evaluated on held-out test split:
  - Per-class Precision, Recall, and mAP@0.50.
  - **False Positive Defects per Negative Image**: Must hit $\le 0.05$ defects/image on clean packaging and room frames.
