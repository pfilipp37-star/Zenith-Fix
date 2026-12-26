# Zenith Fix — demonstration guide

## Start

Run `START_ZENITH_FIX.cmd`. On this laptop it reuses the existing Python
environment. Open http://127.0.0.1:8765/ . On another Windows machine with Python
3.11, run `SETUP_ZENITH_FIX.cmd` first. Clean-machine setup has not been separately
validated. The application and every published quality-report page use English.

## Evaluate a judge's own photograph

1. Use the original HEIC/HEIF/JPEG/PNG, preserving capture date and time zone.
2. Use the rear 1x camera, a stable support and clear sky. Avoid digital zoom,
   crops, edited copies, panoramas and long star trails.
3. If no calibrated capture-time gravity record exists, carefully level the
   phone screen-down with the rear camera up. A camera bump can tilt the lens;
   use a support and check the level. This remains an approximate orientation.
4. Confirm the capture time, including UTC/time zone. A wrong time can produce
   a wrong longitude even when the stars are correctly identified.
5. Select the original and choose `Analyze the stars`. No GPS permission is
   requested and photo GPS coordinates are not inputs to the solver.
6. If stars are identified but orientation evidence is missing, the app must
   report sky identification without an unsupported Earth location.

Known capture-time iPhone 16 Pro Max acceleration can provide nominal axis
orientation. This is not a measured per-device optical/IMU calibration. Other
phones need a separately calibrated capture record or the manually levelled
zenith assumption. Missing gravity cannot be recovered from EXIF by implication.

## Recognition and adaptive optics

The frozen own StarNet proposes sources. A blind catalogue solution is required
before full-image optical refinement is attempted. Refinement is camera-model
independent for supported image/projection dimensions, and is accepted only
after withheld-star and axis-stability checks. Narrow lenses use larger native
image regions rather than an incorrectly small sky crop. Originals are not resized.

This improves recognition coverage; it does not establish accurate location on
every camera. Unsupported wide/fisheye geometry or unstable optical refinement
preserves the verified seed rather than forcing a correction.

## Evidence

The two previously inspected iPhone regression examples currently have errors
of 25.96 km and 19.005 km against original EXIF GPS. Against the previous
published version (25.92 and 21.34 km), the first is 39 m worse and the second
is 2.34 km better. See GEOMETRY_AUDIT.md. These are not a new independent estimate
of generalization. See `/assets/maximum_precision.html`.

The separate Android-camera recognition evaluation is at
`/assets/camera_benchmark.html`. No geographic error is reported when independent
capture-time gravity is unavailable. Catalogue-match counts are not complete
manual truth, detector recall or a false-positive-rate measurement.

The displayed radius is conditional on assumed input errors, not a validated
confidence interval. This prototype is not validated for safety navigation.

## Local processing and map

Star recognition and location calculations run locally. Detailed OpenStreetMap
tiles require internet; tile servers see the displayed map area, not your photo.
An offline country-outline fallback is included. Original photographs and model
weights remain unchanged. Published sample photo authorship and source links are
preserved; photo rights are separate from the software licence.
