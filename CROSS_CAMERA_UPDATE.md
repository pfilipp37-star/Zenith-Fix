# Cross-camera recognition and English interface update

## Changes

- Optical refinement is no longer restricted to one iPhone model. It operates
  after a reliable catalogue solution and its own projection/stability checks.
  It does not infer a missing vertical or grant a location to an unsupported pose.
- Narrow-lens images use larger native-pixel sky regions. Wide 1x processing
  keeps its previous crop order, preserving the existing regression behaviour.
- A strict catalogue-verified photometric fallback can run after neural-guided
  recognition fails. It requires at least ten catalogue matches, blind RMSE no
  greater than 80 arcseconds, false-match threshold 1e-10, broad image coverage
  and consistent geometry. Deployment caps this fallback at two region sizes.
- All served report pages, navigation UI and the current demo guide are English.
  The compatibility guide filename `DEMO_README_RU.md` points to the English guide.

## Eight-image development evaluation

Eight published sample originals from Galaxy S24 Ultra, OnePlus 12 and Pixel 9
Pro XL were evaluated without modifying detector weights or fitting a shared
sensor calibration. Zero exact hashes matched the checked local dataset indexes.
This does not prove separation from every possible recompressed near-duplicate.
The images were used for development after initial failures were inspected;
this is not a fully blind final generalization benchmark.

Catalogue identification succeeded on six of eight images, previously four.
Previously unsuccessful OnePlus 12 and Pixel 9 Pro XL zoom frames yielded
132 and 217 catalogue associations respectively. Selected other examples changed
13 to 64, 16 to 139, and 24 to 512 associations after optical refinement. A
OnePlus main-camera example retained 12 matches. Two frames still lacked a
reliable catalogue solution, including after exhaustive fallback diagnostics.

Counts are catalogue-guided associations, not complete manually verified stars,
neural recall, or a zero-false-positive measurement. The samples come from one
author and publisher; provided image sizes are preserved, but full sensor-native
provenance is not independently verified. See sources, hashes, resolutions and
per-case outcomes in `camera_benchmark/FINAL_CAMERA_EVALUATION.json` and the
English `/assets/camera_benchmark.html` page.

## Geographic accuracy remains limited

The Android samples have no independently calibrated capture-time vertical.
Their geographic error is deliberately not reported. A fresh live Galaxy S24
Ultra upload identified 64 catalogue counterparts and correctly returned only a
sky result, with no location or GPS input. See `release/OTHER_CAMERA_LIVE_CHECK.json`.

The current previously inspected iPhone geographic errors remain 25.92 and
21.34 km. Additional apparent-sky, atmospheric and rotated-profile experiments
did not establish a stable further improvement and are not deployed. The fitted
atmospheric strength reached its bound; the fixed standard-atmosphere fit had
axis variation above the existing 0.03-degree gate. Weather was not measured.

This update establishes broader recognition on this small development set, not
accurate geolocation on arbitrary judges' phones. Correct UTC and an independent
camera vertical, or the explicitly approximate levelled-zenith assumption, remain
necessary. The map radius is not a validated confidence interval.
