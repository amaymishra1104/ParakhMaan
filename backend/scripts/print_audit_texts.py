import json

with open("ParakhMaan-main/backend/storage/benchmarks/product_split_audit.json") as f:
    d = json.load(f)

for x in d:
    print(f"{x['filename']}: {x['sample_text'][:90]}")
