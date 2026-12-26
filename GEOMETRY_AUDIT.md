# Geometry audit and real-dependency validation

This integrates and checks the supplied geometry patch against base commit
`9f23a9d`. The project remains an experimental GPS-free navigation prototype.
No device-specific lens/IMU calibration or independent location accuracy is claimed.

## Measured end-to-end result

Both original published iPhone photographs were uploaded again through the local
site. The real StarNet detector, Tetra3, full-field optical gate and Astropy ran.
Predictions were saved before opening EXIF location as an evaluation reference.
The developer had already inspected these photographs and references, so this
is a **known-photo regression**, not a blind test. EXIF location is not surveyed truth.

| Control photograph | Previous published error | Current error | Change | Catalogue associations |
|---|---:|---:|---:|---:|
| Near zenith | 25.92171 km | 25.96082 km | 0.03911 km worse | 21 |
| Tilted approximately 55 degrees | 21.34138 km | 19.00500 km | 2.33639 km better | 408, from 23 blind-seed matches |

The 408 associations are catalogue-guided PSF measurements, not 408 independent
blind matches. Full-field refinement is rejected for the near-zenith frame and
accepted for the tilted frame. No detector weights were changed.

Detailed evidence: `release/GEOMETRY_AUDIT_LIVE_CHECK.json` and
`release/GEOMETRY_AUDIT_FROZEN_PREDICTIONS.json`. Reference coordinates are used
only by evaluation scripts, never as solver inputs.

## Changes

- Preserve HEIF decoder `original_orientation` after the decoder resets EXIF
  orientation to 1. Reject a nominal Apple sensor mapping when pixel dimensions
  contradict the claimed sensor rotation, rather than guessing.
- Remove nominal optical refraction along the independently supplied camera
  vertical, using Bennett apparent-elevation refraction. The application assumes
  1010 hPa and 10 C; it does not measure weather or fetch location/weather data.
  The low-elevation rule still withholds an unvalidated geographic error radius.
- Reject optical refinements with distortion coefficients on their limits,
  including unstable withheld-star folds.
- Report sensitivity to the fixed/free lens-centre assumption in the JSON and
  English UI. Optical-axis disagreement is about 23 km and 52 km on the two
  controls. This statistic is neither measured geographic error nor an accuracy bound.
- Give only the first primary catalogue attempt a 12-second solve budget.
  In a measured diagnostic on identical 80 centroids, the old 3-second deadline
  missed a valid 21-star solution that took 3.86 seconds with the larger budget.
  Other solve budgets, probability thresholds and matching thresholds are retained.
- Make the GPS counterfactual test solve both variants afresh, removing its
  dependency on an absent historical job directory.

## Validation scope

Actual laptop dependencies: Astropy 8.0.3, PyTorch 2.8.0+cu128, SciPy 1.17.1,
pillow-heif 1.9.0 and pytest 9.2.0. The selected geometry, capture-evidence,
refraction, full-field, Apple-axis and HEIF tests passed: **44 passed, no skips**.
This is the selected regression suite, not a claim that every repository test ran.

Three different real local HEIC files confirmed preservation of orientation 3
and decoded dimensions, without modifying originals. Those private photographs
are not added to training or published. Portrait orientation 6/8 is covered by
algebraic/decoder-simulation tests, not by a real portrait capture in this check.
See `release/HEIF_ORIENTATION_REAL_CHECK.json`.

The saved-seed replay also ran with actual Astropy and actual original pixels.
It reproduces approximately 25.96 and 19.01 km after refraction. It does not
rerun neural identification; the separate live application check above does.
The old audit's stand-in astronomy transform is not used in this validation.

## Reproduce

After installing the navigation requirements and restoring the Tetra3 database:

```powershell
python -m pytest -q tests/test_geometry_audit.py tests/test_heif_orientation.py tests/test_full_field.py tests/test_apple_axes.py tests/test_robust_rotation_ransac.py tests/test_geolocation_benchmark.py tests/test_tilted_capture.py tests/test_capture_evidence.py tests/test_refraction_safety.py tests/test_series_calibration.py
python replay_geometry_ablation.py
python navigation_app.py --host 127.0.0.1 --port 8765
# In a second terminal; this uploads both existing control originals afresh:
python validate_geometry_live.py --base-url http://127.0.0.1:8765
python prove_gps_independence.py --base-url http://127.0.0.1:8765
```

`geometry_ablation/` is ignored as generated output. `investigate_lens_model_ambiguity.py`
is a research comparison of standard projection models, restricted to these two
4032x3024 controls. It does not change production optics or choose parameters
against reference GPS. Its output is a sensitivity experiment, not calibration.

## Remaining uncertainty and experimental capture pair

Stars identify camera attitude, not the position of an unknown vertical inside
the camera's image coordinates. UTC and an independent camera vertical remain
necessary. Lens centre, camera-to-IMU alignment, accelerometer bias, stabilization
and the effective exposure time can dominate the location error. Two control
photographs cannot establish a reusable device calibration or general accuracy.

`python combine_flip_pair.py first/solution.json second/solution.json` implements
an **experimental** same-site, same-tilt half-turn mean. Ideal vector tests show
first-order cancellation of a body-fixed error. No real opposed capture pair has
validated it. The CLI reports no accuracy radius; half the disagreement is not
proof of an error removed. Same stationary site and a rigid turn must be ensured
independently. The normal single-photo interface does not silently use this method.

The historical 27.43 to 21.34 km change must not be presented as demonstrated
general accuracy improvement. The current two-photo numbers likewise do not
justify promises about a judge's unseen phone photograph.

## Lens-model ambiguity reproduced with actual Astropy

The supplied sensitivity investigation was executed on the original pixels.
The largest separation between model predictions is 37.29 km near zenith and
32.26 km on the tilted frame. A radial-three-term free-centre fit gives about
10.63 km on the tilted control but 43.63 km on the near-zenith control. It is
**not deployed**. This demonstrates why choosing a correction using one known
GPS answer would be misleading. See `release/LENS_MODEL_AMBIGUITY_REAL_CHECK.json`.
