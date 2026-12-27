# Same-site capture combination

This is a separate geometry workstream. It does not change star detection,
catalogue matching, deployed calibration profiles, weights or running training.

`combine_capture_session.py` combines three to one hundred saved GPS-free
positions from a declared stationary session with a spherical chordal geometric
median. This limits the influence of isolated outlying positions and handles
longitude wrap-around. It does not identify which photograph has the true location.

Each input needs `latitude`, `longitude`, `utc`, `gps_used: false`, original
`photo_sha256`, `physical_device_id`, `camera_id`, and calibration-file
`profile_sha256`. All captures must share device, camera and profile identity;
duplicate originals and times are rejected. The maximum session duration is
15 minutes. A five-degree contradiction gate rejects gross disagreements; it
is not an accuracy guarantee.

The `quality` object must declare `native_camera_axes_verified`,
`capture_window_consistent`, and `independent_alignment_calibration` as true.
These are caller declarations, not authenticated hardware measurements. A
separate diagnostic option permits unverified input and labels the output.

```powershell
python combine_capture_session.py session.json --output session-result.json --stationary-site-confirmed
python replay_capture_session.py
python -m pytest -q tests/test_session_fix.py
```

## Retrospective real-photo check

The saved iPhone 17 Pro results for assets 25, 26 and 30 have individual external
errors of 4.70, 17.07 and 48.78 km. The combined diagnostic result is 4.70 km,
essentially the same location as the best individual input. It improves on the
other two inputs but does not improve the best input. The estimator never reads
the reference coordinates. Predictions are saved before external scoring.

These images were already inspected. This is not a new independent test and
does not establish performance on other phones. No detector was rerun. The
archival inputs lack verified capture windows and alignment, so the strict
path correctly refuses them. The diagnostic result is not deployed.

Reports and reference-free estimator inputs are in `release/session_fix/`.
`replay_capture_session.py` checks that the historical raw-matrix digest and
current calibration-file digest refer to the same correction before combining.

## Remaining limitations

Shared camera/IMU misalignment, inaccurate UTC and shared lens errors do not
disappear by combining captures. Closely agreeing results can all be wrong.
Consequently this module returns no claimed geographic accuracy or confidence
radius. A lower error on this known triple must not be used to approve the
experimental profile or infer universal sub-19-km accuracy. Validation needs
new physical devices, verified timing and gravity, and frozen predictions
before reference locations are opened.
