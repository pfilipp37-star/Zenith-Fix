# Real-photo calibration attempt

No additional location-accuracy improvement was established. Failed candidate
profiles are saved for inspection and remain disabled in the navigation app.

## Acquisition and separation

Three John Velasco / Future galleries provided 33 full-original links, 27 unique
files by SHA-256, including 12 unique iPhone 16 Pro Max images. These are local
research copies; no open licence or redistribution rights are asserted. Two
control-image hashes were excluded from all calibration fits. Other phone models
and non-camera/possibly enhanced article illustrations are not calibration inputs.

Only two remaining images are 1x main-camera captures with gravity metadata.
Rectifying the *centroid coordinates*, without resampling originals, allowed
catalogue matching in off-centre regions that the former central search missed.
Their full-image optical fit used 43 and 21 accepted star correspondences.

Four further independently exposed images use the same physical 6.765 mm main
lens with digital zoom. They provided 14, 14, 9 and 15 catalogue correspondences.
They are a separate experimental projection configuration, not additional 1x
captures. A fixed yard and the same camera unit are assumptions supported by the
author and article context, not independently verified serial/survey evidence.

## GPS-free calculations and rejection

The optical fit uses native star pixels, Hipparcos directions and UTC. The
alignment fit uses catalogue-derived ITRS attitudes and Apple acceleration axes.
The unknown common vertical is fitted without any reference-site coordinate.
The production GPS parser is not involved. Candidate predictions are saved
before the external evaluation script reads original EXIF GPS.

The two-image optical fit reduced withheld-star RMS from 131.761 to 104.055
arcseconds, but failed the predeclared 0.05 degree axis-stability check (0.05663).
The six-exposure alignment fit had 0.896083 degree RMS scatter, failing the
0.1 degree engineering acceptance limit. The calibrator now raises a
CalibrationQualityError for an inconsistent series; a well-conditioned Jacobian
alone is insufficient to export usable calibration. Three geometry tests pass,
including rejection of an observable but inconsistent series. These tests are
functional mathematical checks, not synthetic photographs or field accuracy.

## External evaluation on excluded control photos

| Photo | Working estimate error | Failed optical candidate | Failed alignment candidate |
|---|---:|---:|---:|
| M31, 21 catalogue stars | 25.922 km | 61.418 km | 92.995 km |
| Orion, 23 catalogue stars | 27.431 km | 11.914 km | 65.896 km |

Reference coordinates come from each original's EXIF, not an independent survey.
The successful-looking change on one image does not establish a general
improvement. Neither candidate is enabled. Both controls come from the same
phone model and author; this is not cross-device validation.

## Artifacts and reproduction

- `capture_series/search_20261226/manifest.csv`: all acquired original links.
- `capture_series/search_20261226/calibration_manifest.csv`: the six fitted
  exposures, source, SHA-256, UTC, acceleration, camera configuration and rejection.
- `capture_series/sliding/*.json`: original-pixel catalogue associations.
- `capture_series/real_series_optics_predictions.json`: optical fit and folds.
- `capture_series/real_series_alignment_predictions.json`: rejected alignment,
  residuals and frozen control predictions; not a usable capture record.
- `release/REAL_SERIES_CALIBRATION_CHECK.json`: external evaluation.
- `/assets/real_series_calibration.html`: visible local comparison and originals.

From the project directory, use the existing Python environment to run
`search_calibration_series.py`, then `probe_sliding_sky.py` for original 00 and 08
with labels `00_rectified` and `08_rectified` and the `--rectify` option,
`probe_zoom_sky_series.py`, `calibrate_real_sky_optics.py`,
`calibrate_discovered_series.py`, and finally `evaluate_series_calibration.py`.
Existing local originals are retained. The acquisition manifest preserves their
published full-original URLs for restoration.

Further calibration needs a consistent same-device 1x series, diverse tilt and
roll, and capture-synchronized gravity/UTC, followed by separate held-out captures.
GPS is not required for fitting. A different physical camera's calibration is
not a verified substitute for the device that produced these controls.
