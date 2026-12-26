# Android and tilted photographs

The web app accepts Android JPEG/PNG originals. Tilted navigation uses the same calibrated capture-time vertical path as iPhone. The server now additionally accepts Android TYPE_GRAVITY vectors in SI units. This is backend support, not an installed Android capture application. No Android device or SDK is connected for native capture testing.

Upload the original photo and a JSON file using the interface's capture-time tilt section. Required fields are `platform` (android), `photo_sha256`, exposure `utc`, `gravity_m_s2` (three stationary TYPE_GRAVITY values), `sensor_to_camera` (3x3 independently calibrated proper rotation into the normalized photo right/down/forward frame), and `axis_alignment_source` (independent_camera_calibration). Optional measured error bounds are `orientation_error_deg`, `utc_error_s`, `camera_alignment_error_deg`. Absent bounds produce no claimed radius. The photo hash must match exactly. Sensor and exposure UTC must agree within 0.5 seconds.

The capture app must record synchronized sensor samples during the exposure. Camera2 SENSOR_TIMESTAMP, SENSOR_INFO_TIMESTAMP_SOURCE, JPEG_ORIENTATION, camera ID, crop, stabilization and sensor-to-output transformation must be accounted for. A generic model name alone cannot supply this calibration. Camera2 LENS_POSE_ROTATION can provide manufacturer geometry only when its pose reference is valid. An UNDEFINED reference contains default values and must not be presented as precision calibration.

No GPS or heading is required by the navigation solver. Arbitrary camera inclination is mathematically supported with the correct vertical, verified by a 60-degree geometry unit test. This test is not a real Android photo benchmark. Low-altitude views still require atmospheric and optical checks.

Official references

- https://developer.android.com/develop/sensors-and-location/sensors/sensors_motion
- https://developer.android.com/reference/android/hardware/camera2/CameraCharacteristics

The current server is reachable on the laptop at http://192.168.0.24:8765/ for a phone on the same Wi-Fi, subject to Windows firewall rules. A native capture application is still required to produce the synchronized calibrated gravity record. No public deployment has been made.
