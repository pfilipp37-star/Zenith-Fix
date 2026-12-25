"""GPS-free astrometric geometry. Image orientation alone does not determine location.

Camera-to-local-ENU orientation must be independently measured, e.g. gravity + heading.
An orientation inferred using a known station position is NOT independent evidence.
"""
import json
from datetime import datetime
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares

def pinhole_rays(points,fx,fy,cx,cy):
    """Use only UNDISTORTED points and independently calibrated focal lengths."""
    p=np.asarray(points,float);r=np.column_stack(((p[:,0]-cx)/fx,(p[:,1]-cy)/fy,np.ones(len(p))))
    return r/np.linalg.norm(r,axis=1)[:,None]

def equidistant_fisheye_rays(points,f,cx,cy):
    """Ideal equidistant fisheye; real lenses need a validated distortion model."""
    p=np.asarray(points,float)-[cx,cy];rho=np.linalg.norm(p,axis=1);theta=rho/f
    unit=np.divide(p,rho[:,None],out=np.zeros_like(p),where=rho[:,None]>0)
    return np.column_stack((unit*np.sin(theta)[:,None],np.cos(theta)))

def catalog_match_rotation(camera_rays,catalog,max_mag=4.5,tolerance_deg=.12):
    """Experimental blind triangle matcher using angular distances, with no position prior.

    For bounded prototype runtime, consider <=16 detections and catalogue stars V<=4.5.
    Refraction, high proper motion, false detections and bad intrinsics can cause failure.
    Caller must independently check output matches and residuals before navigation.
    """
    from scipy.spatial import cKDTree
    obs=np.asarray(camera_rays,float);obs=obs/np.linalg.norm(obs,axis=1)[:,None]
    if len(obs)<5:raise ValueError('At least five well-spaced detections required for blind matching')
    obs=obs[:16];cat=[s for s in catalog if s['mag']<=max_mag]
    ra=np.deg2rad([s['ra'] for s in cat]);dec=np.deg2rad([s['dec'] for s in cat])
    xyz=np.column_stack((np.cos(dec)*np.cos(ra),np.cos(dec)*np.sin(ra),np.sin(dec)))
    ia,ib=np.triu_indices(len(cat),1);dist=np.arccos(np.clip(np.sum(xyz[ia]*xyz[ib],axis=1),-1,1));order=np.argsort(dist);dist=dist[order];tol=np.deg2rad(tolerance_deg);tree=cKDTree(xyz)
    best=None
    for j in range(1,min(6,len(obs))):
        angle=np.arccos(np.clip(obs[0]@obs[j],-1,1));lo=np.searchsorted(dist,angle-tol);hi=np.searchsorted(dist,angle+tol)
        for pair in order[lo:hi]:
            for a,b in [(ia[pair],ib[pair]),(ib[pair],ia[pair])]:
                # Construct orthonormal two-vector frames; their product is a proper rotation.
                def basis(v1,v2):
                    v2=v2-v1*(v1@v2);v2/=np.linalg.norm(v2);return np.column_stack((v1,v2,np.cross(v1,v2)))
                rot=basis(xyz[a],xyz[b])@basis(obs[0],obs[j]).T
                err,idx=tree.query(obs@rot.T);valid=err<2*np.sin(tol/2)
                # One-to-one catalogue assignments only.
                good=[];used=set()
                for k in np.argsort(err):
                    if valid[k] and int(idx[k]) not in used:good.append(int(k));used.add(int(idx[k]))
                score=len(good)
                if score>=5 and (best is None or score>len(best['matches'])):
                    best={'rotation_camera_to_icrs':rot.tolist(),'matches':[{'detection':k,'hip':cat[int(idx[k])]['hip'],'ra':cat[int(idx[k])]['ra'],'dec':cat[int(idx[k])]['dec'],'error_deg':float(np.rad2deg(2*np.arcsin(err[k]/2)))} for k in good]}
                    if score>=min(12,len(obs)):return best
    if best is None:raise ValueError('No reliable blind catalogue match')
    return best

def solve_geography(ra_deg,dec_deg,camera_rays,utc,rotation_camera_to_enu,*,orientation_independent=False,
                    altitude_m=0,pressure_hpa=0,temperature_c=10,max_residual_deg=.25):
    """Solve WGS84 latitude/longitude from identified stars, UTC and measured local attitude.

    Never accepts reference GPS or geographic initialization. AltAz accounts for Earth rotation.
    The angular fit residual is NOT a claimed geographic accuracy.
    Catalogue entries must be propagated to observation epoch when proper motion is material.
    """
    from astropy import units as u
    from astropy.coordinates import SkyCoord,EarthLocation,AltAz
    from astropy.time import Time
    from astropy.utils import iers
    if not orientation_independent:raise ValueError('Independent orientation/gravity reference required; location is otherwise unidentifiable')
    dt=datetime.fromisoformat(utc.replace('Z','+00:00'))
    if dt.tzinfo is None or dt.utcoffset().total_seconds()!=0:raise ValueError('Explicit UTC timestamp with +00:00 or Z required')
    r=np.asarray(rotation_camera_to_enu,float);rays=np.asarray(camera_rays,float)
    if r.shape!=(3,3) or not np.allclose(r.T@r,np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(r),1,atol=1e-5):raise ValueError('Camera-to-ENU matrix must be a proper rotation')
    if len(rays)<5 or len(ra_deg)!=len(rays) or len(dec_deg)!=len(rays):raise ValueError('At least five identified stars required')
    rays=rays/np.linalg.norm(rays,axis=1)[:,None];observed=rays@r.T
    if not np.all(np.isfinite(observed)):raise ValueError('Nonfinite rays')
    iers.conf.auto_download=False
    stars=SkyCoord(ra=np.asarray(ra_deg)*u.deg,dec=np.asarray(dec_deg)*u.deg,frame='icrs');t=Time(dt)
    def residual(pos):
        lat,lon=pos;loc=EarthLocation.from_geodetic(lon*u.deg,lat*u.deg,altitude_m*u.m)
        sky=stars.transform_to(AltAz(obstime=t,location=loc,pressure=pressure_hpa*u.hPa,temperature=temperature_c*u.deg_C))
        az=sky.az.rad;alt=sky.alt.rad;pred=np.column_stack((np.cos(alt)*np.sin(az),np.cos(alt)*np.cos(az),np.sin(alt)))
        return (pred-observed).ravel()
    fits=[]
    for lat in [-60,0,60]:
        for lon in [-150,-60,30,120]:
            f=least_squares(residual,[lat,lon],bounds=([-89.99,-180],[89.99,180]),loss='soft_l1',f_scale=.002,max_nfev=80)
            fits.append(f)
    fit=min(fits,key=lambda f:np.mean(f.fun**2));chord=np.linalg.norm(fit.fun.reshape(-1,3),axis=1)
    error=np.rad2deg(2*np.arcsin(np.clip(chord/2,0,1)));rms=float(np.sqrt(np.mean(error**2)))
    if not fit.success or np.linalg.matrix_rank(fit.jac)<2 or rms>max_residual_deg:raise ValueError(f'Inconsistent astronomical solution; angular RMS={rms:.4f} deg')
    return {'latitude':float(fit.x[0]),'longitude':float(fit.x[1]),'star_count':len(rays),'angular_rms_deg':rms,'geographic_accuracy_m':None,'gps_used':False,'status':'experimental_geometry_not_validated_on_independent_geolocation_ground_truth','iers_auto_download':False}
