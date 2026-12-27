"""Capture-time sensor evidence: schema, validation and gravity quality.

The main missing element for accurate GPS-free geolocation is a trustworthy
record of where the local vertical was, in camera coordinates, at the moment
of exposure. This module defines the client-side evidence record and derives
a gravity estimate from measured samples only.

Rules enforced here:
  * a single last-known accelerometer reading is never accepted — samples must
    bracket the exposure window;
  * stationarity is decided from the measured spread of the samples, not from
    a client checkbox; a normal mean magnitude alone proves nothing because
    hand movement can hide inside a 1 g vector;
  * the angular error bound is derived from the measured direction scatter,
    never invented as a constant;
  * the sensor-to-camera transform must come from an independent calibration
    of this physical phone and camera.
"""
import math
from datetime import datetime, timezone

import numpy as np

from .navigation import parse_utc, unit_rows

SCHEMA = 'zenith-fix-capture-evidence/1'
EVIDENCE_SCHEMA_PREFIX = 'zenith-fix-capture-evidence/'

# Measured-scatter thresholds. A stationary phone on a surface shows a
# direction scatter of a few tenths of a degree; anything clearly larger is
# hand movement and must not be presented as a measured vertical.
MAX_DIRECTION_SPREAD_DEG = 0.75
MAX_NORM_SPREAD_MS2 = 0.12
MIN_SAMPLES = 5
GRAVITY_MS2_RANGE = (9.5, 10.2)


class EvidenceError(ValueError):
    """The evidence record cannot support a calibrated vertical."""


def _require(condition, message):
    if not condition:
        raise EvidenceError(message)


def _parse_utc(value, field):
    try:
        return parse_utc(value)
    except (ValueError, TypeError, OverflowError) as error:
        raise EvidenceError(f'{field} must be a UTC ISO-8601 timestamp: {error}') from error


def _samples(record):
    sensors = record.get('sensors')
    _require(isinstance(sensors, dict), 'A sensors object with capture-time samples is required')
    samples = sensors.get('samples')
    _require(isinstance(samples, list) and len(samples) >= MIN_SAMPLES,
             f'At least {MIN_SAMPLES} capture-time gravity samples are required')
    return sensors, samples


def _exposure_window(record, utc):
    """Exposure start/end (POSIX seconds) from the record, else a point window at utc."""
    exposure = record.get('exposure') or {}
    start = exposure.get('start_utc')
    duration = exposure.get('duration_s')
    if start is not None:
        start_dt = _parse_utc(start, 'exposure.start_utc')
        _require(duration is None or (isinstance(duration, (int, float))
                 and math.isfinite(duration) and 0 <= duration <= 120),
                 'exposure.duration_s must be a duration in seconds')
        end = start_dt.timestamp() + (float(duration) if duration else 0.0)
        return start_dt.timestamp(), end
    instant = utc.timestamp()
    return instant, instant


def analyze_gravity(record, *, utc, photo_sha256=None):
    """Analyse capture-time samples; return a measured up vector and quality.

    The result contains only measured quantities: the mean gravity direction,
    the scatter of the samples around it, and whether the samples actually
    cover the exposure window. Stationarity is concluded from the data.
    """
    _require(isinstance(record, dict), 'Capture evidence must be a JSON object')
    schema = str(record.get('schema', ''))
    _require(schema == SCHEMA, f'Capture evidence schema must be {SCHEMA}')
    if photo_sha256 is not None:
        _require(record.get('photo_sha256') == photo_sha256,
                 'Capture evidence must identify the original photo by SHA-256')
    capture = _parse_utc(record.get('utc'), 'utc')
    _require(abs((capture - parse_utc(utc)).total_seconds()) <= 1.0,
             'Capture evidence UTC must match the photograph capture time within 1 second')
    start, end = _exposure_window(record, capture)
    _require(end >= start, 'Exposure window is invalid')

    sensors, samples = _samples(record)
    times = []
    vectors = []
    for index, sample in enumerate(samples):
        _require(isinstance(sample, dict), f'Sample {index} must be an object')
        time = _parse_utc(sample.get('t_utc'), f'sample {index} t_utc')
        vector = sample.get('gravity_m_s2', sample.get('accelerometer_m_s2'))
        _require(vector is not None, f'Sample {index} must carry gravity_m_s2 (or accelerometer_m_s2)')
        a = np.asarray(vector, float)
        _require(a.shape == (3,) and np.isfinite(a).all(), f'Sample {index} must be a finite 3-vector')
        times.append(time.timestamp())
        vectors.append(a)
    times = np.asarray(times, float)
    vectors = np.asarray(vectors, float)
    _require(bool(np.all(np.diff(times) >= 0)), 'Sample timestamps must be monotonic')

    span = (times[-1] - times[0]) if len(times) > 1 else 0.0
    _require(span > 0, 'Samples must cover a time interval, not a single instant')
    # Samples must bracket the exposure: at least one at or before the start
    # and one at or after the end, within a small scheduling tolerance.
    tolerance = 0.25
    covered = bool(times[0] <= start + tolerance and times[-1] >= end - tolerance)
    _require(covered, 'Gravity samples must bracket the exposure window '
                     '(record before, during and after the shot)')

    # Use the samples inside the exposure window plus a 0.3 s guard on each
    # side; these are the ones that describe the photographed moment.
    inside = (times >= start - 0.3) & (times <= end + 0.3)
    if inside.sum() >= MIN_SAMPLES:
        used = inside
    else:
        # Short-exposure phones may log fewer samples during the exposure
        # itself; the closest surrounding samples may be used only if they are
        # tightly bracketing (within 0.5 s of the window).
        near = (times >= start - 0.5) & (times <= end + 0.5)
        _require(near.sum() >= MIN_SAMPLES,
                 'Not enough gravity samples near the exposure window')
        used = near
    times_used = times[used]
    g_used = vectors[used]

    norms = np.linalg.norm(g_used, axis=1)
    magnitude = float(np.mean(norms))
    _require(GRAVITY_MS2_RANGE[0] <= magnitude <= GRAVITY_MS2_RANGE[1],
            f'Mean gravity magnitude {magnitude:.2f} m/s² is outside a stationary range')
    norm_spread = float(np.std(norms))
    _require(norm_spread <= MAX_NORM_SPREAD_MS2,
             f'Gravity magnitude varies by {norm_spread:.3f} m/s² during capture; the phone was moving')

    mean_vector = g_used.mean(axis=0)
    mean_norm = np.linalg.norm(mean_vector)
    _require(mean_norm > 1e-9, 'Gravity samples cancel out; no vertical is measurable')
    up = mean_vector / mean_norm
    # Angular scatter of every used sample around the mean direction.
    cosines = np.clip(g_used @ up / np.maximum(norms, 1e-12), -1.0, 1.0)
    angles = np.rad2deg(np.arccos(cosines))
    direction_spread_deg = float(np.max(angles))
    _require(direction_spread_deg <= MAX_DIRECTION_SPREAD_DEG,
             f'Gravity direction varies by {direction_spread_deg:.2f}° during capture; '
             'the phone was not stationary')

    # Normalised per-sample residuals expose any hand acceleration hiding in a
    # plausible mean magnitude. This is the separation of the vertical
    # measurement from ordinary phone acceleration.
    residual_norms = np.linalg.norm(g_used - mean_vector, axis=1)
    residual_std = float(np.sqrt(np.mean(residual_norms ** 2)))

    # Measured angular bound: the observed max deviation is the only honest
    # per-capture orientation bound this record can claim.
    measured_bound_deg = direction_spread_deg + math.degrees(1.0 / magnitude)  # quantisation floor
    return {
        'up_sensor': up.tolist(),
        'gravity_magnitude_ms2': magnitude,
        'norm_spread_ms2': norm_spread,
        'direction_spread_deg': direction_spread_deg,
        'residual_std_ms2': residual_std,
        'samples_total': int(len(times)),
        'samples_used': int(used.sum()),
        'sample_span_s': float(span),
        'exposure_covered': covered,
        'exposure_start_utc': datetime.fromtimestamp(start, timezone.utc).isoformat(),
        'exposure_end_utc': datetime.fromtimestamp(end, timezone.utc).isoformat(),
        'stationary': True,
        'stationarity_basis': 'measured_direction_and_magnitude_spread',
        'measured_orientation_error_deg': float(measured_bound_deg),
    }


def validate_alignment(record):
    """The sensor-to-camera transform must be an independent calibration."""
    _require(record.get('axis_alignment_source') == 'independent_camera_calibration',
             'An independently calibrated sensor-to-photo transform is required')
    matrix = np.asarray(record.get('sensor_to_camera'), float)
    _require(matrix.shape == (3, 3) and np.isfinite(matrix).all()
             and np.allclose(matrix.T @ matrix, np.eye(3), atol=1e-5)
             and np.isclose(np.linalg.det(matrix), 1.0, atol=1e-5),
             'sensor_to_camera must be a proper rotation matrix from calibration')
    alignment_error = record.get('camera_alignment_error_deg')
    _require(alignment_error is None or (isinstance(alignment_error, (int, float))
             and math.isfinite(alignment_error) and alignment_error >= 0),
             'camera_alignment_error_deg must be a non-negative number')
    return matrix, None if alignment_error is None else float(alignment_error)


def calibrated_up_from_evidence(record, *, utc, photo_sha256=None):
    """Full measured vertical in normalised image right/down/forward axes.

    Returns (up_camera, orientation_error_deg, alignment_error_deg, quality).
    Errors are measured quantities; None means the component was not measured.
    """
    gravity = analyze_gravity(record, utc=utc, photo_sha256=photo_sha256)
    matrix, alignment_error = validate_alignment(record)
    up_camera = unit_rows(matrix @ np.asarray(gravity['up_sensor'], float))
    utc_error = record.get('utc_uncertainty_s')
    _require(utc_error is None or (isinstance(utc_error, (int, float))
             and math.isfinite(utc_error) and utc_error >= 0),
             'utc_uncertainty_s must be a non-negative number of seconds')
    gravity['up_camera'] = up_camera.tolist()
    gravity['sensor_to_camera'] = matrix.tolist()
    gravity['utc_uncertainty_s'] = None if utc_error is None else float(utc_error)
    gravity['camera_alignment_error_deg'] = alignment_error
    gravity['orientation_error_deg'] = gravity['measured_orientation_error_deg']
    return gravity


def looks_like_evidence(record):
    """True when the record follows the capture-evidence schema."""
    return isinstance(record, dict) and str(record.get('schema', '')).startswith(EVIDENCE_SCHEMA_PREFIX)
