import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from zenith.series_calibration import fit_alignment,CalibrationQualityError

def test_alignment_recovers_known_bias_without_site_coordinates():
    # Algebraic exercise only, no generated images or claimed field accuracy.
    rotations=Rotation.from_euler('xyz',[[10,20,30],[30,-20,50],[-40,15,80],[60,40,120],[-20,60,-10],[50,-30,10],[5,70,30],[80,10,20]],degrees=True).as_matrix()
    normal=np.array([.3,.4,np.sqrt(.75)])
    correction=Rotation.from_euler('xyz',[.2,-.15,.1],degrees=True).as_matrix()
    up=np.einsum('nji,j->ni',rotations,normal)@correction
    result=fit_alignment(rotations,up)
    assert np.allclose(result['nominal_camera_to_calibrated_camera'],correction,atol=1e-6)
    assert result['gps_used'] is False

def test_identical_pointings_are_rejected():
    with pytest.raises(ValueError):fit_alignment(np.repeat(np.eye(3)[None],6,axis=0),np.repeat([[0,0,1.]],6,axis=0))


def test_observable_but_inconsistent_series_does_not_export_calibration():
    # Functional geometry test only; no generated photographs.
    rotations=Rotation.from_euler('xyz',[[10,20,30],[30,-20,50],[-40,15,80],[60,40,120],[-20,60,-10],[50,-30,10],[5,70,30],[80,10,20]],degrees=True).as_matrix()
    normal=np.array([.3,.4,np.sqrt(.75)])
    up=np.einsum('nji,j->ni',rotations,normal)
    up[0]=Rotation.from_euler('x',3,degrees=True).apply(up[0])
    with pytest.raises(CalibrationQualityError) as error:
        fit_alignment(rotations,up)
    assert error.value.diagnostics['status']=='rejected_inconsistent_series'
    assert error.value.diagnostics['series_residual_rms_deg']>.1
