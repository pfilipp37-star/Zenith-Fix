"""Functional vector/timing tests, not real capture or location accuracy evidence."""
import copy
import numpy as np
import pytest
from zenith.capture_window import assess_capture_window
from zenith.calibration import calibrated_vertical


def record():
    return {'photo_sha256':'test-photo','utc':'2026-12-26T18:00:00Z',
        'clock_relationship':'shared_monotonic_verified','utc_reference':'exposure_midpoint',
        'sensor_coordinate_convention':'right_handed_sensor_up',
        'exposure_start_ns':'200000000','exposure_end_ns':'800000000',
        'sensor_to_camera':np.eye(3).tolist(),'stationary':True,
        'axis_alignment_source':'independent_camera_calibration',
        'gravity_samples':[{'t_ns':str(i*50_000_000),'up_sensor':[0,0,1],
                           'rotation_rate_rad_s':[0,0,0]} for i in range(21)]}


def test_complete_window_supplies_measured_mean_to_calibration():
    r=record();quality=assess_capture_window(r)
    assert quality['up_sensor']==pytest.approx([0,0,1])
    assert quality['exposure_duration_s']==pytest.approx(.6)
    up,bounds=calibrated_vertical(r,'test-photo',r['utc'])
    assert up==pytest.approx([0,0,1]) and bounds==[None,None,None]
    assert quality['geographic_accuracy_m'] is None


def test_large_monotonic_uptime_keeps_nanosecond_order():
    r=record();shift=8_000_000_000_000_000_000
    for key in ['exposure_start_ns','exposure_end_ns']:r[key]=str(int(r[key])+shift)
    for sample in r['gravity_samples']:sample['t_ns']=str(int(sample['t_ns'])+shift)
    assert assess_capture_window(r)['exposure_duration_s']==pytest.approx(.6)


@pytest.mark.parametrize('change',[
    {'clock_relationship':'browser_reading_before_camera'},
    {'utc_reference':'file_modification_time'},
    {'sensor_coordinate_convention':'unknown'},
    {'exposure_start_ns':100.5}, {'exposure_start_ns':True},
    {'exposure_end_ns':'200000000'}, {'exposure_end_ns':'2000000000'},
    {'gravity_samples':[]}, {'up_sensor':[1,0,0]},
])
def test_invalid_or_unpaired_capture_is_rejected(change):
    r=record();r.update(change)
    with pytest.raises((ValueError,KeyError)):assess_capture_window(r)


def test_gap_duplicate_and_nonfinite_samples_are_rejected():
    r=record();r['gravity_samples']=[s for s in r['gravity_samples'] if not 300_000_000<int(s['t_ns'])<650_000_000]
    with pytest.raises(ValueError,match='gap'):assess_capture_window(r)
    r=record();r['gravity_samples'][8]['t_ns']=r['gravity_samples'][7]['t_ns']
    with pytest.raises(ValueError,match='increasing'):assess_capture_window(r)
    r=record();r['gravity_samples'][8]['up_sensor'][0]=float('nan')
    with pytest.raises(ValueError,match='Finite'):assess_capture_window(r)


def test_rotation_about_vertical_is_detected_even_when_gravity_is_constant():
    r=record()
    for sample in r['gravity_samples']:sample['rotation_rate_rad_s']=[0,0,.1]
    with pytest.raises(ValueError,match='Gyroscope'):assess_capture_window(r)


def test_direction_motion_is_not_hidden_by_averaging():
    r=record()
    r['gravity_samples'][10]['up_sensor']=[.01,0,np.sqrt(1-.01**2)]
    with pytest.raises(ValueError,match='direction'):assess_capture_window(r)


def test_samples_beyond_exposure_do_not_change_weighted_mean():
    r=record()
    r['gravity_samples'][0]['up_sensor']=[.01,0,np.sqrt(1-.01**2)]
    assert assess_capture_window(r)['up_sensor']==pytest.approx([0,0,1])


def test_wrong_hash_or_utc_does_not_attach_window_to_another_photo():
    r=record()
    with pytest.raises(ValueError,match='SHA-256'):calibrated_vertical(r,'other-photo',r['utc'])
    with pytest.raises(ValueError,match='0.5'):calibrated_vertical(r,'test-photo','2026-12-26T18:00:05Z')
