# Zenith Fix

Latest quality/capture work: [QUALITY_WORK_STATUS.md](QUALITY_WORK_STATUS.md) and [CAPTURE_WINDOW_PROTOCOL.md](CAPTURE_WINDOW_PROTOCOL.md). These changes strengthen validation; they do not establish new geographic accuracy.

The current implementation and real-dependency geometry audit are documented in [GEOMETRY_AUDIT.md](GEOMETRY_AUDIT.md). On two previously inspected iPhone control photographs, a fresh end-to-end run gives 25.96 km and 19.00 km error against the original EXIF location, compared with 25.92 km and 21.34 km previously. One control worsens by 39 m; the other improves by 2.34 km. These are known-photo regressions, **not independent geographic accuracy validation**. No GPS field is used by the solver. Use the current source checkout; the older split ZIP does not contain these changes. Run `START_ZENITH_FIX.cmd` or `SETUP_ZENITH_FIX.cmd`.

**Experimental GPS-free star identification and celestial navigation with an English user interface.**

Zenith Fix accepts an original night-sky photo, identifies candidate stars with a small StarNet model, matches them against a stellar catalogue, and can compute **provisional** Earth coordinates when capture time and camera-up orientation evidence are available. Geographic accuracy on independent phone photos has not been validated.

## Windows quick start

1. Create a Python virtual environment with CUDA-enabled PyTorch appropriate for your GPU.
2. Run `python restore_catalogue_db.py` to reconstruct the bundled Tetra3 database.
3. Install dependencies from `requirements-navigation.txt`.
4. Run `START_ZENITH_FIX.cmd` (or `python navigation_app.py`).
5. Open http://127.0.0.1:8765/ .

The interface features English copy, drag-and-drop upload, an interactive Leaflet/OpenStreetMap map with countries, regions, city and street labels, and a simplified offline country-outline fallback. **Detailed map tiles require internet**. Neither photographs nor astronomical calculations are sent to the map provider, but map-view tile coordinates are requested externally.

The app does not read photo GPS metadata for solving. An independently measured vertical and UTC are required for scientifically defensible geolocation. Manual screen-down camera-up confirmation allows a provisional estimate **without a validated accuracy radius**.

Default star-detector weights: `weights/star_detector_best_step46000_test_2a9c693d.pt`.
Required catalogues: `data/catalogs/hipparcos_full.tsv` and `dependencies/tetra3/tetra3/data/default_database.npz` (rebuild with `restore_catalogue_db.py`).

## Time-current star database

Recognition now uses a rebuilt pattern database (`dependencies/tetra3/tetra3/data/zenith_database.npz`) with stars to magnitude 8.0, roughly twice as many verification stars as the upstream default, and positions propagated to the current epoch. Build it once with `python build_star_database.py --split` (a few minutes and about 2 GB of RAM; the upstream default database is used until it exists). Independently of that build, the verifier star table is automatically re-propagated to each photograph's capture year, so catalogue positions follow time instead of drifting from a fixed database epoch, and a late hint-free retry plus a relaxed neural-support gate make the "no reliable star-catalogue match" rejection far rarer. See [STAR_DATABASE.md](STAR_DATABASE.md).

Run tests with `python -m pytest`. Read [ZENITH_MODE.md](ZENITH_MODE.md) for the capture protocol and detailed limitations.

## Reproducible runs and honest evaluation

Every application run writes `navigation_runs/<id>/run_manifest.json`: the
original photo SHA-256, code fingerprint, detector weights SHA-256, star
database fingerprint, orientation evidence, matched-star counts and the
outcome — including failures (`zenith/provenance.py`). A new version must be
compared with the previous one on the same inputs; see
[VERSION_COMPARISON.md](VERSION_COMPARISON.md) and `compare_saved_inputs.py`.

The frozen-prediction protocol keeps evaluation honest:

```bash
python frozen_evaluation.py predict --runs navigation_runs/<id> [...] --output predictions.json
python frozen_evaluation.py score --predictions predictions.json --reference reference.json --output report.json
```

Predictions are computed and saved **before** any reference coordinates are
opened; the score reports every attempt, including refusals and recognition
failures, with per-device breakdown and the count over 19 km. GPS is allowed
only as the external reference, never inside the computation.

The full client capture protocol — synchronized sensor samples, exposure
bracketing, stationarity checks and per-phone calibration — is specified in
[CAPTURE_EVIDENCE.md](CAPTURE_EVIDENCE.md). The interface shows four outcome
states: stars not recognized; sky identified without sufficient direction
data; preliminary location; and a result with a measured uncertainty budget.

## Complete demo archive and test originals

All files needed for the local demo are available in this repository, including two credited original phone photographs and saved results. To reconstruct the complete ZIP from the size-limited parts under `release/`, run `python restore_release_archive.py`. It verifies the archive SHA-256 before saving `release/ZenithFix_Demo.zip`. Alternatively run the application directly from the repository after setup.

Test originals are in [near-zenith photo](navigation_runs/f85278b9eee34b6792903bb54e306ec7/original.jpg) and [55-degree tilted photo](navigation_runs/51e0d3e3c9914036a910dfab3fed4914/original.jpg). Their authorship and source are documented in `DEMO_README_RU.md`. They are published reference images and their metadata are preserved. Photo licensing is separate from the project's software licence.

## Training checkpoints

Historical `.pt` checkpoints are included under `runs/`. The latest published active-run weights are point-in-time snapshots; ongoing training on another computer may be further advanced.

Personal uploads, training logs and local caches are excluded from this public repository. The two credited public demo originals are included for reproducibility. Historical reports describe their original experiments and may use their authors' original language.

## ForgeHacks December 2026

See [FORGEHACKS_SUBMISSION.md](FORGEHACKS_SUBMISSION.md) for the Open Innovation pitch, demo script, reproducibility steps, and submission checklist. The latest navigation fit can reject isolated inconsistent star matches and reports accepted/rejected counts; this is **not** a measured improvement in geographic accuracy. The map also supports coordinate inspection and an optional latitude/longitude grid. Independent phone-photo validation remains necessary before making any accuracy claims.
