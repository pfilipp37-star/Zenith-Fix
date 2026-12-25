"""Independent capture-time gravity and camera alignment calibration."""
import numpy as np
from .navigation import parse_utc,unit_rows

def calibrated_vertical(record,photo_sha256,utc):
    """Use a measured up vector, not a live reading taken after exposure.
    Matrix maps sensor coordinates to normalized image right/down/forward.
    Error bounds are optional and must come from independent calibration.
    """
    if not isinstance(record,dict) or record.get('photo_sha256')!=photo_sha256:
        raise ValueError('Gravity record must identify the original photo by SHA-256')
    if abs((parse_utc(record['utc'])-parse_utc(utc)).total_seconds())>0.5:
        raise ValueError('Gravity sample must be within 0.5 seconds of capture time')
    matrix=np.asarray(record['sensor_to_camera'],float)
    if matrix.shape!=(3,3) or not np.isfinite(matrix).all() or not np.allclose(matrix.T@matrix,np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(matrix),1,atol=1e-5):
        raise ValueError('Camera calibration must be a proper rotation matrix')
    up=np.asarray(record['up_sensor'],float)
    if up.shape!=(3,) or not np.isfinite(up).all() or not .97<=np.linalg.norm(up)<=1.03:
        raise ValueError('Expected a stationary normalized sensor up vector')
    bounds=[]
    for key in ('orientation_error_deg','utc_error_s','camera_alignment_error_deg'):
        value=record.get(key)
        if value is not None:
            value=float(value)
            if not np.isfinite(value) or value<0:raise ValueError('Invalid calibration error bound')
        bounds.append(value)
    return unit_rows(matrix@up).tolist(),bounds
