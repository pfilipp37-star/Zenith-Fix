"""Joint robust optical/attitude fitting; no geographic-reference input."""
import json,warnings,time
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from astropy.coordinates import SkyCoord
from astropy.time import Time
from astropy import units as u
from zenith.navigation import unit_rows,proper_rotation,solve_from_gravity,parse_utc
from zenith.calibration import apple_metadata_up
from zenith.star_catalog import load_catalogue
from zenith.full_field import optical_rays,refine_psf,refinement_passes
from PIL import Image

root=Path(__file__).resolve().parent
catalog=load_catalogue();lookup={int(s[0]):s for s in catalog}
sources=json.loads((root/'capture_series/full_field_psf_predictions.json').read_text())
outputs=[]
def fit(xy,xyz,initial,free_centre,weights):
    lower=[initial[0]*.85,1814.4,1310.4,-.4,-.4];upper=[initial[0]*1.15,2217.6,1713.6,.4,.4]
    seed=np.array(initial,float).copy()
    if not free_centre:
        lower[1:3]=[2016-1e-8,1512-1e-8];upper[1:3]=[2016+1e-8,1512+1e-8];seed[1:3]=[2016,1512]
    r0,_=proper_rotation(optical_rays(xy,seed),xyz)
    weight=weights/np.mean(weights)
    def unpack(x):return x[:5],Rotation.from_rotvec(x[5:]).as_matrix()@r0
    def residual(x):
        p,r=unpack(x)
        return ((optical_rays(xy,p)@r.T-xyz)*np.sqrt(weight[:,None])).ravel()
    result=least_squares(residual,np.r_[np.clip(seed,np.array(lower)+1e-10,np.array(upper)-1e-10),[0,0,0]],
                         bounds=(np.r_[lower,[-.05]*3],np.r_[upper,[.05]*3]),
                         x_scale=[100,50,50,.05,.05,.005,.005,.005],loss='soft_l1',f_scale=np.deg2rad(.008),
                         max_nfev=1500,ftol=1e-12,gtol=1e-12,xtol=1e-12)
    return *unpack(result.x),result

for source in sources:
    ident=source['id'];state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    selected=np.array([lookup[s['hip']] for s in source['native_stars']])
    stars=SkyCoord(ra=selected[:,1]*u.deg,dec=selected[:,2]*u.deg,pm_ra_cosdec=selected[:,4]*u.mas/u.yr,
                   pm_dec=selected[:,5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore');stars=stars.apply_space_motion(new_obstime=Time(parse_utc(plate['utc'])))
    stars=SkyCoord(ra=stars.ra,dec=stars.dec,frame='icrs');xyz=unit_rows(stars.cartesian.xyz.value.T)
    xy=np.array([[s['x']+.5,s['y']+.5] for s in source['native_stars']])
    with Image.open(root/'navigation_runs'/ident/'working.png') as im:gray=np.asarray(im).mean(axis=2)
    weights=[]
    for point in xy:
        m=refine_psf(gray,point);weights.append(m[1] if m is not None else 1.)
    weights=np.array(weights)
    initial=np.array(source['parameters'])
    free,rotation,result=fit(xy,xyz,initial,True,weights)
    fixed,_,_=fit(xy,xyz,np.array(source['fixed_parameters']),False,weights)
    folds=[]
    for fold in range(5):
        train=np.arange(len(xy))%5!=fold;held=~train
        a,ar,diagnostic=fit(xy[train],xyz[train],free,True,weights[train])
        b,br,_=fit(xy[train],xyz[train],fixed,False,weights[train])
        def held_error(p,r):
            delta=optical_rays(xy[held],p)@r.T-xyz[held]
            return float(np.rad2deg(np.sqrt(np.mean(np.sum(delta**2,axis=1))))*3600)
        axis=ar[:,2];axis0=rotation[:,2]
        spread=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(axis,axis0)),np.dot(axis,axis0))))
        folds.append({'fold':fold,'stars':int(held.sum()),'fixed_centre_arcsec':held_error(b,br),'free_centre_arcsec':held_error(a,ar),'axis_spread_deg':spread,
                      'parameters':a.tolist(),'nfev':diagnostic.nfev,'optimizer_success':bool(diagnostic.success),'cost':float(diagnostic.cost)})
    passed=refinement_passes(folds,free,(4032,3024))
    prediction=solve_from_gravity(optical_rays(xy,free),stars.ra.deg,stars.dec.deg,plate['utc'],
                                 apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    outputs.append({'id':ident,'parameters':free.tolist(),'folds':folds,'internal_checks_passed':passed,
                    'prediction':prediction,'gps_used_for_fit':False,'deployed':False,'optimizer_success':bool(result.success)})
    rms=np.sqrt(sum(r['free_centre_arcsec']**2*r['stars'] for r in folds)/len(xy))
    print(ident,'passed',passed,'CV',rms,'max axis',max(r['axis_spread_deg'] for r in folds),'parameters',free,
          'frozen position',prediction['latitude'],prediction['longitude'],flush=True)
(root/'capture_series/robust_bundle_predictions.json').write_text(json.dumps(outputs,indent=2),encoding='utf-8')
