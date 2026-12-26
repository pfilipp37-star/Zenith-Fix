# Precision investigation and tilted capture support

## Measured results

The first iPhone image still has 25.922 km external reference error, after the previous correction from 284.454 km. No additional geographic accuracy improvement is claimed in this investigation. Its 21 matched stars have 0.014763 degree RMS, versus approximately 0.233 degrees of geographic displacement. The star-fit residual alone does not measure optical-axis or sensor alignment bias.

A catalogue-only two-parameter optical refinement was checked with withheld star correspondences. On image one withheld residual changed from 46.204 to 45.418 arcseconds, insufficient for the 2-percent acceptance criterion. On the second real image it remained 51.011 arcseconds. Neither candidate was accepted and neither changed the deployed solver. Reference GPS was not an optimizer input. Code is in `zenith/optical_refinement.py`, results in `optical_refinement_report.json`.

Reprocessing the second original iPhone image through the live server matched 23 catalogue stars. Its capture time is 2024-11-04T04:26:09.653Z. A later parser correction preserved its valid Apple acceleration vector despite its 54.97-degree tilt. With the documented nominal sensor axes, its estimate is 40.22611466, -74.30379739, with 27.431 km error against original EXIF GPS. This is a second real-image evaluation of an approximate, uncalibrated estimate; it is not validation of device-specific calibration or of another camera model.

## Follow-up investigation of the remaining 27 km

See `release/PRECISION_INVESTIGATION.json` and the local `/assets/precision_audit.html` report. Sensor-bias sphere fitting on ten other real captures was unstable under leave-one-out checks. A free optical principal-point fit was unstable under withheld-star checks: external errors were 46.258 km and 15.000 km on the two images. Fixed-centre float64 fitting yielded 26.063 km and 27.403 km. ERFA refraction scenarios yielded 25.951–25.965 km and 26.498–26.760 km, with unmeasured weather inputs. None was deployed. All candidate predictions were saved before reference-coordinate evaluation. Working weights and the production solver remain unchanged.

Leaving out one catalogue match at a time changes the inferred vertical by at most about 0.238 km and 1.099 km respectively. This tests fit stability only and cannot bound common optical/sensor systematic error. Neither a unique cause of the residual error nor a stable additional improvement is established. The existing GPS-free series calibrator requires at least six suitably varied camera pointings from one fixed site, with synchronized gravity and consistent camera settings; only two main-camera frames in the available series have reliable catalogue solutions so far.

## Remaining unknowns

The remaining error is consistent in scale with about 0.233 degrees of combined orientation or other bias. It cannot be uniquely attributed from this image. Per-device camera-to-IMU calibration, acceleration bias and exposure synchronization, night-mode stabilization and effective projection, and independently verified UTC are missing. Neither a correction fitted to this photo's GPS nor a guessed time shift was used.

## Android and inclination

The server accepts an Android capture record containing stationary TYPE_GRAVITY in m/s², a photo hash, synchronized UTC and an independently calibrated sensor-to-normalized-photo matrix. It rejects mismatched hashes, timestamps and uncalibrated Android records. A 60-degree geometry test verifies that the same sky and vertical produce the same location when the camera frame is rotated. This is a functional mathematical test, not Android device accuracy validation.

A native Android capture application is not built or hardware-tested here. An uploaded older JPEG does not contain synchronized sensor data by implication. Horizontal placement remains the fallback when the required capture data is missing. See `ANDROID_TILTED_CAPTURE.md`.
