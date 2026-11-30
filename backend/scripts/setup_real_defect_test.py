import os
import sys
import json
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFECT_TEST_DIR = BACKEND_DIR / "storage" / "defect_test"
GOLDEN_DIR = DEFECT_TEST_DIR / "golden_clean"

DEFECT_TEST_DIR.mkdir(parents=True, exist_ok=True)
GOLDEN_DIR.mkdir(parents=True, exist_ok=True)

BASE_API = "https://api.github.com/repos/Charmve/Surface-Defect-Detection/contents/Magnetic-Tile-Defect"

MAPPING = {
    "MT_Crack": [("crack_01.jpg", 0), ("crack_02.jpg", 2)],
    "MT_Fray": [("scratch_01.jpg", 0), ("scratch_02.jpg", 2)],
    "MT_Blowhole": [("dent_01.jpg", 0), ("dent_02.jpg", 2)],
    "MT_Uneven": [("discolouration_01.jpg", 0), ("discolouration_02.jpg", 2)],
    "MT_Break": [("dimensional_01.jpg", 0), ("dimensional_02.jpg", 2)],
}

headers = {'User-Agent': 'Mozilla/5.0'}

print("=== Setting up Real Defect Test Set from Magnetic Tile Dataset ===")

for folder, files in MAPPING.items():
    api_url = f"{BASE_API}/{folder}/Imgs"
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            items = json.loads(resp.read().decode())
            jpg_items = [it for it in items if it['name'].lower().endswith('.jpg')]
            for out_name, idx in files:
                target_path = DEFECT_TEST_DIR / out_name
                if not target_path.exists():
                    item = jpg_items[idx]
                    dl_url = item['download_url']
                    print(f"Downloading {folder}/{item['name']} -> {out_name}...")
                    urllib.request.urlretrieve(dl_url, str(target_path))
                else:
                    print(f"Already exists: {out_name}")
    except Exception as e:
        print(f"Failed fetching {folder}: {e}")

# Fetch 8 clean golden images from MT_Free
clean_api_url = f"{BASE_API}/MT_Free/Imgs"
try:
    req = urllib.request.Request(clean_api_url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        items = json.loads(resp.read().decode())
        jpg_items = [it for it in items if it['name'].lower().endswith('.jpg')]
        for i in range(min(8, len(jpg_items))):
            target_path = GOLDEN_DIR / f"clean_{i+1:02d}.jpg"
            if not target_path.exists():
                dl_url = jpg_items[i]['download_url']
                print(f"Downloading clean sample {i+1} -> {target_path.name}...")
                urllib.request.urlretrieve(dl_url, str(target_path))
            else:
                print(f"Already exists: {target_path.name}")
except Exception as e:
    print(f"Failed fetching MT_Free: {e}")

print("\nReal defect test directory populated:")
for f in sorted(DEFECT_TEST_DIR.glob("*.jpg")):
    print(f"  {f.name} ({f.stat().st_size} bytes)")
print("Golden clean samples count:", len(list(GOLDEN_DIR.glob("*.jpg"))))
