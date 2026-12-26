# Training annotations and manifests

The repository includes 576 annotation JSON and manifest CSV files in the compressed `archives/training_metadata.zip.part*` parts. Run `python restore_training_metadata.py` to verify the SHA-256 and restore them. Existing local files are preserved. The archive was prepared from the project's earlier annotation snapshot. It is not a new annotation pass or new training run.

Reference latitude/longitude/GPS columns were omitted from the public CSV copies. Original local manifests were not modified. Star coordinates, image hashes, splits, source links and annotation records remain in the archive. Original training photographs and the Python environment are not inside this metadata archive. Fetching the training images requires their documented sources and applicable permissions/licences. Unknown pixels remain unlabelled.

The `weights/` model files and historical `runs/` checkpoints are kept in the repository. The website uses the frozen, tested `weights/star_detector_best_step46000_test_2a9c693d.pt` by default. Later historical checkpoints are not automatically substituted for that tested model.
