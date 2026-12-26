# Claude handoff — current code and evidence

Read this main branch, not the older split ZIP snapshot. The current code merges the pre-existing geometry, capture-evidence and refraction-safety changes with full-field optical refinement, narrow-lens crops and strict catalogue fallback. Prior remote commits are retained.

Current measured iPhone regression errors: 25.96 and 19.00 km (previously 25.92 and 21.34 km). These are inspected examples, not independent validation. Android development recognition: 6/8, previously 4/8; no geographic accuracy claim without capture-time gravity. Detector weights are unchanged and already published.

Start with zenith/full_field.py, zenith/plate.py, zenith/navigation.py, zenith/calibration.py, navigation_app.py, CROSS_CAMERA_UPDATE.md, ADAPTIVE_OPTICS.md, camera_benchmark/FINAL_CAMERA_EVALUATION.json, and release/proof/GPS_INDEPENDENCE.json. Bennett refraction is now enabled with explicitly assumed 1010 hPa / 10 C weather. No device-specific sensor calibration is claimed. Other atmospheric/sensor research candidates remain disabled. Never optimize against known GPS.

The split release ZIP is an older snapshot; use the current source checkout for the latest implementation. A public demo video and submission are not completed. Chat with the owner in Russian; keep the project interface and documentation English.

The pasted geometry patch was checked using real Astropy 8.0.3, PyTorch 2.8.0+cu128 and pillow-heif 1.9.0. All 44 selected geometry/HEIF/full-field tests passed. Three private real HEIC files confirmed orientation preservation (orientation 3); these originals are not published. The opposed-pointing CLI is experimental, not in the primary app flow, and has no real-pair accuracy validation. See GEOMETRY_AUDIT.md and release/GEOMETRY_AUDIT_LIVE_CHECK.json.

Latest merged work is based on upstream main 0b9a0afa7e97b76bd010b09173a000faac37c007. Read QUALITY_WORK_STATUS.md first. Native exposure-window validation and frontend midpoint import are implemented; a native phone recorder is not implemented. Selected local suite: 79 passed, no skips. This count includes algebraic/timing/API tests, not 79 real-photo trials.

The epoch-aware database code and late hint-free retries are preserved. Primary catalogue gates remain 180 arcsec / 0.004 match radius pending real validation; strict fallback gates remain unchanged. Proper motion near the poles uses tangent-vector propagation, checked against actual Astropy.

A local magnitude-8 database build is still in progress at publication preparation. No completed new binary or successful real-photo benchmark of that database is claimed. The existing default database and model weights remain present. Upstream STAR_DATABASE.md contains upstream-reported verification, not measurements reproduced by this quality update. Never count synthetic pinhole tests as real-photo evidence.

The expanded 14-capture alignment, nine verified-axis candidate, fixed-centre convention and spatial recovery probes did not pass. Reports are retained; they are not deployed. The old 4.70/17.07/48.78-km outcomes plus two failures remain the geographic evidence. The strict experimental CLI now abstains on unresolved native axes; abstention is not an accuracy gain.
