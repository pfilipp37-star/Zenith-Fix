# Adaptive full-image optical refinement

Current geometry follow-up: [GEOMETRY_AUDIT.md](GEOMETRY_AUDIT.md). The historical experiments below precede the refraction correction. Current known-photo errors are 25.96 and 19.00 km; this is not independent accuracy evidence.

The current local app first obtains a verified blind catalogue solution using
the unchanged own StarNet weights. For supported iPhone 16 Pro Max main-camera
images, it then attempts a catalogue-guided refinement over the original native
image, with overlapping 1024-pixel regions. No resize or GPS read is performed.

Native source centroids are matched uniquely to epoch-corrected Hipparcos rays.
An observed-to-ideal radial polynomial and square-pixel focal length are fitted.
Star centres are refined with elliptical Gaussian profiles and local background
planes. Weak, elongated or poorly centred profiles are rejected. Camera attitude
and principal point are checked on five withheld-star subsets. Refinement must
improve their RMS by at least 5%, have axis variation below 0.03 degrees, cover
both image dimensions and stay clear of principal-point bounds. Otherwise the
original blind solution is retained. The selection criteria use no geographic
reference and no image-specific hardcoded coordinates or hashes.

The six-exposure joint accelerometer-bias/axis experiment failed internal checks:
0.831 degree series RMS, 2.728 degree maximum leave-one-exposure-out error and a
bias at its bound. It is not deployed.

## Measured local regression results

Fresh uploads of both unchanged originals were processed through the restarted
server. Predictions were saved before the external evaluator opened EXIF GPS.

| Previously inspected real photo | Previous error | Current error | Optical decision |
|---|---:|---:|---|
| Near zenith | 25.921708 km | 25.921708 km | Rejected; preserve seed |
| Tilted about 55 degrees | 27.430970 km | 21.341384 km | Accepted |

The tilted example's withheld-star RMS changed from approximately 93.98 to
72.50 arcseconds, with maximum axis variation below 0.03 degrees. Its 23 blind
matches expanded to 408 catalogue-guided profile associations. This is not a
measurement of neural detector recall, complete manual star truth, or zero false
positives. The near-zenith example retains 21 blind matches unchanged.

Geographic improvement on the tilted example is 6.089586 km, or 22.2%. This
does not establish generalization to other cameras, a minimum achievable error,
or a validated geographic confidence interval. Reference EXIF GPS is not an
independent survey. Sensor-to-optical alignment, stabilized night-mode projection
and timing remain approximate. No improvement on the first image is claimed.

## Reproducibility

- `zenith/full_field.py`: production refinement and acceptance gate.
- `tests/test_full_field.py`: ray-convention and acceptance/rejection checks.
- `check_adaptive_optics_offline.py`: replay the production gate on saved seeds.
- `check_adaptive_optics_live.py`: fresh live uploads and separate reference check.
- `release/ADAPTIVE_OPTICS_FROZEN_PREDICTIONS.json`: saved predictions.
- `release/ADAPTIVE_OPTICS_LIVE_CHECK.json`: external evaluation and photo hashes.
- `/assets/maximum_precision.html`: comparison and links to current map results.

Original baseline jobs remain unchanged for comparison. `data/navigation_demos.json`
selects the new saved-result jobs for the app's two demo buttons. The frozen
StarNet weights still have SHA-256
`2a9c693d694bf41e710fe9ef748d26f25f73f23755fc109ba97dce393ea69a96`.
