# New-phone, GPS-free calibration experiment

Real published iPhone 17 Pro originals were downloaded at 4032x3024, preserving
their bytes. Six main-camera 1x frames from October 2, 2025 were used to fit
camera/IMU alignment and a shared unknown vertical. UTC, stellar matches and
Apple acceleration were the only fit inputs. No reference coordinates were
used to select the alignment. All eleven calibration/test originals have
different SHA-256 hashes and none matches the earlier local series exactly.

The fit residual is 0.07747 degrees, with condition number 4.77. This residual
is internal consistency, not measured geographic accuracy. After predictions
were frozen, EXIF references showed the six training sites within 16.3 m of
each other; these are metadata references, not a surveyed independent site.

## New capture results with the frozen alignment

| Next-night test asset | Catalogue associations | Nominal error | Calibrated error |
|---|---:|---:|---:|
| 25 | 789 | 36.77 km | 4.70 km |
| 26 | 21 | 47.71 km | 17.07 km |
| 30 | 22 | 79.51 km | 48.78 km |
| 17 | No reliable match | Not evaluated | Not evaluated |
| 4 | No reliable match | Not evaluated | Not evaluated |

Assets 17 and 25 were reserved before the first score. Assets 4, 26 and 30
were then processed with the same unchanged alignment; the developer had seen
the first result. No test frame entered the alignment fit. All are from the
same published phone series, not multiple independently calibrated phones.

Two out of five requested tests produced an error below 19 km; three could be
scored, and two failed star identification. **This does not establish a
below-19-km system.** The worst scored error is 48.78 km. Calibration from one
physical phone must not automatically transfer to another unit of its model.
Pixel 10 Pro XL frames inspected separately lack independently verified
camera verticals and do not supply a geographic-accuracy benchmark.

A joint alignment-plus-accelerometer-bias candidate was also fitted solely
to the six training frames. It hit the 0.02g bias bound and its largest
leave-one-capture-out error was 0.475 degrees. It was rejected, not deployed.
The experiment does not identify a unique cause of the remaining 48.78 km.
Optical refinement on that frame was rejected by withheld-star/stability
checks; sensor timing, stabilization and variable image projection remain
unresolved possibilities rather than established explanations.

## Reproduce the prototype

```powershell
python fetch_new_phone_series.py
python audit_new_phone_series.py
python verify_new_phone_calibration.py
python solve_with_series_profile.py capture_series/new_iphone17_search/asset_25.jpg --profile data/calibration/iphone17_source_series_experimental.json --experimental-same-device --output result.json
python -m pytest -q tests/test_series_profile_scope.py tests/test_series_calibration.py tests/test_geometry_audit.py
```

The last selected test suite passed 29 tests. The CLI verifies camera, zoom,
image orientation and proper rotation, requires explicit experimental
same-device scope, and supplies no validated location-error radius. Its
optional cached-plate replay checks the working PNG SHA-256 before reuse.
Production weights and the normal application calibration are unchanged.

Reports: `release/NEW_PHONE_CALIBRATION_RESULTS.json`,
`release/NEW_PHONE_CALIBRATION_MANIFEST.json`, and the local English page
`http://127.0.0.1:8765/assets/new-series-calibration.html`.

Source and photograph credit: John Velasco / Tom's Guide / Future,
[iPhone 17 Pro astrophotography article](https://www.tomsguide.com/phones/iphones/i-tried-astrophotography-on-the-iphone-17-pro-to-shoot-galaxies-nebulas-and-star-clusters-these-were-my-best-captures).
Public accessibility does not establish an open photo licence. Originals
are retained locally, excluded from detector training, and not republished
as project-owned data. The manifest restores the inspected source files.
