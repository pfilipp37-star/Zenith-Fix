# Latest quality work and Claude handoff

Read this first. Chat with the owner stays Russian; the project interface,
messages and documentation stay English. Upstream main `7ac7c274` is the base;
`main` had not moved when this work started, so no other developers' changes
were lost or overwritten.

## What this session actually verified (2026-12-27)

Everything below was re-run from original pixels on this machine (Linux
sandbox, 2 CPU cores, CPU-only torch 2.16.0, astropy 8.0.3, numpy 2.1.3,
pillow-heif 1.9.0), with the frozen detector weights
`star_detector_best_step46000_test_2a9c693d.pt`
(SHA-256 `2a9c693d…69a96`, verified) and the upstream default star database.

1. **Two silent regressions were found in the stability branch and fixed.**
   It had re-applied the relaxed neural-mode gates (match radius 0.005 deg,
   RMSE 240 arcsec) that main had explicitly frozen at 0.004 deg / 180
   arcsec, and it had reverted the Astropy-validated tangent-vector proper
   motion to a naive per-coordinate form that discards proper motion within
   six degrees of the poles. Before the fix, 7 of 13 same-input plates
   differed from main.
2. **Same-input pairwise run: all 13 plates are now bit-identical to main.**
   Inputs: the eleven published iPhone 17 Pro series originals
   (SHA-256-checked against `release/NEW_PHONE_CALIBRATION_MANIFEST.json`)
   plus the two historical control originals. Full detector + blind catalogue
   matching, run afresh in both checkouts. Evidence:
   `release/STABILITY_V10_REPRODUCTION.json`.
3. **The documented geolocation results reproduce exactly**: 4.70, 17.07 and
   48.78 km with the frozen same-series experimental profile, plus the two
   recognition failures (assets 17 and 4). Predictions were saved before the
   EXIF references were opened. The 4.70-km frame uses its accepted
   full-field refinement (789 catalogue associations); the other two keep
   their blind plates after refinement was correctly rejected.
4. **GPS independence counterfactual passed on the current build**:
   pixel-identical copy with zeroed GPS metadata produced a bit-identical
   estimate (`release/proof/GPS_INDEPENDENCE.json`).
5. **The axis-consistency gate was exercised on real frames**: nine series
   frames with Apple acceleration metadata all pass (mismatch 0.26–2.42 deg
   against the 25 deg limit, no stars below the horizon, no false
   rejections). The historical 52-degree contradiction frame is not available
   in this environment; the algebraic tests cover that case.
6. **The dominant error is the per-frame vertical direction, not stars,
   time or catalogue depth.** Measured components (3× star RMS 2.5–8.5 km,
   alignment residual 8.6 km, 2 s time 0.7 km) cannot explain the 16.5–48.9
   km errors; an unmeasured 0.04–0.34 deg vertical-direction error is
   implied. Consistent sub-19-km geolocation therefore requires capture-time
   gravity evidence and per-device calibration (see CAPTURE_EVIDENCE.md).

## Star database experiment (built, measured, not deployed)

A magnitude-7.5, epoch-2026.98 database was built and fully validated
(13,309 verification stars; synthetic pinhole solves at three pointings
including near the pole; temporary file, checks, atomic activation).
Magnitude 8.0 needs more than 3.7 GB RAM and was OOM-killed on this machine.
On identical inputs it raises matched-star counts on every recognized frame
(24→32, 23→34, 22→27) but the asset-25 full-field refinement then fails its
withheld-star fold check, regressing the verified 4.70 km to 25.42 km. It is
**not deployed**; the default database stays. Evidence:
`experiments/epoch_db_2026_98_mag7_5/EVIDENCE.json`.

## Real-data findings that must remain visible

The six-frame experimental iPhone 17 alignment yielded next-night errors of
4.70, 17.07 and 48.78 km, with two recognition failures. It does not
establish below-19-km accuracy across devices. The expanded fourteen-capture
candidate was inconsistent; one frame's stellar attitude and recorded
vertical disagreed with the common-site hypothesis by over 52 degrees (the
axis-consistency gate now catches this class of contradiction). Nine
captures with accepted native optics still failed robust held-out capture
checks. These candidates were rejected without choosing parameters against
GPS. Pixel 10 Pro XL frames lack independently verified camera verticals and
do not supply a geographic-accuracy benchmark.

## Still required

A native iPhone/Android camera recorder must collect original photos, actual
exposure timestamps and synchronized gravity/gyro samples in documented
frames; the capture-evidence validator is not that recorder. Hardware
capture, per-physical-device calibration and independent sessions on
multiple phones remain necessary. Two published series frames (assets 4 and
17) still fail recognition on every database tried; no relaxation of gates
was used to force them through.

Keep GPS entirely outside solving and calibration. Freeze code, profiles and
predictions before opening reference coordinates for evaluation. Preserve
failed attempts and report coverage together with errors. Existing inspected
photos are development/regression material, not a new blind test.

Run the checks with `python -m pytest -q`, then the explicit list in
`release/QUALITY_TEST_COMMAND.txt`. Frozen-prediction evaluation:
`frozen_evaluation.py predict|score|diff`. Same-input version comparison:
`compare_saved_inputs.py` and VERSION_COMPARISON.md.
