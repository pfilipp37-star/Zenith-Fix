"""Exercise the same importable adapter that a Zenith Fix application can call."""
import json
from pathlib import Path
from zenith.integration import ZenithFixDetector
ROOT=Path(__file__).resolve().parent
def main():
 d=ZenithFixDetector(ROOT/'weights/star_detector_prototype.pt',allow_prototype=True)
 r=d.detect(ROOT/'data/gallery/lt_skycama_a_e_20260115_201.fits.gz')
 (ROOT/'reports/example_detections.json').write_text(json.dumps(r),encoding='utf-8')
 assert r['all_pixels_covered'] and r['width']==1392 and r['height']==1040
 assert r['model_status']=='prototype'
 print(json.dumps({'adapter_smoke_test':'passed','image_dimensions':[r['width'],r['height']],'detections':len(r['stars']),'all_pixels_covered':r['all_pixels_covered']}))
if __name__=='__main__':main()
