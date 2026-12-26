# ForgeHacks December 2026 — Zenith Fix submission kit

> **Status:** submission materials prepared; Devpost submission, video recording, and independent geographic-accuracy validation still require human action. Do not describe the project as a validated GPS replacement.

## Project name
**Zenith Fix — GPS-Free Celestial Navigation from a Night-Sky Photo**

## One-line pitch
An experimental, local-first application that detects stars in an original night-sky photograph, matches them to an astronomical catalogue, and explores Earth-position estimation using capture time and camera orientation.

## Short description (for Devpost)
Zenith Fix explores a question: can a phone photograph of the night sky help determine where it was taken without using GPS? The application accepts a full-resolution night-sky image, uses a compact neural star detector to find candidate stars, and matches the detected pattern to a stellar catalogue. When trustworthy observation time and orientation evidence are available, it can calculate provisional geographic coordinates and display them on an interactive map.

The project combines computer vision, astronomy, geometric reasoning, and a practical English-language interface. It runs locally and does not use embedded photo GPS coordinates to calculate the result. The application explicitly distinguishes star identification from geolocation, and flags coordinates as provisional where real-world accuracy has not been validated.

## Problem
GPS can be unavailable or unreliable. Stars provide a globally observable reference frame, but interpreting a photograph requires identifying the stars and understanding when and how the camera was pointed.

## How it works
1. Upload an original, unedited night-sky photo.
2. Detect candidate star points with StarNet.
3. Match the star pattern against the bundled astronomical catalogue (Tetra3/Hipparcos).
4. Supply or verify UTC capture time and camera-up/vertical orientation evidence.
5. Where the required evidence exists, calculate a **provisional** Earth position and show it on the map; otherwise return star identification without an unsupported location claim.

## Features demonstrated by the repository
- Full-resolution photo processing and English upload workflow.
- Compact trained star-detector checkpoint and astronomical catalogue matching.
- Camera-up capture protocol and explicit confidence/accuracy limitations.
- Interactive Leaflet/OpenStreetMap navigation with city and region labels when online, plus a simplified offline fallback.
- Local application, training scripts, checkpoints, and automated tests.

## Technology
Python, PyTorch, Flask, Tetra3, Hipparcos stellar catalogue, Leaflet, OpenStreetMap.

## Setup and demo
On Windows, from the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-navigation.txt
.venv\Scripts\python.exe restore_catalogue_db.py
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe navigation_app.py
```

Open http://127.0.0.1:8765/ . CUDA-enabled PyTorch may need a separate installation appropriate to the computer; consult README.md. Run this sequence before recording and resolve any environment-specific errors.

## Suggested 90-second demo script
- **0–10 s:** State the problem: finding your position from stars without GPS.
- **10–25 s:** Show the original night-sky photograph and upload it.
- **25–45 s:** Show detected stars and catalogue matching; explain that the detector is learned but the position estimate is astronomical geometry.
- **45–65 s:** Show the time/orientation input and the resulting provisional map marker, **if** the image yields a valid solution. Otherwise demonstrate star identification and explain why location is withheld.
- **65–80 s:** Show the English map, zoom and place lookup.
- **80–90 s:** Describe the limitations and next step: benchmark against independently geotagged phone photos.

Do not stage a location as a successful prediction or claim a measured error without a benchmark.

## Submission checklist
- [ ] Verify current ForgeHacks rules, eligibility, required submission fields and exact deadline on the official Devpost page.
- [ ] Run the local installation and all tests on a clean environment; capture actual output.
- [ ] Select an original, appropriately licensed demo image with documented capture UTC and orientation.
- [ ] Record a working 60–120-second demo video; include an honest failure/uncertainty state if applicable.
- [ ] Add screenshots of upload, star matches and map (no private photo metadata).
- [ ] Benchmark geographic accuracy on independent phone photos with ground-truth coordinates; report sample size, median/90th percentile error and failure rate **only if measured**.
- [ ] Check third-party dataset, model, map and catalogue licenses and include attributions.
- [ ] Confirm the public repository opens, installation instructions work, and no credentials, private photos or personal location metadata are committed.
- [ ] Submit the Devpost form and verify that the submission is actually published.

## Evidence and limitations
The repository README and ZENITH_MODE.md describe the output as **provisional**. A previously documented RAW-image example matched stars but does **not** establish geographic accuracy. Star identification alone cannot uniquely determine location without reliable time and a reference to local vertical. Manual camera-up confirmation is not equivalent to measured tilt. This is a research prototype, not a safety-critical navigation tool.

## Links
- Repository: https://github.com/pfilipp37-star/Zenith-Fix
- Hackathon: https://forgehacks-december-2026.devpost.com/
- Technical setup and limitations: README.md and ZENITH_MODE.md

## Accuracy verification protocol (December 2026)

The plate solver now attempts **held-out optical refinement** when at least 12 catalogue stars are available. It accepts a correction only when held-out angular error improves by at least 2%. This is an internal consistency check, **not** proof of improved geographic accuracy.

Use `benchmark_geolocation.py` to measure geographic error against independent captures. Prepare a CSV with the exact header:

```csv
image_id,predicted_latitude,predicted_longitude,truth_latitude,truth_longitude,status
example-001,51.0000,5.0000,51.0010,5.0010,done
example-002,,,,,sky_only
```

Run `python benchmark_geolocation.py independent_captures.csv --output benchmark_results.json`. The output separates failures from successful coordinate solutions and reports median, 90th-percentile, mean and maximum Haversine distance. The example rows above are **illustrative only**, not measured project results. Never use ground-truth coordinates for calibration, candidate selection, model training, or solving on the held-out evaluation set.

For a meaningful phone benchmark, collect multiple independently recorded locations, different nights, phone models, tilt angles and lighting conditions; preserve original images and UTC timestamps. Split by capture session/location rather than random frames to prevent leakage. Report failures, median and p90 errors together, and keep a separate calibration set from the final evaluation set.

### Sensor and timing limitations

The existing gravity-record API requires a SHA-256 binding to the original photo, a sensor sample within 0.5 s of capture UTC, and a proper sensor-to-camera rotation. This does **not** automatically calibrate a phone: the camera/IMU alignment must be measured independently and account for EXIF rotation, optical stabilization and device axes. The existing series calibration requires at least six diverse pointings at a fixed site. Do not treat a live accelerometer reading taken after exposure as capture-time evidence. UTC offset and shutter timestamp must be verified; EXIF timestamps without time zones are ambiguous.

The solver currently uses ITRS star directions without an independently calibrated atmospheric refraction model. Low-elevation stars can have substantial refraction bias; avoid claiming a precision radius based only on the catalogue fit. Independent field measurements are required before advertising any kilometre-level accuracy.
