"""Algebraic vectors only, not generated photographs or accuracy claims."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from zenith.navigation import unit_rows
from zenith.series_calibration import fit_robust_alignment,CalibrationQualityError


def observations():
    rng=np.random.default_rng(42)
    attitudes=Rotation.random(10,random_state=rng).as_matrix()
    correction=Rotation.from_euler('xyz',[.2,-.25,.1],degrees=True).as_matrix()
    normal=unit_rows([.4,-.7,.6])
    up=np.array([correction.T@a.T@normal for a in attitudes])
    return attitudes,up,correction


def test_one_bad_capture_does_not_poison_calibration():
    attitudes,up,correction=observations()
    up[3]=unit_rows(up[3]+[.05,-.03,.02])
    result=fit_robust_alignment(attitudes,up)
    assert result['retained_input_indices']==[0,1,2,4,5,6,7,8,9]
    assert np.allclose(result['nominal_camera_to_calibrated_camera'],correction,atol=1e-5)
    assert result['gps_used'] is False
    assert len(result['leave_one_capture_out'])==9


def test_insufficient_data_and_excessive_rejection_are_not_accepted():
    attitudes,up,_=observations()
    with pytest.raises(ValueError):fit_robust_alignment(attitudes[:6],up[:6])
    with pytest.raises(ValueError):fit_robust_alignment(attitudes,up,max_rejected_fraction=.5)
