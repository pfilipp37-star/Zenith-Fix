"""Audit same physical main camera's digital-zoom exposures, without GPS.

These are a separate experimental projection configuration. They must not be
silently treated as six independent 1x calibration captures.
"""
import json,time,hashlib
from pathlib import Path
import numpy as np
from PIL import Image
import tetra3
from zenith.plate import solver

root=Path(__file__).resolve().parent
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
old=Path('C:/Codex/zenith-fix/reports/navigation/phone_candidates_2')
out=root/'capture_series/sliding';out.mkdir(exist_ok=True)
for index in ['01','05','09','13']:
    p=old/(index+'.jpg');sha=hashlib.sha256(p.read_bytes()).hexdigest()
    meta=next(r for r in manifest if r.get('sha256')==sha)
    with Image.open(p) as im:rgb=np.asarray(im.convert('RGB'))
    h,w=rgb.shape[:2];matches=[];attempts=[];start=time.monotonic()
    for size in [min(h,w),2600]:
        x0=(w-size)//2;y0=(h-size)//2
        crop=rgb[y0:y0+size,x0:x0+size].mean(axis=2)
        fov=np.rad2deg(2*np.arctan(size*43.2666153/(2*np.hypot(w,h)*meta['focal_35mm'])))
        for sigma in [3,5,9]:
            centroids=tetra3.get_centroids_from_image(crop,sigma=sigma,min_area=4,max_area=600,max_axis_ratio=3,max_returned=80,binary_open=True)
            r=solver().solve_from_centroids(centroids,(size,size),pattern_checking_stars=20,match_radius=.004,
                match_threshold=1e-10,solve_timeout=3500,distortion=(-.08,.08),return_matches=True,
                fov_estimate=fov,fov_max_error=2)
            row={'crop':[x0,y0,size,size],'sigma':sigma,'centroids':len(centroids),'matches':r.get('Matches'),'rmse':r.get('RMSE')}
            attempts.append(row);print(index,row,flush=True)
            if r.get('Matches') is not None and r['Matches']>=8 and r['RMSE']<150:
                matches.append({'crop':[x0,y0,size,size],'result':r,'native_centroids_yx':np.asarray(r['matched_centroids'])+[y0,x0]})
                break
        if matches:break
    payload={'file':str(p),'sha256':sha,'size':[w,h],'metadata':meta,'matches':matches,'attempts':attempts,
             'gps_used':False,'seconds':time.monotonic()-start,'projection_configuration':'digital_zoom_main_camera_not_1x'}
    (out/(index+'_zoom.json')).write_text(json.dumps(payload,indent=2,default=lambda v:v.tolist() if isinstance(v,np.ndarray) else float(v)),encoding='utf-8')
    print('COMPLETE',index,'accepted regions',len(matches),flush=True)
