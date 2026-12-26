"""Conservative full-native-field refinement after a verified blind plate.

Uses catalogue rays and pixel measurements only. No site or GPS input exists.
Internal cross-validation selects the projection; the seed survives rejection.
This estimates optical projection, not device-specific sensor alignment.
"""
import copy,time,warnings
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from PIL import Image,ImageOps
from .navigation import unit_rows,proper_rotation,parse_utc
from .star_catalog import load_catalogue


def optical_rays(xy,parameters):
    f,cx,cy,k1,k2=parameters
    uv=(np.asarray(xy,float)-[cx,cy])/f
    radius2=np.sum(uv**2,axis=1)
    uv*=(1+k1*radius2+k2*radius2**2)[:,None]
    return unit_rows(np.column_stack([uv,np.ones(len(uv))]))


def project(vectors,parameters):
    f,cx,cy,k1,k2=parameters
    ideal=vectors[:,:2]/vectors[:,2,None];uv=ideal.copy()
    for _ in range(12):
        radius2=np.sum(uv**2,axis=1)
        uv=ideal/np.clip(1+k1*radius2+k2*radius2**2,.4,2)[:,None]
    return uv*f+[cx,cy]


def fit_projection(xy,xyz,initial,*,size,free_centre,weights=None):
    w,h=size;centre=np.array([w/2,h/2]);bound=.05*w
    lower=[initial[0]*.85,centre[0]-bound,centre[1]-bound,-.4,-.4]
    upper=[initial[0]*1.15,centre[0]+bound,centre[1]+bound,.4,.4]
    seed=np.array(initial,float).copy()
    if not free_centre:
        lower[1:3]=centre-1e-8;upper[1:3]=centre+1e-8;seed[1:3]=centre
    weight=np.ones(len(xy)) if weights is None else np.asarray(weights,float)
    weight=weight/np.mean(weight)
    def attitude(a):
        left,_,vt=np.linalg.svd(a.T@(xyz*weight[:,None]));correction=np.eye(3)
        correction[-1,-1]=np.linalg.det(vt.T@left.T)
        return vt.T@correction@left.T
    def residual(p):
        a=optical_rays(xy,p);rotation=attitude(a)
        return ((a@rotation.T-xyz)*np.sqrt(weight[:,None])).ravel()
    result=least_squares(residual,np.clip(seed,np.array(lower)+1e-10,np.array(upper)-1e-10),bounds=(lower,upper),
                         x_scale=[100,50,50,.05,.05],loss='soft_l1',f_scale=np.deg2rad(.008),
                         max_nfev=1000,ftol=1e-11,xtol=1e-11,gtol=1e-11)
    a=optical_rays(xy,result.x);rotation=attitude(a)
    errors=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*xyz,axis=1),-1,1)))
    return result.x,rotation,errors


def bound_reached(parameters):
    return bool(np.max(np.abs(np.asarray(parameters,float)[3:5]))>.4-1e-3)


def axis_angle_deg(a,b):
    return float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b)),np.dot(a,b))))


def refine_psf(gray,point):
    x,y=point-.5;ix,iy=int(round(x)),int(round(y));radius=9
    if ix<radius or iy<radius or ix+radius>=gray.shape[1] or iy+radius>=gray.shape[0]:return None
    patch=gray[iy-radius:iy+radius+1,ix-radius:ix+radius+1]
    yy,xx=np.mgrid[-radius:radius+1,-radius:radius+1]
    background=float(np.median(patch));amp=float(np.max(patch)-background)
    if amp<1:return None
    def model(p):
        mx,my,sx,sy,height,b,bx,by=p
        return b+bx*xx+by*yy+height*np.exp(-.5*((xx-mx)**2/sx**2+(yy-my)**2/sy**2))
    result=least_squares(lambda p:(model(p)-patch).ravel(),[x-ix,y-iy,2,2,amp,background,0,0],
                         bounds=([-2.5,-2.5,.6,.6,0,background-40,-5,-5],[2.5,2.5,6,6,400,background+40,5,5]),
                         loss='soft_l1',f_scale=2,max_nfev=100)
    p=result.x;residual=model(p)-patch
    scatter=max(.2,float(1.4826*np.median(np.abs(residual-np.median(residual)))))
    snr=p[4]/scatter
    if snr<8 or max(p[2],p[3])/min(p[2],p[3])>2.8 or max(abs(p[0]),abs(p[1]))>2.4:return None
    uncertainty=max(.15,float(np.sqrt(p[2]*p[3])/snr))
    return np.array([ix+p[0]+.5,iy+p[1]+.5]),1/uncertainty**2


def refinement_passes(folds,parameters,size):
    count=sum(row['stars'] for row in folds)
    if count<30 or len(folds)!=5:return False
    before=np.sqrt(sum(r['fixed_centre_arcsec']**2*r['stars'] for r in folds)/count)
    after=np.sqrt(sum(r['free_centre_arcsec']**2*r['stars'] for r in folds)/count)
    values=np.array([before,after,*[r['axis_spread_deg'] for r in folds]],float)
    w,h=size
    if bound_reached(parameters) or any(r.get('bound_reached') for r in folds):return False
    return bool(np.isfinite(values).all() and after<before*.95
                and max(r['axis_spread_deg'] for r in folds)<.03
                and np.max(np.abs(np.array(parameters[1:3])-[w/2,h/2]))<.048*w)


def refine_plate(photo,seed,*,progress=None):
    """Return a refined plate only after its own withheld-star checks pass."""
    from astropy.coordinates import SkyCoord
    from astropy import units as u
    from astropy.time import Time
    import tetra3
    start=time.monotonic();fallback=copy.deepcopy(seed)
    diagnostics={'status':'not_accepted','gps_used':False,'original_changed':False}
    fallback['full_field_refinement']=diagnostics
    with Image.open(photo) as im:
        w,h=im.size
        if min(w,h)<1024 or w*h>24_000_000:
            diagnostics['reason']='Image dimensions outside the verified processing budget';return fallback
        gray=np.asarray(ImageOps.exif_transpose(im).convert('RGB')).mean(axis=2)
    h,w=gray.shape;size=(w,h)
    if seed.get('projection_model')=='full_native_radial_polynomial':return fallback
    crop_size=seed['crop'][2];k=float(seed['distortion']);f=crop_size/(2*np.tan(np.deg2rad(seed['fov_crop_deg'])/2))*(1-k)
    if seed.get('virtual_crop_camera'):
        f=float(seed['native_focal_estimate_px']);k=0.0
    if np.rad2deg(2*np.arctan(w/(2*f)))>90:
        diagnostics['reason']='Wide or fisheye projection requires separate calibration';return fallback
    initial=np.array([f,w/2,h/2,-4*k*f*f/crop_size**2,0.])
    seed_xy=np.array([[s['x']+.5,s['y']+.5] for s in seed['stars']])
    seed_xyz=unit_rows(SkyCoord(ra=np.array(seed['ra_deg'])*u.deg,dec=np.array(seed['dec_deg'])*u.deg).cartesian.xyz.value.T)
    _,rotation,_=fit_projection(seed_xy,seed_xyz,initial,size=size,free_centre=False)
    if progress:progress('Refining star positions across the original image')
    detections=[]
    for y0 in range(0,h,768):
        for x0 in range(0,w,768):
            y0=min(y0,h-1024);x0=min(x0,w-1024)
            c=tetra3.get_centroids_from_image(gray[y0:y0+1024,x0:x0+1024],sigma=5,min_area=4,max_area=250,
                max_axis_ratio=2.5,max_returned=120,binary_open=True)
            detections.extend(c+np.array([y0,x0]))
    candidates=[]
    for yx in detections:
        xy=np.array(yx)[::-1]
        if not candidates or np.min(np.linalg.norm(np.array(candidates)-xy,axis=1))>2:candidates.append(xy)
    if len(candidates)<30:diagnostics['reason']='Too few full-field sources';return fallback
    candidates=np.array(candidates);tree=cKDTree(candidates)
    catalog=load_catalogue();catalog=catalog[catalog[:,3]<=7.5]
    stars=SkyCoord(ra=catalog[:,1]*u.deg,dec=catalog[:,2]*u.deg,pm_ra_cosdec=catalog[:,4]*u.mas/u.yr,
                   pm_dec=catalog[:,5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore');stars=stars.apply_space_motion(new_obstime=Time(parse_utc(seed['utc'])))
    stars=SkyCoord(ra=stars.ra,dec=stars.dec,frame='icrs');allxyz=unit_rows(stars.cartesian.xyz.value.T)
    p=initial.copy()
    for iteration in range(4):
        camera=allxyz@rotation;visible=camera[:,2]>.65;indices=np.flatnonzero(visible)
        predicted=project(camera[visible],p);inside=np.all((predicted>[12,12])&(predicted<[w-12,h-12]),axis=1)
        indices=indices[inside];predicted=predicted[inside];distances,near=tree.query(predicted)
        good=distances<(8 if iteration==0 else 5);selected=[];used=set()
        for distance,cat_index,obs_index in sorted(zip(distances[good],indices[good],near[good])):
            if obs_index in used:continue
            used.add(obs_index);selected.append((cat_index,obs_index))
        if len(selected)<30:diagnostics['reason']='Too few consistent catalogue counterparts';return fallback
        matched=np.array(selected,dtype=int);xy=candidates[matched[:,1]];xyz=allxyz[matched[:,0]]
        p,rotation,errors=fit_projection(xy,xyz,p,size=size,free_centre=False)
        keep=errors<.06;xy=xy[keep];xyz=xyz[keep];matched=matched[keep]
        if len(xy)<30:diagnostics['reason']='Catalogue expansion did not retain enough inliers';return fallback
        p,rotation,_=fit_projection(xy,xyz,p,size=size,free_centre=False)
    refined=[];indices=[];weights=[]
    for i,point in enumerate(xy):
        measurement=refine_psf(gray,point)
        if measurement is not None:indices.append(i);refined.append(measurement[0]);weights.append(measurement[1])
    if len(refined)<30:diagnostics['reason']='Too few accepted star profiles';return fallback
    xy=np.array(refined);xyz=xyz[indices];matched=matched[indices];weights=np.array(weights)
    if np.any(np.ptp(xy,axis=0)<np.array([w,h])*.45):
        diagnostics['reason']='Insufficient two-dimensional sky coverage';return fallback
    free,full_rotation,error=fit_projection(xy,xyz,p,size=size,free_centre=True,weights=weights)
    fixed,fixed_rotation,_=fit_projection(xy,xyz,p,size=size,free_centre=False,weights=weights)
    diagnostics['centre_model_axis_difference_deg']=axis_angle_deg(full_rotation[:,2],fixed_rotation[:,2])
    diagnostics['principal_point_offset_px']=(free[1:3]-np.array([w/2,h/2])).tolist()
    if progress:progress('Checking optical refinement on withheld catalogue stars')
    folds=[]
    for fold in range(5):
        train=np.arange(len(xy))%5!=fold;held=~train
        a,ar,_=fit_projection(xy[train],xyz[train],free,size=size,free_centre=True,weights=weights[train])
        b,br,_=fit_projection(xy[train],xyz[train],fixed,size=size,free_centre=False,weights=weights[train])
        def held_error(params,r):
            delta=optical_rays(xy[held],params)@r.T-xyz[held]
            return float(np.rad2deg(np.sqrt(np.mean(np.sum(delta**2,axis=1))))*3600)
        axis=ar[:,2];reference=full_rotation[:,2]
        spread=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(axis,reference)),np.dot(axis,reference))))
        folds.append({'fold':fold,'stars':int(held.sum()),'fixed_centre_arcsec':held_error(b,br),
                      'free_centre_arcsec':held_error(a,ar),'axis_spread_deg':spread,'bound_reached':bound_reached(a) or bound_reached(b)})
    diagnostics.update(folds=folds,psf_catalogue_associations=len(xy),parameters=free.tolist(),seconds=time.monotonic()-start)
    if not refinement_passes(folds,free,size):
        diagnostics['reason']='Withheld-star accuracy or camera-axis stability check failed';return fallback
    output=copy.deepcopy(seed);vectors=optical_rays(xy,free)
    # Keep the same unweighted attitude convention as the navigation solver.
    rotation,errors=proper_rotation(vectors,xyz)
    index=matched[:,0];constellations=stars[index].get_constellation()
    output.update(camera_rays=vectors.tolist(),ra_deg=stars.ra.deg[index].tolist(),dec_deg=stars.dec.deg[index].tolist(),
                  star_count=len(xy),rotation_camera_to_icrs=rotation.tolist(),angular_rms_deg=float(np.sqrt(np.mean(errors**2))),
                  crop=[0,0,w,h],fov_crop_deg=float(np.rad2deg(2*np.arctan(w/(2*free[0])))),distortion=0.,
                  projection_model='full_native_radial_polynomial',projection_parameters=free.tolist(),
                  seed_star_count=seed['star_count'],seed_crop=seed['crop'],seed_distortion=seed['distortion'],
                  detector=seed['detector']+'; catalogue_guided_full_field_PSF_refinement',
                  constellations=sorted(set(map(str,constellations))))
    output['stars']=[{'hip':int(catalog[c,0]),'ra':float(stars.ra.deg[c]),'dec':float(stars.dec.deg[c]),
                      'x':float(point[0]-.5),'y':float(point[1]-.5),'camera_ray':vectors[j].tolist(),
                      'constellation':str(constellations[j])} for j,((c,_),point) in enumerate(zip(matched,xy))]
    boresight=rotation[:,2]
    output['pointing_ra_deg']=float(np.rad2deg(np.arctan2(boresight[1],boresight[0]))%360)
    output['pointing_dec_deg']=float(np.rad2deg(np.arcsin(boresight[2])))
    diagnostics.update(status='accepted',sensor_alignment_calibrated=False,geographic_accuracy_m=None)
    output['full_field_refinement']=diagnostics;output['seconds']=seed['seconds']+time.monotonic()-start
    return output
