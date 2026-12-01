from ultralytics import YOLO
import os

base = r"C:\Users\Amay\Downloads\ParakhMaan-main\ParakhMaan-main"
m = YOLO(r"C:\Users\Amay\Downloads\best.onnx")

folders = {
    "intact packs (any detection = false alarm)": os.path.join(base, "dataset_images"),
    "your webcam negatives (should be 0)": os.path.join(base, "backend", "storage", "negatives_user"),
    "your damaged photos (should detect)": os.path.join(base, "damaged_photos"),
}
for name, path in folders.items():
    if not os.path.isdir(path):
        print(name, "-> folder missing, skipping")
        continue
    for conf in (0.25, 0.4, 0.5, 0.6):
        n_img = hit_imgs = n_det = 0
        for r in m.predict(path, conf=conf, imgsz=640, verbose=False, stream=True):
            n_img += 1
            n_det += len(r.boxes)
            hit_imgs += int(len(r.boxes) > 0)
        print(f"{name} | conf {conf}: {hit_imgs}/{n_img} images flagged, {n_det} boxes")
