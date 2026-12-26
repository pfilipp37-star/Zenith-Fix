"""Check declared native capture/sensor timing; never infer location accuracy.

This verifies record consistency, not hardware authenticity or camera/IMU bias.
It cannot turn a browser reading taken before opening a camera into a paired
capture. Native clients must supply a verified shared monotonic time base.
"""
import math
import numpy as np
from .navigation import unit_rows


def _ns(value):
    if isinstance(value,str) and value.isascii() and value.isdigit():value=int(value)
    if isinstance(value,bool) or not isinstance(value,int) or not 0<=value<2**63:
        raise ValueError('Native timestamps must be non-negative integer nanoseconds or decimal strings')
    return value


def assess_capture_window(record,*,max_gap_s=.1,max_spread_deg=.1,max_rotation_deg=.05):
    """Return time-weighted sensor up and quality diagnostics, with no error radius."""
    if not all(math.isfinite(x) and x>0 for x in (max_gap_s,max_spread_deg,max_rotation_deg)):
        raise ValueError('Invalid capture quality policy')
    if record.get('clock_relationship')!='shared_monotonic_verified':
        raise ValueError('Camera and sensor timestamps need a verified shared monotonic clock')
    if record.get('utc_reference')!='exposure_midpoint':
        raise ValueError('Capture UTC must explicitly refer to the exposure midpoint')
    if record.get('sensor_coordinate_convention')!='right_handed_sensor_up':
        raise ValueError('Sensor samples must declare a calibrated right-handed up-vector convention')
    start=_ns(record['exposure_start_ns']);end=_ns(record['exposure_end_ns'])
    if end<=start or end-start>120_000_000_000:
        raise ValueError('A single positive exposure up to 120 seconds is required')
    samples=record.get('gravity_samples')
    if not isinstance(samples,list) or not 8<=len(samples)<=20000:
        raise ValueError('Provide 8 to 20000 capture-time gravity and gyro samples')
    times=[_ns(x['t_ns']) for x in samples]
    if any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError('Sensor timestamps must be strictly increasing')
    if times[0]>start or times[-1]<end:
        raise ValueError('Sensor samples must bracket the entire camera exposure')
    up=np.asarray([x['up_sensor'] for x in samples],float)
    gyro=np.asarray([x['rotation_rate_rad_s'] for x in samples],float)
    if up.shape!=(len(samples),3) or gyro.shape!=up.shape or not np.isfinite(up).all() or not np.isfinite(gyro).all():
        raise ValueError('Finite three-axis gravity and rotation-rate samples are required')
    norms=np.linalg.norm(up,axis=1)
    if np.any((norms<.97)|(norms>1.03)):
        raise ValueError('Gravity samples must be stationary-scale up vectors in units of g')
    left=int(np.searchsorted(times,start,side='right'))-1
    right=int(np.searchsorted(times,end,side='left'))
    chosen=times[left:right+1]
    gaps=np.diff([int(t)-start for t in chosen])/1e9
    if len(gaps) and float(gaps.max())>max_gap_s:
        raise ValueError('A sensor sampling gap overlaps the exposure')
    # Subtract exact integers before converting to seconds, preserving precision
    # even for devices with a large monotonic uptime.
    t=np.array([int(x)-start for x in chosen],float)/1e9
    duration=(end-start)/1e9
    grid=np.r_[0.,t[(t>0)&(t<duration)],duration]
    observed=np.column_stack([np.interp(grid,t,up[left:right+1,j]) for j in range(3)])
    rates=np.column_stack([np.interp(grid,t,gyro[left:right+1,j]) for j in range(3)])
    dt=np.diff(grid)
    average=unit_rows(np.sum((observed[:-1]+observed[1:])*dt[:,None]/2,axis=0)/duration)
    directions=unit_rows(observed)
    angles=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(directions,average),axis=1),directions@average))
    speed=np.linalg.norm(rates,axis=1)
    rotation=float(np.rad2deg(np.sum((speed[:-1]+speed[1:])*dt/2)))
    spread=float(angles.max())
    if spread>max_spread_deg:raise ValueError('Gravity direction changed too much during exposure; keep the phone still')
    if rotation>max_rotation_deg:raise ValueError('Gyroscope reports excessive rotation or sensor bias; check support and sensor calibration')
    for key in ('up_sensor','gravity_m_s2'):
        if key in record:
            stated=unit_rows(record[key])
            if stated.shape!=(3,):raise ValueError('Invalid declared sensor up vector')
            disagreement=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(stated,average)),np.dot(stated,average))))
            if disagreement>max_spread_deg:
                raise ValueError('Declared up vector contradicts the capture-time sample window')
    return {'up_sensor':average.tolist(),'sample_count':len(samples),'exposure_duration_s':duration,
        'maximum_sampling_gap_s':float(gaps.max()) if len(gaps) else 0.,
        'maximum_direction_spread_deg':spread,'integrated_rotation_deg':rotation,
        'status':'declared_capture_window_consistent','geographic_accuracy_m':None,
        'limitations':['Record consistency does not authenticate native sensor provenance.',
            'Clock accuracy, gravity bias, sensor-to-camera alignment and stabilization remain separate uncertainties.']}
