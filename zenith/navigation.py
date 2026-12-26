"""GPS-free celestial navigation from identified rays, UTC and independent gravity."""
from datetime import datetime
import math
import numpy as np


def unit_rows(v):
    a=np.asarray(v,float);norm=np.linalg.norm(a,axis=-1,keepdims=True)
    if not np.all(np.isfinite(a)) or np.any(norm<1e-12):raise ValueError('Invalid direction vector')
    return a/norm


def proper_rotation(source,target):
    a=unit_rows(source);b=unit_rows(target)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=3 or len(a)<5:raise ValueError('At least five matched stars are required')
    u,s,vt=np.linalg.svd(a.T@b)
    if s[1]<1e-5:raise ValueError('Stars are not sufficiently separated for a reliable match')
    correction=np.eye(3);correction[-1,-1]=np.linalg.det(vt.T@u.T)
    rotation=vt.T@correction@u.T
    error=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*b,axis=1),-1,1)))
    return rotation,error



def robust_rotation(source,target,*,threshold_deg=0.25,min_inliers=5):
    """Deterministic three-star RANSAC followed by a five-plus-star consensus fit.

    Three non-collinear correspondences determine a rotation hypothesis. Using
    three rather than five for hypotheses greatly improves recovery when false
    catalogue correspondences contaminate an otherwise valid star field.
    Final estimates still require at least five inliers and a strict majority.
    """
    a=unit_rows(source);b=unit_rows(target)
    if a.shape!=b.shape or a.ndim!=2 or a.shape[1]!=3 or len(a)<min_inliers:
        raise ValueError('At least five matched stars are required')
    if not math.isfinite(threshold_deg) or threshold_deg<=0:
        raise ValueError('Invalid angular inlier threshold')
    if min_inliers<5:raise ValueError('At least five inliers are required')
    n=len(a)
    required=max(min_inliers,n//2+1)
    rng=np.random.default_rng(20261226)
    candidates=[np.arange(n)]
    # For small inputs exhaust triples; for larger inputs sample reproducibly.
    if n<=16:
        from itertools import combinations
        candidates.extend(np.array(c) for c in combinations(range(n),3))
    else:
        candidates.extend(rng.choice(n,size=3,replace=False) for _ in range(1200))
    best=None
    for sample in candidates:
        try:
            if len(sample)>=5:
                rotation,_=proper_rotation(a[sample],b[sample])
            else:
                x=a[sample];y=b[sample]
                if np.linalg.svd(x)[1][-1]<1e-4 or np.linalg.svd(y)[1][-1]<1e-4:
                    continue
                u,_,vt=np.linalg.svd(x.T@y)
                correction=np.eye(3);correction[-1,-1]=np.linalg.det(vt.T@u.T)
                rotation=vt.T@correction@u.T
        except (ValueError,np.linalg.LinAlgError):
            continue
        residual=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*b,axis=1),-1,1)))
        mask=residual<=threshold_deg
        if mask.sum()<required:continue
        score=(int(mask.sum()),-float(np.median(residual[mask])))
        if best is None or score>best[0]:best=(score,mask)
        if mask.all():break
    if best is None:raise ValueError('Insufficient geometrically consistent star matches')
    mask=best[1]
    for _ in range(5):
        rotation,_=proper_rotation(a[mask],b[mask])
        residual=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*b,axis=1),-1,1)))
        updated=residual<=threshold_deg
        if updated.sum()<required:break
        if np.array_equal(mask,updated):break
        mask=updated
    rotation,_=proper_rotation(a[mask],b[mask])
    residual=np.rad2deg(np.arccos(np.clip(np.sum((a@rotation.T)*b,axis=1),-1,1)))
    mask=residual<=threshold_deg
    if np.count_nonzero(mask)<required:raise ValueError('Too few consistent stars')
    return rotation,residual,mask


def parse_utc(value):
    t=datetime.fromisoformat(str(value).replace('Z','+00:00'))
    if t.tzinfo is None or t.utcoffset().total_seconds()!=0:raise ValueError('A UTC timestamp with Z or +00:00 is required')
    return t


def solve_from_gravity(camera_rays,ra_deg,dec_deg,utc,up_camera,*,orientation_source,
                       orientation_error_deg=None,utc_error_s=None,camera_alignment_error_deg=None,
                       uncertainty_source='not_established',max_angular_rms_deg=.2):
    """No GPS or site-coordinate argument. Gravity supplies the local vertical, not heading.

    Reference-site fitted orientation is explicitly disallowed. Error envelope is
    conditional on supplied input bounds, never a validated 95% geographic accuracy.
    Atmospheric/optical biases require independent evaluation on real captures.
    """
    allowed={'accelerometer_capture','levelled_zenith_attestation','surveyed_gravity','approximate_zenith_bounded_by_accelerometer','manual_level_checked','apple_documented_nominal_axes'}
    if orientation_source not in allowed:raise ValueError('An independent vertical reference is required; a GPS-derived reference is not acceptable')
    t=parse_utc(utc)
    from astropy import units as u
    from astropy.coordinates import SkyCoord,ITRS
    from astropy.time import Time
    from astropy.utils import iers
    iers.conf.auto_download=False
    rays=unit_rows(camera_rays);up=unit_rows(up_camera)
    if up.shape!=(3,) or len(ra_deg)!=len(rays) or len(dec_deg)!=len(rays):raise ValueError('Observation dimensions do not match')
    stars=SkyCoord(ra=np.asarray(ra_deg)*u.deg,dec=np.asarray(dec_deg)*u.deg,frame='icrs')
    earth=unit_rows(stars.transform_to(ITRS(obstime=Time(t))).cartesian.xyz.value.T)
    rotation,error,inliers=robust_rotation(rays,earth,threshold_deg=max_angular_rms_deg);rms=float(np.sqrt(np.mean(error[inliers]**2)))
    if rms>max_angular_rms_deg:raise ValueError(f'Star match is inconsistent: RMS {rms:.3f}°')
    normal=unit_rows(rotation@up)
    # Check attitude stability without mistaking it for total position accuracy.
    accepted=np.flatnonzero(inliers)
    jackknife=[]
    if len(accepted)>=7:
        for omitted in accepted:
            keep=accepted[accepted!=omitted]
            trial,_=proper_rotation(rays[keep],earth[keep])
            cross=np.linalg.norm(np.cross(trial@up,normal))
            dot=float(np.dot(trial@up,normal))
            jackknife.append(float(np.rad2deg(np.arctan2(cross,dot))))
    elevations=np.rad2deg(np.arcsin(np.clip(rays@up,-1,1)))
    lat=float(np.rad2deg(np.arctan2(normal[2],np.hypot(normal[0],normal[1]))))
    lon=float(np.rad2deg(np.arctan2(normal[1],normal[0])))
    radius=None
    if all(v is not None for v in [orientation_error_deg,utc_error_s,camera_alignment_error_deg]):
        values=[float(orientation_error_deg),float(utc_error_s),float(camera_alignment_error_deg)]
        if not all(math.isfinite(x) and x>=0 for x in values):raise ValueError('Input error bounds must be non-negative')
        angular=values[0]+values[2]+3*rms
        radius=6371000*math.radians(angular)+6371000*7.292115e-5*abs(math.cos(math.radians(lat)))*values[1]
    # Atmospheric refraction is not independently modelled in this solver.
    # A radius that omits its bias must not be reported for low-altitude stars.
    low_elevation=bool(np.min(elevations[inliers])<15.0)
    if low_elevation:
        radius=None
    return {'latitude':lat,'longitude':lon,'gps_used':False,'utc':t.isoformat(),'star_count':len(rays),
        'angular_rms_deg':rms,'inlier_star_count':int(np.count_nonzero(inliers)),'rejected_star_count':int(len(rays)-np.count_nonzero(inliers)),'orientation_source':orientation_source,'up_camera':up.tolist(),
        'star_fit_jackknife_max_deg':max(jackknife) if jackknife else None,
        'star_fit_jackknife_kind':'leave_one_star_out_stability_not_total_geographic_accuracy',
        'minimum_star_elevation_deg':float(elevations[inliers].min()),
        'low_elevation_refraction_warning':low_elevation,
        'atmospheric_refraction_corrected':False,
        'clock_sensitivity_km_per_second':float(6371*7.292115e-5*math.cos(math.radians(lat))),
        'rotation_camera_to_itrs':rotation.tolist(),'estimated_radius_m':radius,
        'radius_kind':'conditional_input_error_envelope' if radius is not None else ('withheld_low_elevation_refraction' if low_elevation else 'not_established'),
        'uncertainty_source':uncertainty_source,'confidence_level':None,'geographic_accuracy_m':None,
        'status':'estimate_requires_independent_reference_evaluation',
        'limitations':['This radius is not a validated 95% confidence interval.',
            'Unmeasured level, optics, stabilization, timing and refraction errors can increase the actual geographic error.']}


