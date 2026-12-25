import csv,hashlib,json
from collections import defaultdict
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image
ROOT=Path(__file__).resolve().parent
def main():
 src=ROOT/'data/ascal/analysis/ascal-oja-data/data';frames=ROOT/'data/ascal/frames/ascal-oja-data/frames';out=ROOT/'annotations';out.mkdir(exist_ok=True)
 meta={}
 for name in ['manifest_robustness.csv','manifest_clear.csv','image_manifest.csv']:
  for r in csv.DictReader((src/name).open(encoding='utf-8')):meta[r['file']]=meta.get(r['file'],{})|r
 hashes={line.split()[1]:line.split()[0] for line in (frames/'SHA256SUMS').read_text().splitlines() if line.strip()}
 stars=defaultdict(list)
 for s in csv.DictReader((src/'report07_pairs.csv').open(encoding='utf-8')):
  if float(s['dist0'])<=1 and int(s['n_cand'])==1 and float(s['alt'])>=15 and float(s['mag'])<=5:
   stars[s['file']].append({'x':float(s['x']),'y':float(s['y']),'hip':int(s['hip']),'provenance':'source_catalog_silver; dist0<=1px; unique candidate; alt>=15deg; mag<=5'})
 index=[];summary=[]
 for p in sorted(frames.glob('*.jpg')):
  m=meta[p.name];digest=hashlib.sha256(p.read_bytes()).hexdigest()
  if digest!=hashes[p.name]:raise ValueError('source image hash mismatch')
  with Image.open(p) as im:im.load();w,h=im.size
  labels=list({s['hip']:s for s in stars[p.name]}.values())
  ann={'version':1,'image_sha256':digest,'image':p.relative_to(ROOT).as_posix(),'width':w,'height':h,
   'coordinate_system':'raw decoded pixels, top-left origin, x right, y down, zero based',
   'label_quality':'silver_source_catalog_matches_not_manual_ground_truth','training_authorized':True,
   'positive_radius_px':2,'stars':labels,'reviewed_background':[],'ignore_rectangles':[],
   'confounders':{'aircraft':'unreviewed','satellites':'unreviewed','noise':'unreviewed','clouds':'source_frame_fraction='+m.get('cloud_fraction','unknown'),'streetlights':'unreviewed'},
   'source':'https://zenodo.org/records/23764194','session_id':'ZRO_'+m['night'],'location_id':'ZRO',
   'capture_utc':datetime.fromisoformat(m['local']).astimezone(timezone.utc).isoformat(),'exposure_s':20,'split':'train'}
  if p.name=='2026_07_05_00_00_00.jpg':
   ann['reviewed_background']=[[1650,2150,1670,2170],[1700,2000,1730,2030],[1400,2150,1430,2180],[1620,2030,1650,2060],[0,0,320,320]]
   ann['negative_review_evidence']='Native 512px audit/ascal_crop.png inspected; rectangles sparse. Other pixels remain unknown.'
  a=out/f'{p.stem}.json'
  if a.exists():
   previous=json.loads(a.read_text(encoding='utf-8'))
   if previous.get('image_sha256')!=digest:raise ValueError('Existing annotation has a different image hash')
  else:a.write_text(json.dumps(ann,ensure_ascii=False,indent=2),encoding='utf-8')
  index.append({'image':'../'+p.relative_to(ROOT).as_posix(),'annotation':a.name,'split':'train','location_id':'ZRO','session_id':ann['session_id'],'sha256':digest})
  summary.append({'file':p.name,'stars':len(labels),'sha256':digest,'source_sha256_match':True,'capture_utc':ann['capture_utc']})
 (out/'index.json').write_text(json.dumps(index,indent=2));(ROOT/'audit/ascal_inventory.json').write_text(json.dumps(summary,indent=2))
 print(json.dumps({'images':len(summary),'labels':sum(x['stars'] for x in summary),'with_labels':sum(x['stars']>0 for x in summary),'nights':len(set(x['session_id'] for x in index))}))
if __name__=='__main__':main()
