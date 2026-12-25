"""Catalogue/PSF evidence for every detection; never converts unmatched pixels to negatives.

Reference station location is used ONLY to review this recorded frame. It is not
an input to the detector or to the GPS-free location-estimation API.
"""
import csv
import gzip
import hashlib
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
import warnings
import numpy as np
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parents[1]
CATALOG=ROOT/'data/catalogs/hipparcos_full.tsv'
CALIBRATION=ROOT/'data/ascal/allsky_systems/ascal-oja-data/allsky_systems/results/lt_skycama_20260115T2311/calibration.json'


@lru_cache(maxsize=1)
def load_catalogue():
    if not CATALOG.is_file():raise ValueError('Полный каталог Hipparcos пока не загружен.')
    with CATALOG.open(encoding='utf-8-sig') as f:
        lines=[line for line in f if line.strip() and not line.startswith('#')]
    stars=[]
    for row in csv.DictReader(lines,delimiter='\t'):
        try:
            values=[int(row['HIP'])]+[float(row[k]) for k in ['RAICRS','DEICRS','Vmag','pmRA','pmDE']]
            if not all(np.isfinite(v) for v in values):continue
            stars.append(values)
        except (ValueError,KeyError):continue
    if len(stars)<100000:raise ValueError('Каталог неполон; автоматическое подтверждение отключено.')
    return np.asarray(stars,dtype=float)


def project_altaz(alt,az,model):
    a,z=np.deg2rad(alt),np.deg2rad(az)
    vectors=np.column_stack((np.cos(a)*np.sin(z),np.cos(a)*np.cos(z),np.sin(a)))
    ax,ay=np.deg2rad([model.get('tau_x',0),model.get('tau_y',0)])
    rx=np.array([[1,0,0],[0,np.cos(ax),np.sin(ax)],[0,-np.sin(ax),np.cos(ax)]])
    ry=np.array([[np.cos(ay),0,np.sin(ay)],[0,1,0],[-np.sin(ay),0,np.cos(ay)]])
    camera=vectors@(ry@rx).T
    theta=np.arccos(np.clip(camera[:,2],-1,1))
    azimuth=np.arctan2(camera[:,0],camera[:,1])
    radius=theta.copy()
    for i,k in enumerate(model.get('k',[]),1):radius+=k*theta**(2*i+1)
    radius*=model['f'];angle=np.deg2rad(model['psi'])-azimuth
    u,v=radius*np.sin(angle),-radius*np.cos(angle)
    if model.get('p') is not None:
        p1,p2=model['p'];un,vn=u/model['f'],v/model['f'];r2=un*un+vn*vn
        u=u+(p1*(r2+2*un*un)+2*p2*un*vn)*model['f']
        v=v+(2*p1*un*vn+p2*(r2+2*vn*vn))*model['f']
    x=model['cx']+u;y=model['cy']+v
    if model.get('mirror'):x=model['width']-1-x
    return np.column_stack((x,y))


@lru_cache(maxsize=4)
def predicted_catalogue(utc_start,exposure_s):
    from astropy import units as u
    from astropy.coordinates import SkyCoord,EarthLocation,AltAz
    from astropy.time import Time,TimeDelta
    from astropy.utils import iers
    iers.conf.auto_download=False
    model=json.loads(CALIBRATION.read_text());site=model['meta']['site'];cat=load_catalogue()
    t=Time(utc_start)+TimeDelta(exposure_s/2,format='sec')
    stars=SkyCoord(ra=cat[:,1]*u.deg,dec=cat[:,2]*u.deg,
        pm_ra_cosdec=cat[:,4]*u.mas/u.yr,pm_dec=cat[:,5]*u.mas/u.yr,
        obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        stars=stars.apply_space_motion(new_obstime=t)
    # Keep propagated directions; the distance-free proper-motion differential
    # cannot be transformed to topocentric Cartesian coordinates in Astropy.
    stars=SkyCoord(ra=stars.ra,dec=stars.dec,frame='icrs')
    location=EarthLocation.from_geodetic(site['lon']*u.deg,site['lat']*u.deg,site['elev']*u.m)
    frame=AltAz(obstime=t,location=location,pressure=(1010*np.exp(-site['elev']/8400))*u.hPa)
    horizontal=stars.transform_to(frame);alt=horizontal.alt.deg;az=horizontal.az.deg
    xy=project_altaz(alt,az,model)
    visible=(alt>=10)&(xy[:,0]>=0)&(xy[:,0]<model['width'])&(xy[:,1]>=0)&(xy[:,1]<model['height'])
    return cat[visible],xy[visible],len(cat)


def point_profile(image,x,y):
    x,y=int(round(x)),int(round(y));h,w=image.shape
    if x<7 or y<7 or x>=w-7 or y>=h-7:return 0.,0.,False
    patch=image[y-7:y+8,x-7:x+8];yy,xx=np.mgrid[-7:8,-7:8];r2=xx*xx+yy*yy
    ring=patch[(r2>=25)&(r2<=49)];background=float(np.median(ring))
    sigma=max(float(1.4826*np.median(np.abs(ring-background))),1.)
    core=patch[4:11,4:11]-background;peak=max(float(core.max()),0.)
    snr=peak/sigma
    weights=np.maximum(core,0);mass=weights.sum();yyc,xxc=np.mgrid[-3:4,-3:4]
    width=2.355*np.sqrt(float((weights*(xxc*xxc+yyc*yyc)).sum())/max(2*mass,1e-8))
    half=int(np.count_nonzero(core>=peak/2)) if peak>0 else 0
    supported=snr>=5 and half>=4 and 1.8<=width<=7
    return snr,width,bool(supported)


def review_candidates(image_path,detections,annotation,destination):
    from astropy.io import fits
    from .evaluate import match_labelled_points
    if 'lt_skycama_a_e_20260115_201' not in Path(image_path).name:
        return {'status':'no_verified_camera_calibration','processed':0,'labels_changed':False}
    cat,xy,total=predicted_catalogue(annotation['capture_utc'],float(annotation['exposure_s']))
    reference_by_id={int(row[0]):pos for row,pos in zip(cat,xy)}
    errors=[np.linalg.norm(reference_by_id[s['hip']]-[s['x'],s['y']]) for s in annotation['stars'] if s.get('hip') in reference_by_id]
    if len(errors)<30 or np.median(errors)>1.5 or np.percentile(errors,90)>3:
        return {'status':'calibration_gate_failed','processed':0,'reference_median_px':float(np.median(errors)) if errors else None,'labels_changed':False}
    with fits.open(image_path) as hdus:
        image=np.asarray(next(h.data for h in hdus if h.data is not None),dtype=np.float32)
    _,pred,pairs=match_labelled_points(detections,annotation,3)
    known={p for _,p,_ in pairs};tree=cKDTree(xy);neighbors=tree.query_ball_point(pred,.8)
    counts=Counter();newcounts=Counter();records=[];supported_unlabelled=[];catalogue_ids=[]
    for i,point in enumerate(detections):
        x,y=point['x'],point['y'];snr,width,shape_ok=point_profile(image,x,y)
        original_fp=any(a<=x<c and b<=y<d for a,b,c,d in annotation.get('reviewed_background',[]))
        row={'x':x,'y':y,'score':point['score'],'snr':round(snr,3),'fwhm_proxy_px':round(width,3),'hip':'','catalogue_distance_px':''}
        if i in known:status='existing_reference_star'
        elif original_fp:status='existing_reviewed_background_false_positive'
        elif not shape_ok:status='no_point_source_profile_support'
        elif not neighbors[i]:status='no_catalogue_match_within_0.8px'
        elif len(neighbors[i])>1:status='ambiguous_catalogue_match'
        else:
            j=neighbors[i][0];status='catalogue_and_psf_supported_candidate'
            row['hip']=int(cat[j,0]);row['catalogue_distance_px']=round(float(np.linalg.norm(xy[j]-[x,y])),4)
            supported_unlabelled.append([x,y]);catalogue_ids.append(int(cat[j,0]))
        row['status']=status;records.append(row);counts[status]+=1
        if i not in known and not original_fp:newcounts[status]+=1
    # A translated catalogue is a control for chance alignments, not ground truth.
    random_counts=[]
    if supported_unlabelled:
        candidates=np.asarray(supported_unlabelled)
        for delta in [(30,0),(-30,0),(0,30),(0,-30)]:
            d,_=cKDTree(xy+delta).query(candidates)
            random_counts.append(int(np.count_nonzero(d<=.8)))
    out=Path(destination);out.parent.mkdir(parents=True,exist_ok=True)
    with gzip.open(out,'wt',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]) if records else ['status']);writer.writeheader();writer.writerows(records)
    summary={'status':'all_candidates_reviewed','processed':len(records),'original_unlabelled_candidates':sum(newcounts.values()),
        'catalogue_records':total,'catalogue':'ESA 1997 Hipparcos / CDS VizieR I/239/hip_main',
        'reference_calibration_median_px':float(np.median(errors)),'counts':dict(counts),'unlabelled_counts':dict(newcounts),
        'additional_positional_psf_supported':len(supported_unlabelled),'shift_control_matches':random_counts,
        'records':str(out),'labels_changed':False,'used_for_training':False,'geographic_accuracy_m':None,
        'limitations':'Automatic catalogue/PSF evidence; not human ground truth. Unmatched or profile-rejected points remain unlabelled, not negative training examples. Catalogue is not complete at all magnitudes.'}
    out.with_suffix('.summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    return summary
