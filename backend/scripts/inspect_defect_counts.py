import json

with open("ParakhMaan-main/backend/storage/benchmarks/scene_gate_audit.json") as f:
    d = json.load(f)

det = d["dataset_images_details"]
ready_items = [x for x in det if x["scene_gate_status"] == "READY"]
print(f"Total READY packs: {len(ready_items)}")

total_defects_in_json = sum(x["defect_count"] for x in ready_items)
print(f"Total defect count across READY packs in audit JSON: {total_defects_in_json}")

pass_items = [x for x in ready_items if x["outcome"] == "PASS"]
review_items = [x for x in ready_items if x["outcome"] == "REVIEW"]
defective_items = [x for x in ready_items if x["outcome"] == "DEFECTIVE"]

print(f"PASS count: {len(pass_items)}, REVIEW count: {len(review_items)}, DEFECTIVE count: {len(defective_items)}")

print("\n--- ALL READY IMAGES BREAKDOWN ---")
print(f"{'Filename':12s} | {'Defects':7s} | {'Verdict':8s} | {'Proposals'}")
for x in ready_items:
    props = ", ".join(x["proposals"]) if x["proposals"] else "none"
    print(f"{x['filename']:12s} | {x['defect_count']:7d} | {x['outcome']:8s} | {props}")

# Check review crops manifest
with open("ParakhMaan-main/backend/storage/benchmarks/review_crops/review_crops_manifest.json") as f:
    crops = json.load(f)
print(f"\nTotal crops in review_crops_manifest.json: {len(crops)}")

crops_per_image = {}
for c in crops:
    p = c["parent_image"]
    crops_per_image[p] = crops_per_image.get(p, 0) + 1

print("\nCrops per parent image in review_crops_manifest:")
for k, v in sorted(crops_per_image.items()):
    print(f"  {k}: {v} crops")

missing_review_images = [x["filename"] for x in review_items if x["filename"] not in crops_per_image]
print(f"\nReview images in audit JSON missing from crops manifest: {missing_review_images}")

