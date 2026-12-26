"""Additional new captures, using a frozen GPS-free calibration without refitting."""
import json,hashlib
from pathlib import Path
import numpy as np
from zenith.plate import solve_photo
from zenith.full_field import refine_plate
from zenith.navigation import solve_from_gravity,unit_rows
ROOT=Path(__file__).resolve().parent;folder=ROOT/'capture_series/new_iphone17_search';public=ROOT/'web_navigation/new-series-calibration.json'
r=json.loads((folder/'experiment.json').read_text(encoding='utf-8'));rows=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
correction=np.asarray(r['calibration']['nominal_camera_to_calibrated_camera']);r['frozen_correction_sha256']=hashlib.sha256(correction.tobytes()).hexdigest();r['additional_test_assets']=[4,26,30];r['status']='checking_additional_captures_frozen_calibration'
def save():
 text=json.dumps(r,indent=2);(folder/'experiment.json').write_text(text,encoding='utf-8');tmp=public.with_suffix('.partial');tmp.write_text(text,encoding='utf-8');tmp.replace(public)
save()
for index in [4,26,30]:
 row=next(x for x in rows if Path(x['file']).stem==f'asset_{index}');m=row['metadata'];record={'asset':index,'split':'test','model':m.get('model'),'sha256':row['sha256'],'frozen_profile_sha256':r['frozen_correction_sha256']}
 try:
  assert m['focal_35mm']==24 and m['exif_orientation']=='1' and m['width']>m['height']
  cache=folder/f'plate_{index}.json'
  if cache.exists():plate=json.loads(cache.read_text(encoding='utf-8'))
  else:
   plate=refine_plate(folder/f'working_{index}.png',solve_photo(folder/f'working_{index}.png',m['utc_from_exif'],focal_35mm=24))
   cache.write_text(json.dumps(plate,indent=2),encoding='utf-8')
  up=unit_rows(np.asarray(m['apple_acceleration_vector'])[[1,0,2]])
  args=(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],m['utc_from_exif'])
  nominal=solve_from_gravity(*args,up,orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
  calibrated=solve_from_gravity(*args,correction@up,orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
  record.update(status='sky_identified',stars=plate['star_count'],prediction=nominal,calibrated_prediction=calibrated)
 except Exception as e:record.update(status='unusable',reason=str(e))
 r['results'].append(record);save();print(index,record['status'],record.get('stars'),flush=True)
# New predictions are saved before opening their EXIF reference positions.
from PIL import Image
from benchmark_geolocation import distance_km
for record in r['results']:
 if record['asset'] not in [4,26,30] or record['status']!='sky_identified':continue
 with Image.open(folder/f"asset_{record['asset']}.jpg") as im:g=im.getexif().get_ifd(34853)
 if not all(k in g for k in [1,2,3,4]):continue
 d=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
 reference=[d(g[2])*(-1 if g[1]=='S' else 1),d(g[4])*(-1 if g[3]=='W' else 1)]
 record['evaluation_reference']=reference
 for key,target in [('prediction','nominal_error_km'),('calibrated_prediction','calibrated_error_km')]:
  s=record[key];record[target]=distance_km(s['latitude'],s['longitude'],*reference)
r['status']='completed_not_deployed';r['target_below_19km_confirmed']=False
r['evaluation_scope']='New captures from one published physical phone series; not a universal model calibration or surveyed reference.'
save();print([(x['asset'],x.get('nominal_error_km'),x.get('calibrated_error_km')) for x in r['results'] if x['split']=='test'],flush=True)
