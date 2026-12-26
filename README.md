# Zenith Fix

Current local demo is documented in [DEMO_README_RU.md](DEMO_README_RU.md). Adaptive full-image optical refinement reduced the tilted iPhone example's external EXIF-reference error from 27.43 km to 21.34 km; the near-zenith example remains 25.92 km because its unstable refinement is rejected. The tilted example expands 23 blind-seed matches to 408 catalogue-guided PSF associations. These are previously inspected regression examples, not an independent estimate of generalization accuracy. See [ADAPTIVE_OPTICS.md](ADAPTIVE_OPTICS.md). Run `START_ZENITH_FIX.cmd` to reuse this laptop's environment, or `SETUP_ZENITH_FIX.cmd` for a new environment.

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

## Complete demo archive and test originals

All files needed for the local demo are available in this repository, including two credited original phone photographs and saved results. To reconstruct the complete ZIP from the size-limited parts under `release/`, run `python restore_release_archive.py`. It verifies the archive SHA-256 before saving `release/ZenithFix_Demo.zip`. Alternatively run the application directly from the repository after setup.

Test originals are in [near-zenith photo](navigation_runs/f85278b9eee34b6792903bb54e306ec7/original.jpg) and [55-degree tilted photo](navigation_runs/51e0d3e3c9914036a910dfab3fed4914/original.jpg). Their authorship and source are documented in `DEMO_README_RU.md`. They are published reference images and their metadata are preserved. Photo licensing is separate from the project's software licence.

## Training checkpoints

Historical `.pt` checkpoints are included under `runs/`. The latest published active-run weights are point-in-time snapshots; ongoing training on another computer may be further advanced.

Personal uploads, training logs and local caches are excluded from this public repository. The two credited public demo originals are included for reproducibility. Historical reports describe their original experiments and may use their authors' original language.

## ForgeHacks December 2026

See [FORGEHACKS_SUBMISSION.md](FORGEHACKS_SUBMISSION.md) for the Open Innovation pitch, demo script, reproducibility steps, and submission checklist. The latest navigation fit can reject isolated inconsistent star matches and reports accepted/rejected counts; this is **not** a measured improvement in geographic accuracy. The map also supports coordinate inspection and an optional latitude/longitude grid. Independent phone-photo validation remains necessary before making any accuracy claims.
