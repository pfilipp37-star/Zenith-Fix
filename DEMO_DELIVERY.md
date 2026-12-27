# English demo and minimal interface

Open `/assets/demo.html` while the local app is running. The downloadable
88-second MP4 uses English generated narration, English captions, a real phone
photo, a recorded training curve and 408 saved catalogue-verified positions.
It is a visualization of recorded results, not a live screen recording.

The star detector is the project's own randomly initialized compact U-Net
(`zenith/model.py`), trained in PyTorch. The displayed curve comes from saved
`replay_v9_shape` training logs; it is not presented as a fresh training run or
an independent geographic accuracy benchmark. Unknown training pixels remain
ignored. Catalogue matching is a separate astronomical verification stage.

No desktop, account name, private file path, Russian-language captions or
nationality claim appears in the video. Source-photo credit and map credit are
preserved. The app uses a locale-independent text capture-time field so its
calendar does not inherit operating-system language. Original data, logs and
Git history have not been erased.

The minimal interface folds the long capture instructions, reduces ornament
and gives priority to the upload, exact capture UTC and map. Its scan animation
only signals processing; it does not manufacture detections. Star markers still
come from the solver's verified results. Reduced-motion preferences are respected.

## Calibration experiment

A separate GPS-free gravity-sphere candidate was evaluated. Regularization was
chosen by leave-one-capture-out gravity-magnitude consistency, without reference
locations. Prediction files were frozen before external scoring.

| Previously inspected real capture | Baseline error | Selected candidate error |
|---|---:|---:|
| iPhone 16 Pro Max, near zenith | 25.96 km | 25.96 km |
| iPhone 16 Pro Max, tilted | 19.01 km | 19.01 km |
| iPhone 17 Pro, asset 25 | 4.70 km | 4.70 km |
| iPhone 17 Pro, asset 26 | 17.07 km | 17.07 km |
| iPhone 17 Pro, asset 30 | 48.78 km | 48.78 km |

Both devices' held-out magnitude checks favored **no bias correction**. The
candidate was not deployed. This check neither resolves camera/IMU alignment
nor establishes performance on new physical devices. Reliable additional
calibration needs independent capture-time gravity, verified sensor-to-photo
axes and separate evaluation captures. No invented location correction was
applied to make the known example look better.

`check_sensor_bias_candidate.py` repeats the local experiment when its original
research inputs are available. Machine-readable results are retained under
`release/sensor_bias_candidate/`. The underlying saved solutions are reused;
star identification was not rerun by this calibration experiment. A separate
full-resolution neural inference on the 4032 × 3024 demo image covered every
pixel in 2.26 seconds on this laptop; its raw proposals are not treated as
verified stars or a precision measurement.

## Video validation

The final file decodes completely: H.264, 1280 × 720, 24 fps, AAC stereo at
48 kHz, exactly 88 seconds. Technical audio checks verify non-silence and
levels; the generated speech has not been independently checked by listening.
The video, photo and log hashes are in `/assets/demo/evidence.json`.
No music was added. The displayed circle is the saved conditional uncertainty
envelope, not a newly validated accuracy radius. The known-photo error remains
about 19 km, as the narration explicitly states.

Catalogue code, Claude's branch, original photos, model weights and training
processes are unchanged by this presentation and calibration experiment.
