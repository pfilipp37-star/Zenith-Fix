# Capture evidence protocol — synchronized photo + sensors

This is the missing element for accurate GPS-free geolocation: **stars and time
alone do not determine a location when the camera tilt is unknown.** Stars
determine the camera orientation in space; the position additionally needs the
local vertical relative to the camera at the moment of exposure.

A capture is *complete* when all five ingredients exist:

1. the original photograph (unedited, full resolution);
2. a trustworthy UTC of the exposure (with its uncertainty);
3. the vertical direction relative to the camera during the exposure;
4. the sensor-to-camera axis correspondence, from an independent calibration of
   this physical phone and lens;
5. a lens calibration suitable for the capture mode.

**GPS is not requested, not read and not used anywhere in the client or the
solver.** It is allowed only later, as an external reference for evaluation.

## Evidence record (JSON, schema `zenith-fix-capture-evidence/1`)

The client saves one JSON file next to each photo. Fields:

| Field | Meaning |
|---|---|
| `schema` | Must be exactly `zenith-fix-capture-evidence/1` |
| `photo_sha256` | SHA-256 of the original photo bytes |
| `utc` | Exposure midpoint, ISO-8601 UTC (`...Z` or `+00:00`) |
| `utc_uncertainty_s` | Measured/attested clock uncertainty in seconds |
| `clock_source` | How the clock is disciplined (NTP sync, cellular, manual) |
| `exposure.start_utc` / `exposure.duration_s` | Exposure window when the camera API provides it |
| `sensors.samples[]` | `t_utc` + `gravity_m_s2` (or `accelerometer_m_s2`) vectors **before, during and after the exposure** |
| `sensor_to_camera` | Proper-rotation matrix from sensor axes to the photo's right/down/forward axes, from an independent calibration |
| `axis_alignment_source` | Must be `independent_camera_calibration` |
| `camera_alignment_error_deg` | Angular error bound of that calibration |
| `platform` / `device` | `ios`/`android`, model, camera and mode identifiers |

Example (placeholders, not a real record):

```json
{
  "schema": "zenith-fix-capture-evidence/1",
  "photo_sha256": "REPLACE_WITH_ORIGINAL_PHOTO_SHA256",
  "utc": "2026-12-26T18:00:03.200+00:00",
  "utc_uncertainty_s": 0.5,
  "clock_source": "device_ntp_synced",
  "exposure": {"start_utc": "2026-12-26T18:00:02.950+00:00", "duration_s": 0.5, "source": "camera_api"},
  "sensors": {
    "sample_rate_hz": 100,
    "source": "capture_app_sensor_log",
    "samples": [
      {"t_utc": "2026-12-26T18:00:02.900+00:00", "gravity_m_s2": [0.012, 0.004, 9.807]},
      {"t_utc": "2026-12-26T18:00:03.000+00:00", "gravity_m_s2": [0.012, 0.004, 9.806]}
    ]
  },
  "sensor_to_camera": [[0,0,1],[0,1,0],[-1,0,0]],
  "axis_alignment_source": "independent_camera_calibration",
  "camera_alignment_error_deg": 0.3,
  "platform": "ios",
  "device": {"model": "iPhone 17 Pro", "camera": "back_wide_1x", "capture_mode": "photo"}
}
```

## What the validator enforces (`zenith/capture_evidence.py`)

- Samples must **bracket the exposure window** — a single last-known reading
  after the shot is never accepted.
- Stationarity is decided from the measured spread of the samples, not from a
  client checkbox:
  - gravity direction may not vary by more than **0.75°** across the used samples;
  - gravity magnitude may not vary by more than **0.12 m/s²**;
  - mean magnitude must lie in the stationary range 9.5–10.2 m/s².
  A normal mean magnitude alone proves nothing: hand acceleration can hide
  inside a 1 g vector. Both the direction spread and the magnitude spread are
  checked, which separates the vertical measurement from ordinary movement.
- The angular error bound is **derived from the measured scatter** (the maximum
  sample deviation plus the sensor quantisation floor), never invented.
- `sensor_to_camera` must be a proper rotation from an **independent
  calibration of this physical phone and camera**; nominal axis conventions
  are rejected here.
- `utc_uncertainty_s`, when present, must be a non-negative number; it flows
  into the geographic error budget as a measured component.

## Clock and time rules

- Never use the file modification time or the download time.
- Check the time zone, the date rollover and sub-second parts; the UTC origin
  must be stated (`clock_source`).
- At latitude 40°, one second of time error is about **350 m** of longitude;
  the app reports this sensitivity with every solution.
- A time correction may not be used to explain away a large positional error.

## Per-physical-phone calibration series

A device model name is not a calibration. A profile from one iPhone 17 Pro is
not automatically valid for another iPhone 17 Pro. Collect on one fixed site,
one physical phone, one camera and unchanged zoom:

- 12–20 diverse calibration frames (different tilts and rolls), several
  repeats of each position — diversity, not many near-identical shots;
- a separate validation capture on another sky area;
- normal, RAW and Night Mode validated separately (never transferred between
  processing modes without verification).

`zenith/series_calibration.py` (`fit_alignment_robust`) automatically rejects
a bad series without GPS: identifiability (condition number), bound hitting,
per-frame consistency, an exclusion cap (20%), and leave-one-frame-out
stability. Thresholds are never relaxed to obtain a "calibration successful"
label; a rejected series keeps the previous profile.

## Frozen-prediction evaluation

```bash
python frozen_evaluation.py predict --runs navigation_runs/<id> [...] --output predictions.json
python frozen_evaluation.py score --predictions predictions.json --reference reference.json --output report.json
python frozen_evaluation.py diff --old predictions_v9.json --new predictions_v10.json --output diff.json
```

1. Freeze code, weights, star database and calibration (the predictions file
   records their fingerprints).
2. Save the predictions — including refusals and recognition failures.
3. Only then open the reference coordinates and score.
4. The report counts every attempt: recognition rate, location rate, median
   and maximum error, results over 19 km, refusals, and per-device breakdown.
   A 4.70 km result is never shown without its 48.78 km and refusal siblings.

Every app run also writes `navigation_runs/<id>/run_manifest.json` with the
photo SHA-256, code fingerprint, weights SHA-256, star database fingerprint,
orientation evidence and outcome (`zenith/provenance.py`).
