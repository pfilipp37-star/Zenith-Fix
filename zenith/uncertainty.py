"""Geographic error budget assembled from measured components.

A small star-fit residual does not imply a small coordinate error. The
position error is dominated by the terms below; each must be a measured
quantity of the capture, never a decorative constant:

  component                     effect
  ------------------------      ---------------------------------
  vertical direction error      about 111.2 km per degree
  camera/sensor alignment       about 111.2 km per degree
  star-binding attitude         3 × angular RMS of accepted stars
  capture-time error            about 0.46 km/s × cos(latitude)
  optical model axis spread     about 111.2 km per degree
  gravity sample scatter        about 111.2 km per degree

If a required component was not measured, the budget says so explicitly
instead of drawing a reassuring circle.
"""
import math

KM_PER_DEG = 111.195
EARTH_RADIUS_M = 6371000.0
EARTH_ROTATION_RAD_S = 7.292115e-5

# Components that must be measured before any radius may be reported.
REQUIRED = ('vertical_direction_deg', 'camera_alignment_deg', 'star_binding_deg', 'capture_time_s')
# Optional components that enlarge the budget when they were measured.
OPTIONAL = ('optics_axis_spread_deg', 'gravity_direction_spread_deg', 'exposure_stabilization_deg')


def _angular_to_meters(degrees):
    return KM_PER_DEG * 1000.0 * float(degrees)


def _time_to_meters(seconds, latitude_deg):
    return EARTH_RADIUS_M * EARTH_ROTATION_RAD_S * abs(math.cos(math.radians(latitude_deg))) * float(seconds)


def error_budget(*, latitude_deg, vertical_direction_deg=None, camera_alignment_deg=None,
                 angular_rms_deg=None, capture_time_s=None, optics_axis_spread_deg=None,
                 gravity_direction_spread_deg=None, exposure_stabilization_deg=None):
    """Assemble the geographic error budget from measured inputs.

    Angular terms add linearly (a conservative envelope, matching the
    navigation solver); the time term adds after them. The result contains
    the per-component contributions in metres, the combined radius and a list
    of components that were not measured. total_radius_m stays None whenever
    any required component is missing.
    """
    measured = {
        'vertical_direction_deg': vertical_direction_deg,
        'camera_alignment_deg': camera_alignment_deg,
        'star_binding_deg': None if angular_rms_deg is None else 3.0 * float(angular_rms_deg),
        'capture_time_s': capture_time_s,
        'optics_axis_spread_deg': optics_axis_spread_deg,
        'gravity_direction_spread_deg': gravity_direction_spread_deg,
        'exposure_stabilization_deg': exposure_stabilization_deg,
    }
    missing = [name for name, value in measured.items() if value is None]
    components = []
    total = 0.0
    for name in REQUIRED + OPTIONAL:
        value = measured[name]
        if value is None:
            continue
        value = float(value)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f'Component {name} must be a non-negative finite number')
        meters = _time_to_meters(value, latitude_deg) if name == 'capture_time_s' else _angular_to_meters(value)
        components.append({'component': name, 'measured_value': value, 'contribution_m': meters})
        total += meters
    complete = all(measured[name] is not None for name in REQUIRED)
    return {
        'schema': 'zenith-fix-error-budget/1',
        'latitude_deg': float(latitude_deg),
        'components': components,
        'total_radius_m': total if complete else None,
        'radius_kind': 'measured_component_envelope' if complete else 'incomplete_not_reported',
        'missing_components': missing,
        'required_components': list(REQUIRED),
        'notes': [
            'Angular terms add linearly as a conservative envelope.',
            'A small star-fit residual alone does not imply a small coordinate error.',
            'Unmeasured components are listed rather than assumed to be zero.',
        ],
    }


def clock_sensitivity_km_per_second(latitude_deg):
    """Geographic km per second of capture-time error at this latitude."""
    return EARTH_RADIUS_M * EARTH_ROTATION_RAD_S * abs(math.cos(math.radians(latitude_deg))) / 1000.0


def tilt_sensitivity_km_per_degree():
    """Geographic km per degree of vertical-direction error."""
    return KM_PER_DEG
