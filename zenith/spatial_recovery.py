"""Experimental non-central blind seeds, followed by verified native-axis recovery.

A local crop camera is NEVER a valid camera/IMU frame for geolocation.
Only accepted full-native-field reconstruction can leave this function.
No location or accelerometer is used to find the stars or choose a projection.
"""
import numpy as np
from PIL import Image
from .plate import solve_photo,PlateSolveError
from .full_field import refine_plate


def recover_spatial_plate(photo,utc,*,focal_35mm,progress=None):
    if not 10<=float(focal_35mm)<=50:raise ValueError('Unsupported native focal estimate')
    with Image.open(photo) as image:w,h=image.size
    native_focal=float(focal_35mm)*np.hypot(w,h)/43.2666153
    attempts=[]
    for centre in [(0.75,0.25),(0.25,0.25),(0.75,0.75),(0.25,0.75)]:
        try:
            seed=solve_photo(photo,utc,crop_sizes=(1400,1024),focal_35mm=focal_35mm,
                progress=progress,_catalogue_only=True,_crop_centre=centre,_robust_photometry=True)
            seed.update(virtual_crop_camera=True,native_focal_estimate_px=native_focal)
            result=refine_plate(photo,seed,progress=progress)
            diagnostic=result.get('full_field_refinement',{})
            attempts.append({'centre':centre,'seed_stars':seed['star_count'],
                'native_recovery':diagnostic.get('status'),'reason':diagnostic.get('reason')})
            if diagnostic.get('status')=='accepted' and result.get('projection_model')=='full_native_radial_polynomial':
                result.update(virtual_crop_camera=False,spatial_recovery_attempts=attempts,
                    coordinate_frame='full_native_camera_after_verified_reconstruction')
                return result
        except PlateSolveError as error:
            attempts.append({'centre':centre,'status':'no_reliable_catalogue_match','attempts':error.attempts})
    raise PlateSolveError('No verified full-native camera axes recovered from non-central regions',attempts)
