"""Experimental GPS-free alignment from six real, non-control exposures.

Four frames use digital zoom from the same physical main lens (EXIF 6.765 mm).
The central digital-crop optical-axis assumption is unverified, so this profile
is never automatically deployed as a device calibration.
"""
import json,copy
from pathlib import Path
import numpy as np
from astropy.coordinates import SkyCoord,ITRS
from astropy import units as u
from astropy.time import Time
from astropy.utils import iers
from scipy.spatial.transform import Rotation
from zenith.navigation import unit_rows,proper_rotation,solve_from_gravity,parse_utc
from zenith.series_calibration import fit_alignment,CalibrationQualityError
from zenith.calibration import apple_metadata_up
from zenith.plate import catalogue_at_time,camera_rays

iers.conf.auto_download=False
root=Path(__file__).resolve().parent
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
optics=json.loads((root/'capture_series/real_series_optics_predictions.json').read_text())
heldout=set(optics['heldout_photo_sha256'])
rows=[]
def optical_rays(xy,p):
    f,cx,cy,k1,k2=p;uv=(np.asarray(xy)-[cx,cy])/f;r2=np.sum(uv**2,axis=1)
    uv*=(1+k1*r2+k2*r2*r2)[:,None]
    return unit_rows(np.column_stack([uv,np.ones(len(uv))]))
for name in ['00_rectified','08_rectified','01_zoom','05_zoom','09_zoom','13_zoom']:
    data=json.loads((root/'capture_series/sliding'/f'{name}.json').read_text())
    assert data['sha256'] not in heldout and data['matches']
    meta=next(r for r in manifest if r.get('sha256')==data['sha256'])
    assert meta['model']=='iPhone 16 Pro Max' and abs(meta['focal_mm']-6.765)<.01
    if name.endswith('_rectified'):
        unique={}
        for region in data['matches']:
            for hip,yx in zip(region['result']['matched_catID'],region['native_centroids_yx']):
                unique.setdefault(int(hip),[]).append(yx)
        ids=[];yx=[]
        for hip,coordinates in unique.items():
            coordinates=np.array(coordinates)
            if np.max(np.linalg.norm(coordinates-coordinates.mean(axis=0),axis=1))<3:
                ids.append(hip);yx.append(coordinates.mean(axis=0))
        ra,dec,used=catalogue_at_time(ids,meta['utc_from_exif'],None)
        rays=optical_rays(np.array(yx)[used,::-1],optics['fixed_centre_parameters'])
    else:
        region=data['matches'][0];r=region['result'];size=region['crop'][2]
        ra,dec,used=catalogue_at_time(r['matched_catID'],meta['utc_from_exif'],None)
        rays=camera_rays(np.array(r['matched_centroids'])[used],(size,size),r['FOV'],r['distortion'])
    earth=unit_rows(SkyCoord(ra=np.array(ra)*u.deg,dec=np.array(dec)*u.deg).transform_to(ITRS(obstime=Time(parse_utc(meta['utc_from_exif'])))).cartesian.xyz.value.T)
    rotation,errors=proper_rotation(rays,earth)
    good=errors<.1
    if good.sum()<6:raise ValueError('Too few consistent catalogue stars')
    rotation,errors=proper_rotation(rays[good],earth[good])
    # Axis permutation is independent of digital zoom; permission to deploy is not.
    axis_metadata=copy.deepcopy(meta);axis_metadata['focal_35mm']=24
    up=apple_metadata_up(axis_metadata)
    if up is None:raise ValueError('No valid Apple capture-time acceleration')
    rows.append({'name':name,'photo_sha256':data['sha256'],'utc':meta['utc_from_exif'],
                 'rotation_camera_to_itrs':rotation.tolist(),'up_camera_nominal':up,
                 'stars':int(good.sum()),'angular_rms_arcsec':float(np.sqrt(np.mean(errors**2))*3600),
                 'digital_zoom':name.endswith('_zoom')})
rejection=None
try:
    result=fit_alignment([r['rotation_camera_to_itrs'] for r in rows],[r['up_camera_nominal'] for r in rows])
except CalibrationQualityError as error:
    # Keep a failed candidate for reproducibility and external error comparison.
    # Its matrix is never registered in the app as usable calibration.
    result=error.diagnostics
    rejection=str(error)
matrix=np.array(result['nominal_camera_to_calibrated_camera'])
result.update(input_rows=rows,calibration_photo_sha256=[r['photo_sha256'] for r in rows],
              heldout_photo_sha256=sorted(heldout),controls_in_fit=False,gps_used_for_fit=False,
              correction_angle_deg=float(np.rad2deg(np.linalg.norm(Rotation.from_matrix(matrix).as_rotvec()))),
              limitations=['Digital-crop optical axis has not been independently measured.',
                           'Same physical camera unit and one fixed yard are supported by author/series provenance, not camera serial or surveyed measurements.',
                           'Only six observations; no independent same-configuration calibration series.'],
              rejection_reason=rejection,calibration_quality_passed=rejection is None,
              deployed=False,predictions=[])
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    prediction=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],
                                 matrix@apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    result['predictions'].append({'id':ident,'prediction':prediction})
(root/'capture_series/real_series_alignment_predictions.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print('Alignment correction deg',result['correction_angle_deg'],'residual deg',result['series_residual_rms_deg'],'condition',result['condition_number'])
print('Frozen predictions',[(r['id'],r['prediction']['latitude'],r['prediction']['longitude']) for r in result['predictions']])
print('Calibration frames',[(r['name'],r['stars'],r['angular_rms_arcsec']) for r in rows])
