"""Catalogue-only camera fit in float64; no geographic reference inputs."""
import json,copy,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from astropy.coordinates import SkyCoord
from astropy import units as u
from zenith.navigation import proper_rotation,unit_rows,solve_from_gravity
from zenith.calibration import apple_metadata_up
root=Path(__file__).resolve().parent
outputs=[]
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    j=json.loads((root/'navigation_runs'/ident/'status.json').read_text());p=j['result']['plate'];n=len(p['stars'])
    x0,y0,w,h=p['crop']
    xy=np.array([[s['x']+.5-x0,s['y']+.5-y0] for s in p['stars']],float)
    xyz=unit_rows(SkyCoord(ra=np.array(p['ra_deg'])*u.deg,dec=np.array(p['dec_deg'])*u.deg).cartesian.xyz.value.T)
    initial=np.array([p['fov_crop_deg'],p['distortion'],0.,0.])
    def rays(v):
        delta=xy-np.array([w/2+v[2]*w,h/2+v[3]*h])
        radius2=np.sum(delta**2,axis=1)*(2/w)**2
        delta=delta*((1-v[1]*radius2)/(1-v[1]))[:,None]
        focal=w/(2*np.tan(np.deg2rad(v[0])/2))
        return unit_rows(np.column_stack([delta,np.full(n,focal)]))
    def fit(mask,centre='--fixed-centre' not in sys.argv):
        def residual(v):
            a=rays(v);r,_=proper_rotation(a[mask],xyz[mask]);return (a[mask]@r.T-xyz[mask]).ravel()
        bound=.05 if centre else 1e-12
        return least_squares(residual,initial,bounds=([initial[0]*.95,-.15,-bound,-bound],[initial[0]*1.05,.15,bound,bound]),x_scale=[1,.01,.01,.01],loss='soft_l1',f_scale=np.deg2rad(.01),max_nfev=1000)
    result=fit(np.ones(n,dtype=bool));a=rays(result.x);rotation,error=proper_rotation(a,xyz)
    fold=[];fold_rot=[]
    for k in range(5):
        mask=np.arange(n)%5!=k;heldout=~mask
        fitted=fit(mask);r,_=proper_rotation(rays(fitted.x)[mask],xyz[mask]);fold_rot.append(r)
        b=rays(initial);r0,_=proper_rotation(b[mask],xyz[mask])
        before=np.sqrt(np.mean(np.sum((b[heldout]@r0.T-xyz[heldout])**2,axis=1)))
        after=np.sqrt(np.mean(np.sum((rays(fitted.x)[heldout]@r.T-xyz[heldout])**2,axis=1)))
        fold.append({'before_arcsec':float(np.rad2deg(before)*3600),'after_arcsec':float(np.rad2deg(after)*3600),'parameters':fitted.x.tolist()})
    axis=rotation@np.array([0,0,1.]);spread=[float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(r@np.array([0,0,1.]),axis)),np.dot(r@np.array([0,0,1.]),axis)))) for r in fold_rot]
    q=copy.deepcopy(p);q['camera_rays']=a.tolist()
    prediction=solve_from_gravity(a,p['ra_deg'],p['dec_deg'],p['utc'],apple_metadata_up(j['metadata']),orientation_source='apple_documented_nominal_axes')
    outputs.append({'id':ident,'parameters':result.x.tolist(),'fit_rms_arcsec':float(np.sqrt(np.mean(error**2))*3600),'folds':fold,'axis_cv_spread_deg':spread,'prediction':prediction,'gps_used_for_fit':False})
    print(ident,'params',result.x,'rms',outputs[-1]['fit_rms_arcsec'],'cv',fold,'axis spread',spread,flush=True)
(root/('capture_series/fixed_centre_predictions.json' if '--fixed-centre' in sys.argv else 'capture_series/principal_point_predictions.json')).write_text(json.dumps(outputs,indent=2))
print([(r['prediction']['latitude'],r['prediction']['longitude']) for r in outputs])
