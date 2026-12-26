# Claude handoff — current code and evidence

Read this main branch, not the older split ZIP snapshot. The current code merges the pre-existing geometry, capture-evidence and refraction-safety changes with full-field optical refinement, narrow-lens crops and strict catalogue fallback. Prior remote commits are retained.

Current measured iPhone regression errors: 25.92 and 21.34 km. These are inspected examples, not independent validation. Android development recognition: 6/8, previously 4/8; no geographic accuracy claim without capture-time gravity. Detector weights are unchanged and already published.

Start with zenith/full_field.py, zenith/plate.py, zenith/navigation.py, zenith/calibration.py, navigation_app.py, CROSS_CAMERA_UPDATE.md, ADAPTIVE_OPTICS.md, camera_benchmark/FINAL_CAMERA_EVALUATION.json, and release/proof/GPS_INDEPENDENCE.json. Atmospheric/sensor research candidates remain disabled unless explicitly accepted. Never optimize against known GPS.

The split release ZIP is an older snapshot; use the current source checkout for the latest implementation. A public demo video and submission are not completed. Chat with the owner in Russian; keep the project interface and documentation English.
