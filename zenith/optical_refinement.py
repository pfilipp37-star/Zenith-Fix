"""Catalogue-only refinement with held-out stars; no site coordinates accepted."""
import numpy as np
from scipy.optimize import least_squares
from .navigation import proper_rotation,unit_rows

def refine_plate(plate):
    from .plate import camera_rays
    from astropy.coordinates import SkyCoord
    from astropy import units as u
    n=len(plate['stars'])
    if n<12:return plate
    x0,y0,w,h=plate['crop']
    points=np.array([[s['y']+.5-y0,s['x']+.5-x0] for s in plate['stars']])
    target=unit_rows(SkyCoord(ra=np.array(plate['ra_deg'])*u.deg,dec=np.array(plate['dec_deg'])*u.deg).cartesian.xyz.value.T)
    initial=np.array([plate['fov_crop_deg'],plate['distortion']])
    def rays(v):return camera_rays(points,(h,w),v[0],v[1])
    def fit(mask):
        def residual(v):
            a=rays(v);r,_=proper_rotation(a[mask],target[mask])
            return (a[mask]@r.T-target[mask]).ravel()
        return least_squares(residual,initial,bounds=([initial[0]*.95,-.2],[initial[0]*1.05,.2]),loss='soft_l1',f_scale=np.deg2rad(.01),max_nfev=100).x
    train=np.arange(n)%5!=0;test=~train
    def heldout(v):
        a=rays(v);r,_=proper_rotation(a[train],target[train]);return float(np.sqrt(np.mean(np.sum((a[test]@r.T-target[test])**2,axis=1))))
    v=fit(train);before=heldout(initial);after=heldout(v)
    report={'heldout_before_arcsec':float(np.rad2deg(before)*3600),'heldout_after_arcsec':float(np.rad2deg(after)*3600),'accepted':False,'gps_used':False}
    if after<before*.98:
        v=fit(np.ones(n,dtype=bool));a=rays(v);r,error=proper_rotation(a,target)
        plate=dict(plate);plate['camera_rays']=a.tolist();plate['fov_crop_deg']=float(v[0]);plate['distortion']=float(v[1]);plate['rotation_camera_to_icrs']=r.tolist();plate['angular_rms_deg']=float(np.sqrt(np.mean(error**2)))
        for i,s in enumerate(plate['stars']):s['camera_ray']=a[i].tolist()
        report['accepted']=True
    plate['optical_refinement']=report
    return plate
