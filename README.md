# Zenith Fix

Experimental GPS-free star identification and celestial navigation prototype.

## Run on Windows

Create a Python virtual environment. Run `python restore_catalogue_db.py` to reconstruct the bundled tetra3 database. Install PyTorch appropriate for your CUDA setup, then install `requirements-navigation.txt`. Run `START_ZENITH_FIX.cmd` or `python navigation_app.py` and open http://127.0.0.1:8765/ . Run tests with `python -m pytest`.

The navigation app requires the Hipparcos catalogue at `data/catalogs/hipparcos_full.tsv` and the tetra3 database at `dependencies/tetra3/tetra3/data/default_database.npz`. See the accompanying catalogue provenance and tetra3 licence. The default detector is `weights/star_detector_best_step46000_test_2a9c693d.pt`.

The app does not read GPS coordinates for solving. A star match alone cannot establish location without an independently measured local vertical and UTC. Location estimates are experimental and unsuitable for emergency navigation. Original photos, personal metadata, training runs and local caches are excluded from this public repository.

## Training checkpoints

Historical `.pt` checkpoints are included under `runs/`. The active run's `last.pt` and validation candidate are point-in-time snapshots; ongoing training may have advanced since publication.
