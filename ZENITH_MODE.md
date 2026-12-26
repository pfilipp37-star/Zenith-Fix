# Zenith Fix — camera-up mode without GPS

Zenith Fix is a local, experimental celestial-navigation prototype. The interface and the training dashboard are in English.

## Run locally

1. Set up Python and the CUDA-enabled PyTorch version appropriate for your GPU.
2. Run `python restore_catalogue_db.py` to reconstruct the bundled Tetra3 catalogue.
3. Install `requirements-navigation.txt` in your virtual environment.
4. Double-click `START_ZENITH_FIX.cmd` or run `python navigation_app.py`.
5. Open **http://127.0.0.1:8765/** on the computer.

On a phone sharing the same network, open the computer's LAN IP and port 8765. The IP changes by network and is not hardcoded.

## How to capture a usable image

1. Find a site with visible stars and a clear sky.
2. Check that the supporting surface is level, taking any camera bump into account.
3. Place the phone **screen-down, rear camera facing vertically up**, choose 1× and use a timer. Keep it still during exposure.
4. Upload the unedited original photo and confirm the exact capture date and time.
5. Confirm the level surface when no suitable independent tilt metadata is available.

The app never uses GPS fields to solve for coordinates. The original photograph is saved locally, while the working PNG has GPS/EXIF metadata removed. A thumbnail preview is for display only; star detection runs on the full-resolution image.

### Coordinates are provisional

Star matches alone do **not** locate a camera on Earth without observation time and an independently determined local vertical. Manual level confirmation assumes the camera optical axis points to the zenith; it is not a calibrated gravity vector.

- A measured phone tilt above 5° is rejected even if the manual-level checkbox is checked.
- Known archival all-sky images produce **star identification only**, not a phone location.
- With a manually confirmed level, the code may provide *preliminary* latitude/longitude if catalogue matching succeeds, but no measured location error is available: `estimated_radius_m`, `assumed_angular_bound_deg`, and `geographic_accuracy_m` remain null.
- With suitable accelerometer evidence, any displayed error radius is conditional on assumptions and is not validated navigation accuracy.
- Real-world accuracy on independently georeferenced phone photographs has **not** been established. Do not rely on these results for safety or emergency navigation.

## The new interactive map

The main map uses **Leaflet 1.9.4**, loaded from a public CDN, with the **OpenStreetMap standard tile layer**. It supports panning, zooming, city/street labels, countries, regions and administrative boundaries where the map data provide them. Use the **World**, **Focus**, and **City view** buttons to switch scale. A proposed point is shown with a clearly preliminary marker, optional illustrative circle, coordinate copy and a link to OpenStreetMap.

Detailed map tiles and the Leaflet library require an internet connection. If Leaflet cannot load, a simplified local country-outline fallback uses `web_navigation/world.json`. If map tiles fail after Leaflet loads, a country-outline overlay is displayed. The fallback **does not** include streets, state boundaries or all cities.

Map-tile providers can observe the tiles requested for the viewport, but receive neither original photographs nor star-matching computations. Map attribution is displayed. Do not bulk-download tiles.

## What has been tested

In the previously documented independent Forrest RAW example (2020-06-19), the catalogue matcher identified 15 stars and four constellations; 13 matches were compared with earlier HIP annotations (median discrepancy 0.523 pixels; max 2.447). The matching run took 15.25 seconds while training was active. This confirms a sky-matching example, **not** measured geographic accuracy.

A frozen detector at step 46000 is the default:
`weights/star_detector_best_step46000_test_2a9c693d.pt`.
The historical training series and test results are documented separately.

### Checks

```powershell
.venv\Scripts\python.exe -m pytest tests/test_navigation.py -q
```

This tests selected numerical geometry and app behaviors; a numerical round-trip is **not** a real photograph benchmark.

Tetra3 source and license: `dependencies/tetra3/`. Natural Earth fallback attribution: `web_navigation/MAP_CREDIT.txt`. Map-tile attribution: © OpenStreetMap contributors; see https://www.openstreetmap.org/copyright .

## Capture-time gravity record for calibrated devices

The optional JSON record must be linked to the **original photo bytes** by `photo_sha256` and to its UTC exposure time (within 0.5 seconds). It now requires `stationary: true` and `axis_alignment_source: "independent_camera_calibration"` for **all** platforms. A nominal axis convention or a reading taken after exposure is insufficient. The `sensor_to_camera` matrix must be a measured proper rotation mapping device sensor axes into the EXIF-normalized photo's right/down/forward ray axes. The record's `up_sensor` must be a normalized sensor-frame up vector; Android `gravity_m_s2` may be supplied instead, with the established sign convention.

Example **schema only** (identity matrix and vertical values are placeholders, not real calibration):

```json
{
  "photo_sha256": "REPLACE_WITH_ORIGINAL_PHOTO_SHA256",
  "utc": "2026-12-26T18:00:00Z",
  "stationary": true,
  "axis_alignment_source": "independent_camera_calibration",
  "sensor_to_camera": [[1,0,0],[0,1,0],[0,0,1]],
  "up_sensor": [0,0,1]
}
```

Do **not** upload this placeholder as evidence. Actual records require capture-synchronized sensor samples and a separately verified optical/IMU alignment. Uncalibrated captures may still use the clearly labelled provisional manual-level workflow; they must not be presented as precision-verified.

For independent geographic evaluation, run `python benchmark_geolocation.py independent_captures.csv --output benchmark_results.json`. Ground truth is for evaluation only and must never be supplied to the star solver.
