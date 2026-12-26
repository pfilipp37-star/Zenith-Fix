"""Apparent-sky/atmosphere camera fits selected without geographic references."""
import json,warnings,sys
from pathlib import Path
import numpy as np
import erfa
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from astropy.coordinates import SkyCoord,ITRS
from astropy.time import Time
from astropy import units as u
from astropy.utils import iers
from PIL import Image
from zenith.navigation import unit_rows,proper_rotation,parse_utc
from zenith.calibration import apple_metadata_up
from zenith.star_catalog import load_catalogue
from zenith.full_field import optical_rays,refine_psf

iers.conf.auto_download=False
root=Path(__file__).resolve().parent
catalog=load_catalogue();lookup={int(s[0]):s for s in catalog}
rotated='--rotated-profiles' in sys.argv
sources=json.loads((root/('capture_series/rotated_profile_stars.json' if rotated else 'capture_series/full_field_psf_predictions.json')).read_text())
refa,refb=erfa.refco(1013.25,10.,.5,.55)
def refract(vectors,up,scale):
    cosine=np.clip(vectors@up,-1,1);zenith=np.arccos(cosine);observed=zenith.copy()
    for _ in range(4):
        tangent=np.tan(np.minimum(observed,np.deg2rad(77)))
        observed=zenith-scale*(refa*tangent+refb*tangent**3)
    bending=zenith-observed
    direction=(up-vectors*cosine[:,None])/np.maximum(1e-9,np.sin(zenith))[:,None]
    return unit_rows(vectors*np.cos(bending)[:,None]+direction*np.sin(bending)[:,None])
def fit(xy,earth,up,initial,weights,mode):
    seed=np.array(initial,float).copy();r0,_=proper_rotation(optical_rays(xy,seed),earth)
    lower=[seed[0]*.85,1814.4,1310.4,-.4,-.4]+[-.05]*3
    upper=[seed[0]*1.15,2217.6,1713.6,.4,.4]+[.05]*3
    x0=np.r_[seed,[0,0,0]];scales=[100,50,50,.05,.05,.005,.005,.005]
    if mode=='atmosphere':lower+=[.6];upper+=[1.4];x0=np.r_[x0,1.];scales+=[.2]
    weight=weights/np.mean(weights)
    fixed_scale={'apparent':0.,'standard_atmosphere':1.,'weather_low':.8,'weather_high':1.2}.get(mode,0.)
    def unpack(x):return x[:5],Rotation.from_rotvec(x[5:8]).as_matrix()@r0,float(x[8]) if mode=='atmosphere' else fixed_scale
    def residual(x):
        p,r,q=unpack(x);camera=earth@r
        if q:camera=refract(camera,up,q)
        return ((optical_rays(xy,p)-camera)*np.sqrt(weight[:,None])).ravel()
    result=least_squares(residual,x0,bounds=(lower,upper),x_scale=scales,loss='soft_l1',f_scale=np.deg2rad(.008),
                         max_nfev=1500,ftol=1e-12,gtol=1e-12,xtol=1e-12)
    return *unpack(result.x),result

outputs=[]
for source in sources:
    ident=source['id'];state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    selected=np.array([lookup[s['hip']] for s in source['native_stars']])
    stars=SkyCoord(ra=selected[:,1]*u.deg,dec=selected[:,2]*u.deg,pm_ra_cosdec=selected[:,4]*u.mas/u.yr,
                   pm_dec=selected[:,5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore');stars=stars.apply_space_motion(new_obstime=Time(parse_utc(plate['utc'])))
    stars=SkyCoord(ra=stars.ra,dec=stars.dec,frame='icrs')
    earth=unit_rows(stars.transform_to(ITRS(obstime=Time(parse_utc(plate['utc'])))).cartesian.xyz.value.T)
    xy=np.array([[s['x']+.5,s['y']+.5] for s in source['native_stars']]);up=np.array(apple_metadata_up(state['metadata']))
    with Image.open(root/'navigation_runs'/ident/'working.png') as im:gray=np.asarray(im).mean(axis=2)
    weights=[]
    for point in xy:
        measurement=refine_psf(gray,point);weights.append(measurement[1] if measurement is not None else 1.)
    weights=np.array(weights)
    if source.get('source_weights') is not None:weights=np.array(source['source_weights'])
    # Refraction approximation and unconstrained ground features are not used below 15°.
    keep=np.rad2deg(np.arcsin(np.clip(optical_rays(xy,source['parameters'])@up,-1,1)))>15
    xy=xy[keep];earth=earth[keep];weights=weights[keep]
    models=[]
    for mode in ['apparent','atmosphere','standard_atmosphere','weather_low','weather_high']:
        p,r,q,result=fit(xy,earth,up,source['parameters'],weights,mode)
        folds=[]
        for fold in range(5) if mode in ['apparent','atmosphere','standard_atmosphere'] else []:
            train=np.arange(len(xy))%5!=fold;held=~train
            pf,rf,qf,fit_result=fit(xy[train],earth[train],up,p,weights[train],mode)
            target=refract(earth[held]@rf,up,qf) if qf else earth[held]@rf
            delta=optical_rays(xy[held],pf)-target
            rms=float(np.rad2deg(np.sqrt(np.mean(np.sum(delta**2,axis=1))))*3600)
            axis=rf[:,2];axis0=r[:,2]
            spread=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(axis,axis0)),np.dot(axis,axis0))))
            folds.append({'fold':fold,'stars':int(held.sum()),'rms_arcsec':rms,'axis_spread_deg':spread,'refraction_scale':qf,'optimizer_success':bool(fit_result.success)})
        cv=float(np.sqrt(sum(f['rms_arcsec']**2*f['stars'] for f in folds)/len(xy))) if folds else None
        normal=unit_rows(r@up)
        models.append({'mode':mode,'parameters':p.tolist(),'rotation_camera_to_itrs':r.tolist(),'refraction_scale':q,
                       'cv_arcsec':cv,'max_axis_spread_deg':max(f['axis_spread_deg'] for f in folds) if folds else None,
                       'folds':folds,'prediction':{'latitude':float(np.rad2deg(np.arctan2(normal[2],np.hypot(*normal[:2])))),
                                              'longitude':float(np.rad2deg(np.arctan2(normal[1],normal[0]))),'gps_used':False}})
        print(ident,mode,'CV',cv,'axis',models[-1]['max_axis_spread_deg'],'q',q,'frozen',models[-1]['prediction'],flush=True)
    eligible=(models[1]['cv_arcsec']<models[0]['cv_arcsec']*.95 and models[1]['max_axis_spread_deg']<.03
              and .65<models[1]['refraction_scale']<1.35
              and np.ptp([f['refraction_scale'] for f in models[1]['folds']])<.3)
    normals=[np.array(m['rotation_camera_to_itrs'])@up for m in models[2:]]
    weather_spread=max(float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(n,normals[0])),np.dot(n,normals[0])))) for n in normals[1:])
    standard_eligible=models[2]['cv_arcsec']<=models[0]['cv_arcsec'] and models[2]['max_axis_spread_deg']<.03 and weather_spread<.03
    outputs.append({'id':ident,'models':models,'atmosphere_internal_checks_passed':bool(eligible),
                    'standard_atmosphere_checks_passed':bool(standard_eligible),'weather_scenario_spread_deg':weather_spread,
                    'gps_used_for_fit':False,'weather_measured':False,'deployed':False,'stars':len(xy)})
(root/('capture_series/rotated_atmosphere_predictions.json' if rotated else 'capture_series/apparent_atmosphere_predictions.json')).write_text(json.dumps(outputs,indent=2),encoding='utf-8')
