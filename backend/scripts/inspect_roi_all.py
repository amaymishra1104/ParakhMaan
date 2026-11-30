import cv2
import os
import sys
import glob
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.services.scene_gate import SceneGate

sg = SceneGate()
imgs = sorted(glob.glob('../dataset_images/*.jpg'))
print(f'Total images: {len(imgs)}')
for p in imgs:
    fn = os.path.basename(p)
    img = cv2.imread(p)
    h, w = img.shape[:2]
    fa = float(h * w)
    yolo = sg.detect_objects_yolo(img)
    objs = yolo.get('objects', [])
    sal_box, sal_mask, sal_ratio = sg.segment_salient_package(img)
    eval_res = sg.evaluate(img)
    roi = eval_res.get('product_roi')
    status = eval_res.get('status')
    sharpness = eval_res.get('metrics', {}).get('sharpness')
    reason = eval_res.get('reason')
    y_str = ', '.join([f"c{o['cid']}:{(o['area']/fa)*100:.1f}%@y={o['box'][1]}" for o in objs]) if objs else 'None'
    print(f"{fn:12s} | status={status:12s} | reason={str(reason):20s} | sharp={str(sharpness):6s} | ROI={str(roi):24s} | YOLO=[{y_str}] | SalientRatio={sal_ratio:.2f}")
