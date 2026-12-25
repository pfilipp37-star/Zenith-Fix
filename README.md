# Zenith Fix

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

Run tests with `python -m pytest`. Read `ZENITH_MODE.md` for the capture protocol and detailed limitations.

## Training checkpoints

Historical `.pt` checkpoints are included under `runs/`. The latest published active-run weights are point-in-time snapshots; ongoing training on another computer may be further advanced.

Original photos, personal metadata, training logs and local caches are excluded from this public repository. Historical reports describe their original experiments and may use their authors' original language.

## ForgeHacks December 2026

See [FORGEHACKS_SUBMISSION.md](FORGEHACKS_SUBMISSION.md) for the Open Innovation pitch, demo script, reproducibility steps, and submission checklist. The latest navigation fit can reject isolated inconsistent star matches and reports accepted/rejected counts; this is **not** a measured improvement in geographic accuracy. The map also supports coordinate inspection and an optional latitude/longitude grid. Independent phone-photo validation remains necessary before making any accuracy claims.
