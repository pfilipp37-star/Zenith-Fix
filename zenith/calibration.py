"""Independent capture-time gravity and camera alignment calibration."""
import numpy as np
from .navigation import parse_utc,unit_rows
from .capture_evidence import looks_like_evidence,calibrated_up_from_evidence

def apple_metadata_up(metadata):
    """Nominal rear-camera axes, NOT device-specific optical/IMU calibration.

    ExifTool Apple.pm defines left-handed X left/Y bottom/Z into face.
    Apple ARCamera native landscape x runs from front camera to Home button.
    Image rays use x right/y down/z forward. Thus native image up = (Y,X,Z).
    Apply the same EXIF image rotation as ImageOps.exif_transpose.
    No reference location or photo-specific fitted rotation is accepted.
    """
    if metadata.get('model')!='iPhone 16 Pro Max':return None
    vector=metadata.get('apple_acceleration_vector')
    if vector is None:return None
    a=np.asarray(vector,float)
    if a.shape!=(3,) or not np.isfinite(a).all() or not .97<np.linalg.norm(a)<1.03:return None
    orientation=str(metadata.get('exif_orientation',''))
    x,y,z=a[1],a[0],a[2]
    transforms={'1':(x,y,z),'3':(-x,-y,z),'6':(-y,x,z),'8':(y,-x,z)}
    if orientation not in transforms:return None
    width,height=metadata.get('width'),metadata.get('height')
    if width and height and width!=height and (height>width)!=(orientation in ('6','8')):return None
    if not 0<=metadata.get('zenith_tilt_deg',99)<=75:return None
    if 'lens_model' in metadata and 'back' not in metadata['lens_model'].lower():return None
    if metadata.get('focal_35mm',24)>28:return None
    return unit_rows(transforms[orientation]).tolist()

def calibrated_vertical(record,photo_sha256,utc):
    """Use a measured up vector, not a live reading taken after exposure.

    Accepts either the full capture-evidence record (schema
    zenith-fix-capture-evidence/1, analysed sample by sample) or the compact
    legacy single-vector form. Both require an independently calibrated
    sensor-to-camera transform and capture-time stationarity evidence.
    Matrix maps sensor coordinates to normalized image right/down/forward.
    Error bounds are optional and must come from independent calibration.
    """
    if looks_like_evidence(record):
        gravity=calibrated_up_from_evidence(record,utc=utc,photo_sha256=photo_sha256)
        return (gravity['up_camera'],
                (gravity['orientation_error_deg'],gravity['utc_uncertainty_s'],gravity['camera_alignment_error_deg']),
                gravity)
    if not isinstance(record,dict) or record.get('photo_sha256')!=photo_sha256:
        raise ValueError('Gravity record must identify the original photo by SHA-256')
    if abs((parse_utc(record['utc'])-parse_utc(utc)).total_seconds())>0.5:
        raise ValueError('Gravity sample must be within 0.5 seconds of capture time')
    matrix=np.asarray(record['sensor_to_camera'],float)
    if matrix.shape!=(3,3) or not np.isfinite(matrix).all() or not np.allclose(matrix.T@matrix,np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(matrix),1,atol=1e-5):
        raise ValueError('Camera calibration must be a proper rotation matrix')
    if 'gravity_samples' in record:
        from .capture_window import assess_capture_window
        up=np.asarray(assess_capture_window(record)['up_sensor'])
    elif record.get('platform')=='android' and 'gravity_m_s2' in record:
        # Android TYPE_GRAVITY follows accelerometer sign (screen-up => +Z).
        # The supplied matrix must map device axes to the normalized photo.
        gravity=np.asarray(record['gravity_m_s2'],float)
        if gravity.shape!=(3,) or not np.isfinite(gravity).all() or not 9.5<=np.linalg.norm(gravity)<=10.1:
            raise ValueError('Android gravity must be a stationary TYPE_GRAVITY vector in m/s²')
        if record.get('axis_alignment_source')!='independent_camera_calibration':
            raise ValueError('Android capture requires independent sensor-to-photo calibration')
        up=unit_rows(gravity)
    else:
        if 'up_sensor' not in record:
            raise ValueError('A capture-time sensor up vector is required')
        up=np.asarray(record['up_sensor'],float)
    if up.shape!=(3,) or not np.isfinite(up).all() or not .97<=np.linalg.norm(up)<=1.03:
        raise ValueError('Expected a stationary normalized sensor up vector')
    # A static photo cannot prove that the phone was stationary at exposure.
    # Require explicit capture-time quality evidence for claimed precision.
    if record.get('stationary') is not True:
        raise ValueError('Gravity sample must be marked stationary at capture time')
    if record.get('axis_alignment_source')!='independent_camera_calibration':
        raise ValueError('An independently calibrated sensor-to-photo transform is required')
    bounds=[]
    for key in ('orientation_error_deg','utc_error_s','camera_alignment_error_deg'):
        value=record.get(key)
        if value is not None:
            value=float(value)
            if not np.isfinite(value) or value<0:raise ValueError('Invalid calibration error bound')
        bounds.append(value)
    return unit_rows(matrix@up).tolist(),bounds
