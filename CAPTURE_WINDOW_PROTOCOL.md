# Native capture-time sensor record

The application can now validate a time window covering an exposure instead
of relying only on a user-supplied stationary flag. This is a functional input
protocol and consistency check, **not an implemented native phone recorder or
evidence of better geographic accuracy**. Real synchronized phone recordings
are still required to validate the acceptance policy on hardware.

## Required record fields

Retain the existing `photo_sha256`, `utc`, `sensor_to_camera`, `stationary: true`
and `axis_alignment_source: independent_camera_calibration` fields. The matrix
must be a proper rotation from a documented right-handed sensor frame to the
normalized photo's right/down/forward frame. A model name alone does not supply
this independent calibration.

For window-based checking, additionally provide:

| Field | Requirement |
|---|---|
| `clock_relationship` | `shared_monotonic_verified`; the native recorder must establish this relationship |
| `utc_reference` | `exposure_midpoint`; UTC must map to the actual exposure midpoint |
| `sensor_coordinate_convention` | `right_handed_sensor_up` |
| `exposure_start_ns`, `exposure_end_ns` | Native shared-clock timestamps, integer nanoseconds or decimal strings |
| `gravity_samples` | 8–20000 timestamped samples covering both exposure endpoints |
| Each sample's `t_ns` | Strictly increasing native shared-clock timestamp |
| Each sample's `up_sensor` | Three finite up-vector components in units of g; nominal length 1 |
| Each sample's `rotation_rate_rad_s` | Three finite gyro components in radians/second |

Decimal timestamp strings preserve exact integers through JavaScript JSON
parsing. Sensor-specific gravity signs must be converted explicitly by the
native client; the server does not guess whether a platform's vector means
up, down or acceleration including motion. Do not copy Apple MakerNote axes
directly into this right-handed protocol without the appropriate mapping.

The default engineering acceptance policy checks exposures up to 120 seconds,
sampling gaps no larger than 100 ms, gravity-direction spread no larger than
0.1 degrees, and integrated reported gyro rotation no larger than 0.05 degrees.
These are conservative **policy limits, not validated measurement-error bounds**.
Gyro bias can cause rejection even on a stationary phone and needs independent
device evaluation. A computational stack needs its own constituent-exposure
and effective-time treatment; it must not be presented as one measured exposure.

## What is checked

The original photo must match the record's SHA-256. Sensor samples must bracket
the entire exposure, have ordered timestamps, valid vectors and no excessive
sampling gaps. Gravity is averaged with time weights over the exposure only,
including interpolation at its endpoints. Gyro checks detect rotation around
the vertical that a constant gravity direction alone cannot reveal.

A record must not contradict its own separately supplied `up_sensor` or
Android `gravity_m_s2` direction. Invalid records are rejected before a new
analysis clears the previous result. A consistent record still does not prove
hardware authenticity, accurate UTC, correct calibration, absence of linear
acceleration, or optical stability. No geographic accuracy radius is created
from these checks.

## Application behavior

Upload the original photo first, then its paired JSON sensor record. When a
matching window record explicitly supplies midpoint UTC, the English interface
imports that time and preserves its fractional seconds. The backend checks the
record before queuing analysis. Results distinguish a consistent declared sensor
window from a legacy single-sample attestation.

Legacy records remain compatible and are labelled as single-sample attestations.
GPS is neither requested nor needed. The input protocol does not authorize or
establish reference-site fitting. Clock and camera timestamps from different
devices or clock domains must not be declared shared without synchronization.

## Native recorder still needed

The missing component is a real phone recorder that captures an original photo,
camera exposure timestamps and synchronized gravity/gyro samples, while keeping
one documented camera/processing mode. A browser reading captured before opening
the system camera is insufficient: recording can pause while the camera UI is
open. This patch does not claim that such a recorder has been built or tested.

Tests use algebraic vectors and declared timestamps to verify rejection and
interoperability. They are not real astronomical photographs or location trials.
