"""Camera-axis convention experiment; select only by training/optical stability, no GPS scoring."""
import json
from pathlib import Path
import numpy as np
from zenith.full_field import fit_projection,optical_rays,bound_reached,axis_angle_deg
from zenith.navigation import solve_from_gravity,unit_rows
from zenith.series_calibration import fit_robust_alignment
ROOT=Path(__file__).resolve().parent;folder=ROOT/'capture_series/new_iphone17_search'
expanded=json.loads((folder/'expanded_experiment.json').read_text(encoding='utf-8'));meta=json.loads((folder/'manifest.json').read_text(encoding='utf-8'));records=[]
for row in expanded['results']:
 if row['split']!='calibration' or row['status']!='sky_identified':continue
 index=row['asset'];plate=json.loads((folder/f'plate_{index}.json').read_text(encoding='utf-8'))
 if plate.get('projection_model')!='full_native_radial_polynomial':continue
 m=next(x['metadata'] for x in meta if x['sha256']==row['sha256'])
 xy=np.array([[x['x']+.5,x['y']+.5] for x in plate['stars']]);ra=np.array(plate['ra_deg']);dec=np.array(plate['dec_deg']);r=np.deg2rad(ra);d=np.deg2rad(dec);xyz=np.column_stack([np.cos(d)*np.cos(r),np.cos(d)*np.sin(r),np.sin(d)])
 initial=plate['projection_parameters'];p,rotation,_=fit_projection(xy,xyz,initial,size=(4032,3024),free_centre=False)
 folds=[]
 for k in range(5):
  held=np.arange(len(xy))%5==k;q,qrot,_=fit_projection(xy[~held],xyz[~held],p,size=(4032,3024),free_centre=False)
  error=np.linalg.norm(optical_rays(xy[held],q)@qrot.T-xyz[held],axis=1)*206265
  folds.append({'rms_arcsec':float(np.sqrt(np.mean(error**2))),'axis_spread_deg':axis_angle_deg(qrot[:,2],rotation[:,2]),'bound_reached':bound_reached(q)})
 good=not bound_reached(p) and all(f['rms_arcsec']<180 and f['axis_spread_deg']<.03 and not f['bound_reached'] for f in folds)
 rec={'asset':index,'optical_gate_passed':good,'folds':folds,'parameters':p.tolist(),'up':row['up'],'original_prediction':row['prediction']}
 if good:
  result=solve_from_gravity(optical_rays(xy,p),ra,dec,m['utc_from_exif'],row['up'],orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
  rec['fixed_prediction']=result
 records.append(rec);print(index,good,flush=True)
report={'gps_used_for_fit':False,'deployed':False,'records':records};valid=[x for x in records if x['optical_gate_passed']]
for key in ['original_prediction','fixed_prediction']:
 try:report[key+'_calibration']=fit_robust_alignment([x[key]['rotation_camera_to_itrs'] for x in valid],[x['up'] for x in valid])
 except Exception as e:report[key+'_failure']={'reason':str(e),'diagnostics':getattr(e,'diagnostics',None)}
(folder/'fixed_axis_calibration_probe.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print({k:v for k,v in report.items() if k!='records'},flush=True)
