"""Full-native-field catalogue refinement after a verified blind plate solution.

No reference coordinates or GPS enter correspondence discovery or fitting.
All outputs are experiments; the app's production solver remains unchanged.
"""
import json,warnings,time,sys
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from PIL import Image,ImageOps
from astropy.coordinates import SkyCoord
from astropy import units as u
from astropy.time import Time
import tetra3
from zenith.navigation import unit_rows,proper_rotation,solve_from_gravity,parse_utc
from zenith.calibration import apple_metadata_up
from zenith.star_catalog import load_catalogue

root=Path(__file__).resolve().parent
def rays(xy,p):
    f,cx,cy,k1,k2=p
    uv=(np.asarray(xy)-[cx,cy])/f;r2=np.sum(uv**2,axis=1)
    uv*= (1+k1*r2+k2*r2*r2)[:,None]
    return unit_rows(np.column_stack([uv,np.ones(len(uv))]))
def project(vectors,p):
    f,cx,cy,k1,k2=p
    ideal=vectors[:,:2]/vectors[:,2,None];uv=ideal.copy()
    for _ in range(12):
        r2=np.sum(uv**2,axis=1);factor=1+k1*r2+k2*r2*r2
        uv=ideal/np.clip(factor,.4,2)[:,None]
    return uv*f+[cx,cy]
def fit(xy,xyz,initial,free_centre=True,weights=None):
    lower=[initial[0]*.85,1816,1312,-.4,-.4];upper=[initial[0]*1.15,2216,1712,.4,.4]
    seed=initial.copy()
    if not free_centre:
        lower[1:3]=[2016-1e-8,1512-1e-8];upper[1:3]=[2016+1e-8,1512+1e-8];seed[1:3]=[2016,1512]
    weight=np.ones(len(xy)) if weights is None else np.asarray(weights)
    weight=weight/np.mean(weight)
    def attitude(a):
        left,_,vt=np.linalg.svd(a.T@(xyz*weight[:,None]));correction=np.eye(3)
        correction[-1,-1]=np.linalg.det(vt.T@left.T)
        return vt.T@correction@left.T
    def residual(p):
        a=rays(xy,p);r=attitude(a)
        return ((a@r.T-xyz)*np.sqrt(weight[:,None])).ravel()
    result=least_squares(residual,np.clip(seed,np.array(lower)+1e-10,np.array(upper)-1e-10),bounds=(lower,upper),
                         x_scale=[100,50,50,.05,.05],loss='soft_l1',f_scale=np.deg2rad(.008),
                         max_nfev=1000,ftol=1e-11,xtol=1e-11,gtol=1e-11)
    a=rays(xy,result.x);rotation=attitude(a)
    errors=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*xyz,axis=1),-1,1)))
    return result.x,rotation,errors

def refine_psf(gray,point):
    x,y=point-.5;ix,iy=int(round(x)),int(round(y));radius=9
    if ix<radius or iy<radius or ix+radius>=gray.shape[1] or iy+radius>=gray.shape[0]:return None
    patch=gray[iy-radius:iy+radius+1,ix-radius:ix+radius+1]
    yy,xx=np.mgrid[-radius:radius+1,-radius:radius+1]
    b=float(np.median(patch));amp=float(np.max(patch)-b)
    if amp<1:return None
    def model(p):
        mx,my,sx,sy,height,background,bx,by=p
        return background+bx*xx+by*yy+height*np.exp(-.5*((xx-mx)**2/sx**2+(yy-my)**2/sy**2))
    seed=[x-ix,y-iy,2,2,amp,b,0,0]
    result=least_squares(lambda p:(model(p)-patch).ravel(),seed,
                         bounds=([-2.5,-2.5,.6,.6,0,b-40,-5,-5],[2.5,2.5,6,6,400,b+40,5,5]),
                         loss='soft_l1',f_scale=2,max_nfev=100)
    p=result.x;scatter=max(.2,float(1.4826*np.median(np.abs((model(p)-patch)-np.median(model(p)-patch)))))
    snr=p[4]/scatter
    if snr<8 or max(p[2],p[3])/min(p[2],p[3])>2.8 or max(abs(p[0]),abs(p[1]))>2.4:return None
    # Pixel-centre convention is restored after fitting native array indices.
    refined=np.array([ix+p[0]+.5,iy+p[1]+.5])
    uncertainty=max(.15,float(np.sqrt(p[2]*p[3])/snr))
    return refined,1/uncertainty**2

outputs=[]
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    started=time.monotonic()
    state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    with Image.open(root/'navigation_runs'/ident/'original.jpg') as im:gray=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).mean(axis=2)
    h,w=gray.shape;assert (w,h)==(4032,3024)
    seed_xy=np.array([[s['x']+.5,s['y']+.5] for s in plate['stars']])
    seed_xyz=unit_rows(SkyCoord(ra=np.array(plate['ra_deg'])*u.deg,dec=np.array(plate['dec_deg'])*u.deg).cartesian.xyz.value.T)
    size=plate['crop'][2];k=plate['distortion'];f=size/(2*np.tan(np.deg2rad(plate['fov_crop_deg'])/2))*(1-k)
    initial=np.array([f,w/2,h/2,-4*k*f*f/(size*size),0.])
    _,rotation,_=fit(seed_xy,seed_xyz,initial,free_centre=False)
    detections=[]
    for y0 in range(0,h,768):
        for x0 in range(0,w,768):
            y0=min(y0,h-1024);x0=min(x0,w-1024)
            region=gray[y0:y0+1024,x0:x0+1024]
            c=tetra3.get_centroids_from_image(region,sigma=5,min_area=4,max_area=250,max_axis_ratio=2.5,max_returned=120,binary_open=True)
            detections.extend(c+np.array([y0,x0]))
    # Merge overlapping-tile detections before catalogue association.
    candidates=[]
    for yx in detections:
        xy=np.array(yx)[::-1]
        if not candidates or np.min(np.linalg.norm(np.array(candidates)-xy,axis=1))>2:candidates.append(xy)
    candidates=np.array(candidates);tree=cKDTree(candidates)
    catalog=load_catalogue();catalog=catalog[catalog[:,3]<=7.5]
    stars=SkyCoord(ra=catalog[:,1]*u.deg,dec=catalog[:,2]*u.deg,pm_ra_cosdec=catalog[:,4]*u.mas/u.yr,
                   pm_dec=catalog[:,5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore');stars=stars.apply_space_motion(new_obstime=Time(parse_utc(plate['utc'])))
    stars=SkyCoord(ra=stars.ra,dec=stars.dec,frame='icrs')
    allxyz=unit_rows(stars.cartesian.xyz.value.T)
    p=initial.copy()
    for iteration in range(4):
        camera=allxyz@rotation;visible=camera[:,2]>.65
        indices=np.flatnonzero(visible);pred=project(camera[visible],p)
        inside=np.all((pred>[12,12])&(pred<[w-12,h-12]),axis=1)
        indices=indices[inside];pred=pred[inside]
        distances,near=tree.query(pred)
        good=distances<(8 if iteration==0 else 5)
        pairs=sorted(zip(distances[good],indices[good],near[good]))
        selected=[];used=set()
        for distance,cat_index,obs_index in pairs:
            if obs_index in used:continue
            used.add(obs_index);selected.append((cat_index,obs_index))
        matched=np.array(selected,dtype=int)
        xy=candidates[matched[:,1]];xyz=allxyz[matched[:,0]]
        p,rotation,errors=fit(xy,xyz,p,free_centre=False)
        keep=errors<.06;xy=xy[keep];xyz=xyz[keep];matched=matched[keep]
        p,rotation,errors=fit(xy,xyz,p,free_centre=False)
        print(ident,'iteration',iteration,'native candidates',len(candidates),'matches',len(xy),'rms arcsec',np.sqrt(np.mean(errors**2))*3600,flush=True)
    weights=np.ones(len(xy))
    if '--psf' in sys.argv:
        refined=[];indices=[];weights=[]
        for i,point in enumerate(xy):
            measurement=refine_psf(gray,point)
            if measurement is not None:
                indices.append(i);refined.append(measurement[0]);weights.append(measurement[1])
        xy=np.array(refined);xyz=xyz[indices];matched=matched[indices];weights=np.array(weights)
        print(ident,'PSF accepted',len(xy),flush=True)
    free,full_rotation,error=fit(xy,xyz,p,free_centre=True,weights=weights)
    fixed,fixed_rotation,error_fixed=fit(xy,xyz,p,free_centre=False,weights=weights)
    folds=[]
    for fold in range(5):
        train=np.arange(len(xy))%5!=fold;held=~train
        a,ar,_=fit(xy[train],xyz[train],free,True,weights[train]);b,br,_=fit(xy[train],xyz[train],fixed,False,weights[train])
        def held_error(params,r):
            delta=rays(xy[held],params)@r.T-xyz[held]
            return float(np.rad2deg(np.sqrt(np.mean(np.sum(delta**2,axis=1))))*3600)
        axis=ar[:,2];reference=full_rotation[:,2]
        spread=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(axis,reference)),np.dot(axis,reference))))
        folds.append({'fold':fold,'stars':int(held.sum()),'fixed_centre_arcsec':held_error(b,br),'free_centre_arcsec':held_error(a,ar),'axis_spread_deg':spread})
    before=np.sqrt(sum(r['fixed_centre_arcsec']**2*r['stars'] for r in folds)/len(xy))
    after=np.sqrt(sum(r['free_centre_arcsec']**2*r['stars'] for r in folds)/len(xy))
    accepted=after<before*.95 and max(r['axis_spread_deg'] for r in folds)<.03 and np.max(np.abs(free[1:3]-[2016,1512]))<195
    index=matched[:,0]
    prediction=solve_from_gravity(rays(xy,free),stars.ra.deg[index],stars.dec.deg[index],plate['utc'],
                                 apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    outputs.append({'id':ident,'star_count':len(xy),'parameters':free.tolist(),'fixed_parameters':fixed.tolist(),
                    'folds':folds,'cv_before_arcsec':float(before),'cv_after_arcsec':float(after),
                    'internal_checks_passed':bool(accepted),'prediction':prediction,
                    'gps_used_for_fit':False,'deployed':False,'seconds':time.monotonic()-started,
                    'native_stars':[{'hip':int(catalog[c,0]),'x':float(point[0]-.5),'y':float(point[1]-.5)} for (c,_),point in zip(matched,xy)]})
    print('FROZEN',ident,'accepted',bool(accepted),'parameters',free,'CV',before,after,'position',prediction['latitude'],prediction['longitude'],flush=True)
(root/('capture_series/full_field_psf_predictions.json' if '--psf' in sys.argv else 'capture_series/full_field_predictions.json')).write_text(json.dumps(outputs,indent=2),encoding='utf-8')
