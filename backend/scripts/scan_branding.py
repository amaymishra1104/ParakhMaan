import cv2
import easyocr
from pathlib import Path

reader = easyocr.Reader(['en'], gpu=False)
img_dir = Path('ParakhMaan-main/dataset_images')

results = {}
for p in sorted(img_dir.glob('*.*')):
    img = cv2.imread(str(p))
    if img is None:
        continue
    h, w = img.shape[:2]
    scale = 800 / max(h, w)
    small = cv2.resize(img, (int(w*scale), int(h*scale)))
    ocr_res = reader.readtext(small, detail=0)
    full_text = ' '.join(ocr_res).upper()
    
    brand = 'UNKNOWN'
    evidence = []
    if any(k in full_text for k in ['GO ', ' GO', 'PIZZA', 'PARAG', 'CHEESE BLOCK', 'MOZZARELLA']):
        brand = 'Go Cheese'
        evidence.append('GO/PIZZA/PARAG')
    if any(k in full_text for k in ['MILKY', 'MIST', 'PANEER', 'CHEDDAR', 'CURD']):
        if brand == 'Go Cheese':
            brand = 'DISPUTED'
        else:
            brand = 'Milky Mist'
        evidence.append('MILKY/MIST')
    
    results[p.name] = (brand, evidence, full_text[:100])

for k, v in sorted(results.items()):
    print(f"{k:15s} | {v[0]:12s} | {','.join(v[1])} | {v[2]}")
