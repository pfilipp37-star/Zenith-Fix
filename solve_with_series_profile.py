"""Experimental same-device sky-series calibration. No GPS field is read.

This profile belongs to one source capture series, not every phone of its model.
It supplies no validated geographic error bound.
"""
import argparse,json,hashlib,tempfile
from pathlib import Path
import numpy as np
from zenith.plate import normalise_photo,solve_photo
from zenith.full_field import refine_plate
from zenith.navigation import solve_from_gravity,unit_rows


def require_native_geometry(plate):
    if (plate.get('full_field_refinement',{}).get('status')!='accepted'
        or plate.get('projection_model')!='full_native_radial_polynomial'
        or plate.get('virtual_crop_camera')):
        raise ValueError('Stars are identified, but the physical camera axes failed verification; no calibrated location is returned')


def calibrated_up(metadata,profile):
    if profile.get('gps_used_for_fit') is not False:
        raise ValueError('A GPS-free profile is required')
    if (metadata.get('model')!=profile['model'] or metadata.get('focal_35mm')!=profile['focal_35mm']
        or metadata.get('exif_orientation')!='1' or metadata['width']<=metadata['height']):
        raise ValueError('This profile does not cover this camera, zoom or image rotation')
    correction=np.asarray(profile['nominal_camera_to_calibrated_camera'],float)
    if (correction.shape!=(3,3) or not np.isfinite(correction).all()
        or not np.allclose(correction.T@correction,np.eye(3),atol=1e-6)
        or not np.isclose(np.linalg.det(correction),1,atol=1e-6)):
        raise ValueError('Invalid alignment rotation')
    acceleration=np.asarray(metadata['apple_acceleration_vector'],float)
    if acceleration.shape!=(3,) or not .97<np.linalg.norm(acceleration)<1.03:
        raise ValueError('A valid capture-time acceleration vector is required')
    return correction@unit_rows(acceleration[[1,0,2]])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('photo',type=Path);p.add_argument('--profile',type=Path,required=True)
    p.add_argument('--experimental-same-device',action='store_true',help='Explicitly acknowledge same-device research scope')
    p.add_argument('--cached-plate',type=Path,help='Replay a pixel-hash-checked plate; does not rerun detection')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    if not a.experimental_same_device:p.error('The experimental same-device scope must be acknowledged')
    profile=json.loads(a.profile.read_text(encoding='utf-8'))
    with tempfile.TemporaryDirectory() as folder:
        work=Path(folder)/'working.png';metadata=normalise_photo(a.photo,work)
        up=calibrated_up(metadata,profile)
        if a.cached_plate:
            plate=json.loads(a.cached_plate.read_text(encoding='utf-8'))
            if plate['photo_sha256']!=hashlib.sha256(work.read_bytes()).hexdigest():
                raise ValueError('Cached plate belongs to different pixels')
        else:plate=refine_plate(work,solve_photo(work,metadata['utc_from_exif'],focal_35mm=metadata['focal_35mm']))
        try:require_native_geometry(plate)
        except ValueError as error:p.error(str(error))
        result=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],metadata['utc_from_exif'],up,
            orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
    result.update(photo_sha256=hashlib.sha256(a.photo.read_bytes()).hexdigest(),plate=plate,
        calibration_kind=profile['kind'],profile_sha256=hashlib.sha256(a.profile.read_bytes()).hexdigest(),
        geographic_accuracy_m=None,estimated_radius_m=None,location_confirmed=False,
        calibration_scope=profile['scope'],experimental=True)
    result['limitations']+=['This profile is not approved for arbitrary phones of the same model.',
        'Stationary site and physical device identity were not independently certified.',
        'Atmosphere assumes 1010 hPa and 10 C.']
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['latitude','longitude','star_count','gps_used','experimental']},indent=2))


if __name__=='__main__':main()
