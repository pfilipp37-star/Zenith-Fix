"""Add physically excluded optical-field negatives to training images only."""
import json,shutil,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
def main():
    old=ROOT/'annotations';new=ROOT/'annotations_v2';new.mkdir(exist_ok=True)
    index=json.loads((old/'index.json').read_text());cal=json.loads((ROOT/'data/ascal/analysis/ascal-oja-data/data/legacy_calibration.json').read_text())
    evidence=[]
    for row in index:
        a=json.loads((old/row['annotation']).read_text(encoding='utf-8'))
        if row['split']=='train':
            if not a.get('stars'):a['training_authorized']=False
            else:
                w,h=a['width'],a['height'];rects=[[0,0,512,512],[w-512,0,w,512],[0,h-512,512,h],[w-512,h-512,w,h]]
                for x,y,x2,y2 in rects:
                    nearest=np.array([np.clip(cal['cx'],x,x2),np.clip(cal['cy'],y,y2)])
                    distance=float(np.linalg.norm(nearest-[cal['cx'],cal['cy']]))
                    assert distance>cal['R']+100,'Region is not safely outside the optical hemisphere'
                a['reviewed_background']=rects+a.get('reviewed_background',[])[0:4]
                a['negative_evidence']='Conservative corners >100px outside published fixed-camera hemispheric boundary; excludes direct celestial sources; original pixels only.'
                evidence.append({'image':row['image'],'rectangles':rects,'source_calibration':cal['name'],'minimum_margin_px':min(float(np.linalg.norm(np.array([np.clip(cal['cx'],x,x2),np.clip(cal['cy'],y,y2)])-[cal['cx'],cal['cy']]))-cal['R'] for x,y,x2,y2 in rects)})
        (new/row['annotation']).write_text(json.dumps(a,ensure_ascii=False,indent=2),encoding='utf-8')
    (new/'index.json').write_text(json.dumps(index,indent=2))
    (ROOT/'reports/v2_negative_evidence.json').write_text(json.dumps(evidence,indent=2))
    print('Training images with expanded real negatives:',len(evidence))
if __name__=='__main__':main()
