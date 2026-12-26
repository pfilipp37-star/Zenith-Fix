"""GPS-free new-phone calibration experiment; never changes production profiles."""
import json,time,hashlib
from pathlib import Path
import numpy as np
from zenith.plate import solve_photo
from zenith.full_field import refine_plate
from zenith.navigation import solve_from_gravity,unit_rows
from zenith.series_calibration import fit_alignment,CalibrationQualityError
ROOT=Path(__file__).resolve().parent
folder=ROOT/'capture_series/new_iphone17_search'
rows=json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
train=[13,14,21,22,23,24];test=[17,25]
report={'status':'running','training_assets':train,'test_assets':test,'gps_used_for_fit':False,'deployed':False,'results':[],'assumptions':['One stationary site per source series remains unverified','Native orientation 1 Apple axes are a research hypothesis for this device','One 1x main lens, no digital zoom'],'target_below_19km_confirmed':False}
public=ROOT/'web_navigation/new-series-calibration.json'
def save():
 text=json.dumps(report,indent=2);(folder/'experiment.json').write_text(text,encoding='utf-8');tmp=public.with_suffix('.partial');tmp.write_text(text,encoding='utf-8');tmp.replace(public)
save()
for index in train+test:
 row=next(r for r in rows if Path(r['file']).stem==f'asset_{index}');m=row['metadata'];record={'asset':index,'split':'calibration' if index in train else 'test','model':m.get('model'),'sha256':row['sha256']}
 try:
  assert m['focal_35mm']==24 and m['exif_orientation']=='1' and m['width']>m['height']
  cache=folder/f'plate_{index}.json'
  if cache.exists():plate=json.loads(cache.read_text(encoding='utf-8'))
  else:
   plate=solve_photo(folder/f'working_{index}.png',m['utc_from_exif'],focal_35mm=24)
   plate=refine_plate(folder/f'working_{index}.png',plate)
   cache.write_text(json.dumps(plate,indent=2),encoding='utf-8')
  up=unit_rows(np.asarray(m['apple_acceleration_vector'])[[1,0,2]])
  prediction=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],m['utc_from_exif'],up,orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
  record.update(status='sky_identified',stars=plate['star_count'],prediction=prediction,up=up.tolist())
 except Exception as error:record.update(status='unusable',reason=str(error))
 report['results'].append(record);save();print(index,record['status'],record.get('stars'),flush=True)
valid=[r for r in report['results'] if r['split']=='calibration' and r['status']=='sky_identified']
try:
 calibration=fit_alignment([r['prediction']['rotation_camera_to_itrs'] for r in valid],[r['up'] for r in valid])
 report['calibration']=calibration
 correction=np.asarray(calibration['nominal_camera_to_calibrated_camera'])
 for r in report['results']:
  if r['split']!='test' or r['status']!='sky_identified':continue
  plate=json.loads((folder/f"plate_{r['asset']}.json").read_text(encoding='utf-8'))
  r['calibrated_prediction']=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],correction@r['up'],orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
 report['status']='internal_fit_passed_external_validation_required'
except (ValueError,CalibrationQualityError) as error:
 report['status']='calibration_rejected';report['reason']=str(error)
 if hasattr(error,'diagnostics'):report['calibration']=error.diagnostics
# All predictions are frozen before opening independent reference metadata.
save()
from PIL import Image
from benchmark_geolocation import distance_km
for r in report['results']:
 if r['split']!='test' or r['status']!='sky_identified':continue
 with Image.open(folder/f"asset_{r['asset']}.jpg") as im:g=im.getexif().get_ifd(34853)
 if not all(k in g for k in [1,2,3,4]):continue
 d=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
 reference=[d(g[2])*(-1 if g[1]=='S' else 1),d(g[4])*(-1 if g[3]=='W' else 1)]
 r['evaluation_reference']=reference;r['nominal_error_km']=distance_km(r['prediction']['latitude'],r['prediction']['longitude'],*reference)
 if 'calibrated_prediction' in r:
  s=r['calibrated_prediction'];r['calibrated_error_km']=distance_km(s['latitude'],s['longitude'],*reference)
save();print('FINAL',report['status'],report.get('reason'),flush=True)
