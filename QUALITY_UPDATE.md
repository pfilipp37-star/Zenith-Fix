# Geolocation quality update

Two real iPhone 16 Pro Max images were rechecked with original photo files and catalogue-only predictions saved before separate GPS comparison. No GPS was passed to fitting or navigation.

| Capture UTC | Stars | Tilt | Latitude | Longitude | External reference error |
|---|---:|---:|---:|---:|---:|
| 2024-11-03T02:47:39.636Z | 21 | 2.326 deg | 40.579289 | -74.432033 | 25.922 km |
| 2024-11-04T04:26:09.653Z | 23 | 54.972 deg | 40.226115 | -74.303797 | 27.431 km |

## Fixed metadata loss

The Apple reader previously discarded acceleration when its Z component was <=0.95 g, losing valid tilted-capture observations. The reader now preserves valid three-axis acceleration at all orientations. Nominal axis correction remains limited to the supported rear-camera model, non-mirrored EXIF rotations, main-camera field of view and tilts up to 75 degrees. Other camera models are not assigned this mapping. The existing calibrated sidecar path can handle arbitrary camera inclination.

## What remains unresolved

The first photo's error has not improved below 25.922 km in this update. Leave-one-star-out stability is 0.002137 degrees (about 238 m), and the second photo has 0.009883 degrees (about 1.10 km). These measure star-fit sensitivity only, not calibration bias or total geographic accuracy. Sensitivity to time is approximately 0.353 km per second at these latitudes. True clock error is not known and no arbitrary time offset was applied.

Individual sensor-to-camera alignment, acceleration bias, image stabilization/cropping and exposure synchronization remain unmeasured. No unique cause of the residual error has been established. Conditional map radii remain assumptions, not validated confidence bounds.

## Calibration without known site coordinates

`calibrate_sky_series.py` estimates a small alignment rotation and an unknown common vertical from at least six independent pointings at one fixed site with unchanged camera configuration. It rejects duplicate images, mixed sessions, mixed camera configurations, degenerate geometry and a fitted correction at its bounds. GPS coordinates are not inputs. It has passed an algebraic recovery test but has not been validated on a real capture series. Its output is not deployed automatically. Collect diverse roll and tilt angles with synchronized gravity, UTC and catalogue attitudes; reserve separate photographs for validation.

## Verification

25 focused tests passed and one missing external fixture was skipped. Real-photo predictions and separate external evaluations are in `two_real_predictions.json` and `two_real_external_evaluation.json`. The detector weights were not changed. Android angle extraction and SI gravity support are covered separately; no hardware Android accuracy test has been completed.
