# Latest quality work and Claude handoff

This snapshot merges upstream main `0b9a0af` with local calibration, camera-axis
and native capture-window work. Existing model weights are unchanged.

## Implemented and checked

- Native sensor-window consistency checks: photo hash binding, declared shared
  clock, exposure midpoint UTC, ordered timestamps, exposure coverage, gaps,
  finite gravity/gyro samples, time-weighted up vector and motion checks.
- Actual HTTP boundary tests confirm bad sensor records cannot erase a previous
  result; the English UI imports midpoint UTC only from a matching record.
- Robust same-device alignment limits exclusions, checks held-out captures and
  preserves a previous profile if a new candidate fails.
- The experimental calibrated CLI refuses unresolved physical camera axes.
  This rejects the historical 48.78-km case, but also reduces coverage; it is
  abstention, not improved numerical geographic accuracy.
- Experimental off-centre coordinate projection and robust photometry are
  available for research, but neither failed frame was recovered. They are
  not enabled as the application's ordinary fallback.
- Upstream epoch-aware star database and retry changes are retained. The local
  merge keeps primary matching gates at 180 arcseconds / radius 0.004 while
  evaluating the changes. Near-pole proper motion is checked against Astropy.

The selected local suite passed **79 tests with zero skips**. Tests include
algebraic vectors, timing records, API validation and geometry regressions.
There are **zero real synchronized native sensor-window trials** in this check.
No synthetic photographs were substituted for real geographic evaluation.

## Real-data findings that must remain visible

The six-frame experimental iPhone 17 alignment yielded next-night errors of
4.70, 17.07 and 48.78 km, with two recognition failures. It does not establish
below-19-km accuracy across devices. The expanded fourteen-capture candidate
was inconsistent; a frame's stellar attitude and recorded vertical disagreed
with the common-site hypothesis by over 52 degrees. A 180-degree orientation
hypothesis is a diagnostic only, not a deployed correction.

Nine captures with accepted native optics still failed robust held-out capture
checks. A fixed-centre optical convention also failed training stability.
These candidates were rejected without choosing parameters against GPS.
Reports are under `release/EXPANDED_CALIBRATION_REJECTED.json`,
`ROBUST_CALIBRATION_REJECTED.json`, `FIXED_AXIS_CALIBRATION_PROBE.json`,
`SPATIAL_RECOVERY_PROBE.json` and `METADATA_ORIENTATION_DIAGNOSTICS.json`.

The source manifest now restores twenty inspected published original assets;
photo rights remain with their source. Use `python fetch_new_phone_series.py`.
No new public-source photograph was added to detector training.

## Database build status

A local magnitude-8, epoch-2026.98 catalogue build was still running when this
handoff was prepared. A partially built file is not a verified release artifact.
The builder and epoch loader are included; the existing default database remains
available. Future builds write to a temporary NPZ and promote it on completion.
Upstream database documentation contains upstream-reported benchmarks that this
quality snapshot has not reproduced. Do not copy those figures into new claims.

## Still required

A native iPhone/Android camera recorder must collect original photos, actual
exposure timestamps and synchronized gravity/gyro samples in documented frames.
The new JSON validator is not that recorder. Browser readings from before the
system camera opens are insufficient. Hardware capture, per-physical-device
calibration and independent sessions on multiple phones remain necessary.

Keep GPS entirely outside solving and calibration. Freeze code, profiles and
predictions before opening reference coordinates for evaluation. Preserve failed
attempts and report coverage together with errors. Existing inspected photos
are development/regression material, not a new blind test.

Run the selected checks with `python -m pytest -q` followed by the explicit test
list in `release/QUALITY_TEST_COMMAND.txt`. Keep chat Russian, product/docs English.
