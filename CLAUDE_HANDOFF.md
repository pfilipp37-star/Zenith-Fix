# Claude handoff — current code and evidence

Read this main branch, not the older split ZIP snapshot. The current code merges the pre-existing geometry, capture-evidence and refraction-safety changes with full-field optical refinement, narrow-lens crops and strict catalogue fallback. Prior remote commits are retained.

Current measured iPhone regression errors: 25.96 and 19.00 km (previously 25.92 and 21.34 km). These are inspected examples, not independent validation. Android development recognition: 6/8, previously 4/8; no geographic accuracy claim without capture-time gravity. Detector weights are unchanged and already published.

Start with zenith/full_field.py, zenith/plate.py, zenith/navigation.py, zenith/calibration.py, navigation_app.py, CROSS_CAMERA_UPDATE.md, ADAPTIVE_OPTICS.md, camera_benchmark/FINAL_CAMERA_EVALUATION.json, and release/proof/GPS_INDEPENDENCE.json. Bennett refraction is now enabled with explicitly assumed 1010 hPa / 10 C weather. No device-specific sensor calibration is claimed. Other atmospheric/sensor research candidates remain disabled. Never optimize against known GPS.

The split release ZIP is an older snapshot; use the current source checkout for the latest implementation. A public demo video and submission are not completed. Chat with the owner in Russian; keep the project interface and documentation English.

The pasted geometry patch was checked using real Astropy 8.0.3, PyTorch 2.8.0+cu128 and pillow-heif 1.9.0. All 44 selected geometry/HEIF/full-field tests passed. Three private real HEIC files confirmed orientation preservation (orientation 3); these originals are not published. The opposed-pointing CLI is experimental, not in the primary app flow, and has no real-pair accuracy validation. See GEOMETRY_AUDIT.md and release/GEOMETRY_AUDIT_LIVE_CHECK.json.
