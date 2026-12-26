"""Fit full-image optics on newly solved real frames, excluding both controls.

No EXIF GPS or reference location enters this program. Star directions and native
image coordinates constrain optics; per-image attitudes are nuisance rotations.
"""
import json, hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from astropy.coordinates import SkyCoord
from astropy import units as u
from zenith.navigation import proper_rotation, unit_rows, solve_from_gravity
from zenith.plate import catalogue_at_time
from zenith.calibration import apple_metadata_up

root=Path(__file__).resolve().parent
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
heldout={'d9b20d3d13c03c86688a690ab1bbf03092a28e3a4a806273430fd4486e1818ba',
         'dafbdf42cf939ae32562bd8beb7a1264dd35fb12764e262398435bddef126d7f'}
observations=[]
for name in ['00_rectified','08_rectified']:
    discovery=json.loads((root/'capture_series/sliding'/f'{name}.json').read_text())
    assert discovery['sha256'] not in heldout
    meta=next(r for r in manifest if r.get('sha256')==discovery['sha256'])
    assert meta['model']=='iPhone 16 Pro Max' and meta['focal_35mm']==24 and meta['exif_orientation']=='1'
    unique={}
    for region in discovery['matches']:
        for hip,yx in zip(region['result']['matched_catID'],region['native_centroids_yx']):
            unique.setdefault(int(hip),[]).append(yx)
    ids=[];pixels=[]
    for hip,yx in unique.items():
        yx=np.asarray(yx,float)
        if np.max(np.linalg.norm(yx-yx.mean(axis=0),axis=1))>3:continue
        ids.append(hip);pixels.append(yx.mean(axis=0)[::-1])
    ra,dec,used=catalogue_at_time(ids,meta['utc_from_exif'],None)
    xyz=unit_rows(SkyCoord(ra=np.array(ra)*u.deg,dec=np.array(dec)*u.deg).cartesian.xyz.value.T)
    observations.append({'name':name,'sha256':discovery['sha256'],'metadata':meta,
                         'xy':np.array(pixels)[used],'hips':np.array(ids)[used], 'xyz':xyz})

# Direct observed-radius -> ideal-radius polynomial, with square pixels.
# This is a separate full-image model, NOT Tetra3's crop-centred k parameter.
def rays(xy,p):
    f,cx,cy,k1,k2=p
    uv=(np.asarray(xy)-[cx,cy])/f
    r2=np.sum(uv**2,axis=1)
    uv*= (1+k1*r2+k2*r2*r2)[:,None]
    return unit_rows(np.column_stack([uv,np.ones(len(uv))]))

initial=np.array([np.hypot(4032,3024)*24/43.2666153,2016.,1512.,0.,0.])
lower=[initial[0]*.85,1816.,1312.,-.3,-.3]
upper=[initial[0]*1.15,2216.,1712.,.3,.3]

def fit(masks,free_centre=True,seed=initial):
    lo=np.array(lower);hi=np.array(upper)
    if not free_centre:lo[1:3]=initial[1:3]-1e-8;hi[1:3]=initial[1:3]+1e-8
    def residual(p):
        values=[]
        for o,mask in zip(observations,masks):
            if mask.sum()<5:continue
            a=rays(o['xy'],p)[mask];b=o['xyz'][mask]
            rotation,_=proper_rotation(a,b)
            values.extend((a@rotation.T-b).ravel())
        return np.array(values)
    return least_squares(residual,np.clip(seed,lo+1e-10,hi-1e-10),bounds=(lo,hi),
                         x_scale=[100,50,50,.05,.05],loss='soft_l1',f_scale=np.deg2rad(.01),
                         max_nfev=1000,ftol=1e-11,xtol=1e-11,gtol=1e-11)

masks=[np.ones(len(o['xy']),dtype=bool) for o in observations]
preliminary=fit(masks)
for i,o in enumerate(observations):
    _,errors=proper_rotation(rays(o['xy'],preliminary.x),o['xyz'])
    masks[i]=errors<.1
    print(o['name'],'matches',len(errors),'inliers',masks[i].sum(),'rms arcsec',np.sqrt(np.mean(errors**2))*3600,flush=True)
fit_result=fit(masks,seed=preliminary.x)
fixed_result=fit(masks,free_centre=False)
folds=[]
for fold in range(5):
    train=[mask & (np.arange(len(mask))%5!=fold) for mask in masks]
    free=fit(train,seed=fit_result.x);fixed=fit(train,free_centre=False,seed=fixed_result.x)
    row={'fold':fold,'parameters':free.x.tolist(),'photos':[]}
    for o,mask,train_mask in zip(observations,masks,train):
        held=mask & ~train_mask
        if not held.any():continue
        before=rays(o['xy'],fixed.x);after=rays(o['xy'],free.x)
        r0,_=proper_rotation(before[train_mask],o['xyz'][train_mask]);r1,_=proper_rotation(after[train_mask],o['xyz'][train_mask])
        e0=np.sqrt(np.mean(np.sum((before[held]@r0.T-o['xyz'][held])**2,axis=1)))
        e1=np.sqrt(np.mean(np.sum((after[held]@r1.T-o['xyz'][held])**2,axis=1)))
        full_r,_=proper_rotation(rays(o['xy'],fit_result.x)[mask],o['xyz'][mask])
        v1=r1[:,2];vfull=full_r[:,2]
        spread=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(v1,vfull)),np.dot(v1,vfull)))
        row['photos'].append({'name':o['name'],'stars':int(held.sum()),'fixed_centre_arcsec':float(np.rad2deg(e0)*3600),
                              'free_centre_arcsec':float(np.rad2deg(e1)*3600),'axis_spread_deg':float(spread)})
    folds.append(row)
allchecks=[p for f in folds for p in f['photos']]
before=sum(p['fixed_centre_arcsec']**2*p['stars'] for p in allchecks)/sum(p['stars'] for p in allchecks)
after=sum(p['free_centre_arcsec']**2*p['stars'] for p in allchecks)/sum(p['stars'] for p in allchecks)
checks={'heldout_star_rms_before_arcsec':float(np.sqrt(before)),'heldout_star_rms_after_arcsec':float(np.sqrt(after)),
        'max_axis_cv_spread_deg':max(p['axis_spread_deg'] for p in allchecks),
        'centre_not_on_bound':bool(np.max(np.abs(fit_result.x[1:3]-initial[1:3]))<195)}
accepted=after<before*.95**2 and checks['max_axis_cv_spread_deg']<.05 and checks['centre_not_on_bound']
report={'parameters':fit_result.x.tolist(),'parameter_names':['focal_px','cx_px','cy_px','observed_to_ideal_k1','observed_to_ideal_k2'],
        'fixed_centre_parameters':fixed_result.x.tolist(),'calibration_photo_sha256':[o['sha256'] for o in observations],
        'heldout_photo_sha256':sorted(heldout),'controls_in_fit':False,'gps_used_for_fit':False,
        'photos':[{'name':o['name'],'matched_stars':len(o['xy']),'accepted_stars':int(mask.sum())} for o,mask in zip(observations,masks)],
        'folds':folds,'checks':checks,'internal_optical_checks_passed':bool(accepted),
        'imu_alignment_calibrated':False,'deployed':False,'predictions':[]}
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    xy=np.array([[s['x']+.5,s['y']+.5] for s in plate['stars']])
    prediction=solve_from_gravity(rays(xy,fit_result.x),plate['ra_deg'],plate['dec_deg'],plate['utc'],
                                 apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    report['predictions'].append({'id':ident,'prediction':prediction})
(root/'capture_series/real_series_optics_predictions.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('PARAMETERS',report['parameters'],'CHECKS',checks,'PASSED',bool(accepted),flush=True)
print('FROZEN PREDICTIONS',[(r['id'],r['prediction']['latitude'],r['prediction']['longitude']) for r in report['predictions']],flush=True)

if __name__=='__main__':pass
