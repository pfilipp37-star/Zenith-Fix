# Precision investigation and tilted capture support

## Measured results

The first iPhone image still has 25.922 km external reference error, after the previous correction from 284.454 km. No additional geographic accuracy improvement is claimed in this investigation. Its 21 matched stars have 0.014763 degree RMS, versus approximately 0.233 degrees of geographic displacement. The star-fit residual alone does not measure optical-axis or sensor alignment bias.

A catalogue-only two-parameter optical refinement was checked with withheld star correspondences. On image one withheld residual changed from 46.204 to 45.418 arcseconds, insufficient for the 2-percent acceptance criterion. On the second real image it remained 51.011 arcseconds. Neither candidate was accepted and neither changed the deployed solver. Reference GPS was not an optimizer input. Code is in `zenith/optical_refinement.py`, results in `optical_refinement_report.json`.

Reprocessing the second original iPhone image through the live server matched 23 catalogue stars. Its capture time is 2024-11-04T04:26:09.653Z. The image has no accepted gravity record. Geographic error therefore cannot be evaluated for a defensible estimate. It is not a second geolocation validation.

## Remaining unknowns

The remaining error is consistent in scale with about 0.233 degrees of combined orientation or other bias. It cannot be uniquely attributed from this image. Per-device camera-to-IMU calibration, acceleration bias and exposure synchronization, night-mode stabilization and effective projection, and independently verified UTC are missing. Neither a correction fitted to this photo's GPS nor a guessed time shift was used.

## Android and inclination

The server accepts an Android capture record containing stationary TYPE_GRAVITY in m/s², a photo hash, synchronized UTC and an independently calibrated sensor-to-normalized-photo matrix. It rejects mismatched hashes, timestamps and uncalibrated Android records. A 60-degree geometry test verifies that the same sky and vertical produce the same location when the camera frame is rotated. This is a functional mathematical test, not Android device accuracy validation.

A native Android capture application is not built or hardware-tested here. An uploaded older JPEG does not contain synchronized sensor data by implication. Horizontal placement remains the fallback when the required capture data is missing. See `ANDROID_TILTED_CAPTURE.md`.
