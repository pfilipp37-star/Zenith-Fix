import numpy as np
from zenith.calibration import apple_metadata_up

def test_native_axes_and_image_rotation():
    meta=dict(model='iPhone 16 Pro Max',apple_acceleration_vector=[.02,.03,.999],zenith_tilt_deg=3,exif_orientation='1')
    native=apple_metadata_up(meta)
    assert np.allclose(native,np.array([.03,.02,.999])/np.linalg.norm([.03,.02,.999]))
    meta['exif_orientation']='6'
    rotated=apple_metadata_up(meta)
    assert np.allclose(rotated,[-native[1],native[0],native[2]])

def test_unknown_or_mirrored_camera_mapping_is_not_guessed():
    assert apple_metadata_up({'model':'other'}) is None
    assert apple_metadata_up(dict(model='iPhone 16 Pro Max',apple_acceleration_vector=[0,0,1],zenith_tilt_deg=0,exif_orientation='2')) is None
