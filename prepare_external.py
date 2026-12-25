"""Import existing astrometric matches from different cameras as SILVER evaluation labels."""
import csv,hashlib,json
from pathlib import Path
from zenith.image_io import read_rgb
ROOT=Path(__file__).resolve().parent
def add(frame_id,path,split,location):
 base=ROOT/'data/ascal/allsky_systems/ascal-oja-data/allsky_systems'
 meta=next(r for r in csv.DictReader((base/'systems.csv').open(encoding='utf-8')) if r['id']==frame_id)
 pairs=list(csv.DictReader((base/'results'/frame_id/'pairs.csv').open()))
 im=read_rgb(ROOT/path);w,h=im.size
 if (w,h)!=(int(meta['width']),int(meta['height'])):raise ValueError(f'Native decode size mismatch {(w,h)} vs source {(meta["width"],meta["height"])}')
 stars=[{'x':float(s['x']),'y':float(s['y']),'hip':int(s['hip']),'provenance':'independent_camera_source_catalog_inlier; residual<=1px'} for s in pairs if s['inlier']=='1' and float(s['residual_px'])<=1]
 ann={'version':1,'image_sha256':hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),'image':path,'width':w,'height':h,
 'coordinate_system':'raw decoded array, top-left origin, no flip/no resize; FITS/RAW 1..99.9 percentile display scaling',
 'label_quality':'silver_source_catalog_inlier; different site and camera from training','training_authorized':False,
 'stars':stars,'reviewed_background':[],'ignore_rectangles':[],
 'confounders':dict.fromkeys(['aircraft','satellites','noise','clouds','streetlights'],'unreviewed'),
 'source':'https://zenodo.org/records/23764194','location_id':location,'session_id':location+'_'+meta['utc_start'][:10],
 'capture_utc':meta['utc_start']+'Z','split':split,'exposure_s':float(meta['exposure_s'])}
 out=ROOT/'annotations'/f'{frame_id}.json';out.write_text(json.dumps(ann,indent=2))
 indexfile=ROOT/'annotations/index.json';idx=json.loads(indexfile.read_text());idx=[x for x in idx if x.get('location_id')!=location]
 idx.append({'image':'../'+path,'annotation':out.name,'split':split,'location_id':location,'session_id':ann['session_id'],'sha256':ann['image_sha256']});indexfile.write_text(json.dumps(idx,indent=2))
 print(json.dumps({'frame':frame_id,'split':split,'labels':len(stars),'dimensions':[w,h]}))
if __name__=='__main__':
 add('lt_skycama_20260115T2311','data/gallery/lt_skycama_a_e_20260115_201.fits.gz','validation','Liverpool_LaPalma')
 dfn=ROOT/'data/gallery/dfn/029_2020-06-19_193030_E_DSC_1259.NEF'
 if dfn.exists():add('dfn029_0619_1930',dfn.relative_to(ROOT).as_posix(),'test','DFN_Forrest')
