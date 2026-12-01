# pip install roboflow    (run once)
import os, glob, shutil, yaml
from roboflow import Roboflow

key = os.environ["ROBOFLOW_API_KEY"]            # set it first, see below
root = "pos_download"
Roboflow(api_key=key).workspace("roboflow-ngkro").project("package-detection-e1ssd") \
    .version(6).download("yolov8", location=root)

y = yaml.safe_load(open(f"{root}/data.yaml"))
names = list(y["names"].values()) if isinstance(y["names"], dict) else y["names"]
keep = names.index("Box_broken")

out = os.path.join("backend", "storage", "pos_control")
os.makedirs(f"{out}/images", exist_ok=True); os.makedirs(f"{out}/labels", exist_ok=True)
n = 0
for lbl in sorted(glob.glob(f"{root}/test/labels/*.txt")):
    rows = ["0 " + " ".join(l.split()[1:]) for l in open(lbl) if l.split() and int(l.split()[0]) == keep]
    if rows:
        stem = os.path.splitext(os.path.basename(lbl))[0]
        imgs = glob.glob(f"{root}/test/images/{stem}.*")
        if imgs:
            shutil.copy(imgs[0], f"{out}/images/")
            open(f"{out}/labels/{stem}.txt", "w").write("\n".join(rows) + "\n")
            n += 1
    if n == 15: break
print(n, "images copied to", out)
