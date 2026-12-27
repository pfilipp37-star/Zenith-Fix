"""Robust combination of declared same-site captures, with no GPS references.

Combining captures can reduce independent errors, not a shared calibration bias.
Disagreement statistics are not validated geographic confidence intervals.
"""
import math
import numpy as np
from .navigation import parse_utc,unit_rows


def combine_session(records,*,stationary_site_confirmed=False,allow_unverified=False):
    if not stationary_site_confirmed:raise ValueError('One stationary site must be explicitly confirmed')
    if not isinstance(records,list) or any(not isinstance(r,dict) for r in records):
        raise ValueError('A list of capture records is required')
    if not 3<=len(records)<=100:raise ValueError('Provide three to one hundred distinct captures')
    identities=[];digests=[];times=[];vectors=[];unverified=[]
    for i,r in enumerate(records):
        if any(k in r for k in ('reference','evaluation_reference','reference_latitude','reference_longitude')):
            raise ValueError('Reference coordinates must stay outside session estimation')
        if r.get('gps_used') is not False:raise ValueError('Every input must be a GPS-free solver result')
        identity=tuple(r.get(k) for k in ('physical_device_id','camera_id','profile_sha256'))
        if not all(isinstance(x,str) and x for x in identity):raise ValueError('Device, camera and profile identity are required')
        if len(identity[2])!=64 or any(c not in '0123456789abcdef' for c in identity[2].lower()):
            raise ValueError('Calibration profile SHA-256 is required')
        identities.append((*identity[:2],identity[2].lower()))
        digest=r.get('photo_sha256','')
        if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest.lower()):raise ValueError('Original photo SHA-256 is required')
        digests.append(digest.lower());times.append(parse_utc(r['utc']))
        lat,lon=float(r['latitude']),float(r['longitude'])
        if not math.isfinite(lat+lon) or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('Invalid computed coordinates')
        a,b=np.deg2rad([lat,lon]);vectors.append([np.cos(a)*np.cos(b),np.cos(a)*np.sin(b),np.sin(a)])
        quality=r.get('quality') or {}
        if not all(quality.get(k) is True for k in ('native_camera_axes_verified','capture_window_consistent','independent_alignment_calibration')):unverified.append(i)
    if len(set(identities))!=1:raise ValueError('Do not mix physical devices, cameras or calibration profiles')
    if len(set(digests))!=len(records) or len(set(times))!=len(records):raise ValueError('Duplicate images or indistinguishable capture times cannot count as independent captures')
    if (max(times)-min(times)).total_seconds()>900:raise ValueError('Session exceeds the 15-minute capture window')
    if unverified and not allow_unverified:raise ValueError('Some captures lack verified native axes, capture windows or independent alignment')
    v=np.asarray(vectors,float)
    angle=lambda a,b:np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),np.sum(a*b,axis=-1))
    largest=max(float(angle(a,b)) for a in v for b in v)
    if largest>np.deg2rad(5):raise ValueError('Captures contradict a single local session; inspect timing and orientation')
    centre=unit_rows(v.mean(axis=0))
    for _ in range(2000):
        distance=np.linalg.norm(v-centre,axis=1)
        weights=1/np.maximum(distance,1e-10)
        candidate=unit_rows(np.sum(v*weights[:,None],axis=0))
        if np.linalg.norm(candidate-centre)<1e-12:
            centre=candidate;break
        centre=candidate
    distances=6371*np.asarray([angle(centre,x) for x in v])
    return {'latitude':float(np.rad2deg(np.arctan2(centre[2],np.hypot(centre[0],centre[1])))),
        'longitude':float(np.rad2deg(np.arctan2(centre[1],centre[0]))),
        'gps_used':False,'method':'spherical_chordal_geometric_median','capture_count':len(records),
        'status':'diagnostic_unverified_inputs' if unverified else 'provisional_session_estimate',
        'unverified_input_indices':unverified,'maximum_pair_separation_km':6371*largest,
        'input_disagreement_km':distances.tolist(),'median_input_disagreement_km':float(np.median(distances)),
        'estimated_radius_m':None,'geographic_accuracy_m':None,'input_photo_sha256':digests,
        'limitations':['Session identity and stationary site are caller declarations, not authenticated hardware evidence.',
            'Shared sensor, timing and optical biases do not disappear by averaging.',
            'Disagreement is not geographic error or a validated confidence radius.',
            'Distinct hashes and timestamps do not prove independent sensor errors.']}
