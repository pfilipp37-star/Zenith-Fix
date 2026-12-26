import numpy as np
import pytest
from zenith.calibration import calibrated_vertical


def record():
    return {
        'photo_sha256':'test-photo',
        'utc':'2026-12-26T18:00:00Z',
        'sensor_to_camera':np.eye(3).tolist(),
        'up_sensor':[0,0,1],
        'stationary':True,
        'axis_alignment_source':'independent_camera_calibration',
    }


def test_calibrated_capture_gravity():
    r=record()
    up,bounds=calibrated_vertical(r,r['photo_sha256'],r['utc'])
    assert up==pytest.approx([0,0,1])
    assert bounds==[None,None,None]


@pytest.mark.parametrize('change',[
    {'stationary':False},
    {'axis_alignment_source':'nominal'},
    {'up_sensor':[0,0,0]},
    {'utc':'2026-12-26T18:00:02Z'},
])
def test_untrusted_capture_metadata_rejected(change):
    r=record()
    r.update(change)
    with pytest.raises((ValueError,KeyError)):
        calibrated_vertical(r,'test-photo','2026-12-26T18:00:00Z')
