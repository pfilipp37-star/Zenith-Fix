"""Catalogue-only discovery on off-centre regions; never a geolocation result.

Crop-centred attitudes are deliberately NOT passed to the navigation solver.
Matched native pixel coordinates must be refitted to the full-image projection.
"""
import json, sys, time, hashlib
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
import tetra3
from zenith.plate import solver
from scipy.spatial import cKDTree

root=Path(__file__).resolve().parent
path=Path(sys.argv[1]) if len(sys.argv)>1 else Path('C:/Codex/zenith-fix/reports/navigation/phone_candidates_2/00.jpg')
label=sys.argv[2] if len(sys.argv)>2 else path.stem
rectified='--rectify' in sys.argv
out=root/'capture_series/sliding';out.mkdir(exist_ok=True)
with Image.open(path) as im:rgb=np.asarray(ImageOps.exif_transpose(im).convert('RGB'))
h,w=rgb.shape[:2];attempts=[];matches=[];start=time.monotonic()
for size,frac in [(1400,(.5,.25)),(1024,(.5,.25)),(1400,(.25,.25)),(1400,(.75,.25)),(1400,(.5,.45)),(1024,(.25,.45)),(1024,(.75,.45))]:
    x0=int(np.clip(w*frac[0]-size/2,0,w-size));y0=int(np.clip(h*frac[1]-size/2,0,h-size))
    crop=rgb[y0:y0+size,x0:x0+size].mean(axis=2)
    fov=np.rad2deg(2*np.arctan(size*43.2666153/(2*np.hypot(w,h)*24)))
    for sigma in [5,9]:
        centroids=tetra3.get_centroids_from_image(crop,sigma=sigma,min_area=4,max_area=250,max_axis_ratio=2.5,max_returned=80,binary_open=True)
        native=centroids+np.array([y0,x0])
        if rectified and len(centroids):
            focal=np.hypot(w,h)*24/43.2666153
            axis=np.array([(x0+size/2-w/2)/focal,(y0+size/2-h/2)/focal,1.]);axis/=np.linalg.norm(axis)
            ex=np.array([1.,0.,-axis[0]/axis[2]]);ex/=np.linalg.norm(ex)
            ey=np.cross(axis,ex);basis=np.column_stack([ex,ey,axis])
            vectors=np.column_stack([(native[:,1]-w/2)/focal,(native[:,0]-h/2)/focal,np.ones(len(native))])@basis
            centroids=np.column_stack([focal*vectors[:,1]/vectors[:,2]+size/2,focal*vectors[:,0]/vectors[:,2]+size/2])
            keep=np.all((centroids>0)&(centroids<size),axis=1);centroids=centroids[keep];native=native[keep]
        result=solver().solve_from_centroids(centroids,(size,size),pattern_checking_stars=20,match_radius=.004,
            match_threshold=1e-10,solve_timeout=3500,distortion=(-.12,.12),return_matches=True,
            fov_estimate=fov,fov_max_error=max(3,.2*fov))
        row={'size':size,'x0':x0,'y0':y0,'sigma':sigma,'centroids':len(centroids),'matches':result.get('Matches'),'rmse':result.get('RMSE')}
        attempts.append(row);print(label,row,flush=True)
        # Discovery limit only. Global-camera fit and withheld-star checks follow;
        # no raw tile attitude is eligible for deployment.
        if result.get('Matches') is not None and result['Matches']>=8 and result['RMSE']<=300:
            distances,indices=cKDTree(centroids).query(np.asarray(result['matched_centroids']))
            assert np.max(distances)<.1,'Matched centroids must map back to original pixels'
            matches.append({'crop':[x0,y0,size,size],'result':result,'native_centroids_yx':native[indices], 'rectified':rectified})
            break
    if len(matches)>=5:break
payload={'file':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'size':[w,h],
         'matches':matches,'attempts':attempts,'gps_used':False,'seconds':time.monotonic()-start}
(out/(label+'.json')).write_text(json.dumps(payload,indent=2,default=lambda v:v.tolist() if isinstance(v,np.ndarray) else float(v)),encoding='utf-8')
print('COMPLETE',label,'accepted regions',len(matches),'seconds',payload['seconds'],flush=True)
