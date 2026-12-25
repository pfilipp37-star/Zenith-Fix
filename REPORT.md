# Zenith Fix — Technical Report

Generated: 2026-12-22 13:11:57 UTC. Measurements below were recorded locally during the original experiment. **Result: a trained, testable research prototype; reliable automatic geographic positioning has not been demonstrated.** Later code changes are documented separately in Git history.

## Data provenance and verification

- 62,251 image files were technically checked (full decode, dimensions, SHA-256); zero decode failures. This is not a comprehensive visual review.
- 62,126 ASI frames (2112 × 2048) from 29 stations on June 20, 2022 were quarantined; their presence does not establish suitability for star training. Two exact duplicates were flagged and excluded from the working selection, with original copies retained.
- All 14 supplied ZIP archives matched their published size and checksum; originals were preserved.
- Original-resolution ASI images and small archives were extracted. The 6.05 GB ceilometer NetCDF/plot archive remained compressed to conserve GPU storage.
- Of 138 PDF image cards, 113 had a publisher file or candidate and 25 lacked a recovered original. Candidate counts do not equal verified training images.
- 82 original ASCal JPEGs (4056 × 3040) were restored and checked against SHA256SUMS, alongside RAW/TIFF from other sources. PDF previews, screenshots, and a 1400 × 1050 phone export were excluded from training.
- Source links, licenses, authors, dates, locations, and unresolved usage restrictions were recorded. Model weights were trained only on ASCal CC BY 4.0, from random initialization.

## Dataset split and annotations

| Split | Images | Catalogue-derived star labels | Independent source |
|---|---:|---:|---|
| Train | 82 indexed; 49 with supervised pixels | 10,990 | ASCal / ZRO, Spain; 14 nights, one camera |
| Validation | 1 | 650 | Liverpool SkyCamA, La Palma; separate camera/site/date |
| Test | 1 | 871 | DFN Forrest, Australia; Nikon D810 NEF 7380 × 4928 |

Labels are provisional source catalogue matches ("silver"), not exhaustively hand-verified ground truth. Training retained unambiguous initial matches within 1 px, altitude at least 15°, and V magnitude at most 5. Thirty-three ASCal frames had no supervised loss after filtering; unlabeled pixels were **not** treated as negatives.

Explicitly reviewed negative background: 105,500 train pixels in one image; 51,200 validation pixels; 102,400 test pixels. All other pixels had mask=0. Repeating checked background tiles balances batches but does not create independent examples.

Aircraft, satellites, sensor noise, clouds, and artificial lights have separate annotation fields, but verified examples and complete masks are insufficient for trustworthy class-specific metrics. Unverified streaks were not labeled as aircraft or satellites.

Train/validation/test groups were separated by location, capture, and verified duplicates; all ZRO nights remained in training. dHash only flagged candidates for duplicate review. City and phone photographs were excluded from this training set, so performance on them is unknown.

## Training and compute

- Custom StarNet/U-Net: **118,913 parameters**, random seed 20261222, masked BCE. Unreviewed pixels produce zero gradient (tested).
- PyTorch 2.8.0+cu128; RTX 4060 Laptop GPU; CUDA 12.8; float16 autocast + GradScaler; AdamW; learning rate 0.001.
- Original-resolution coverage using 512 × 512 tiles, overlap 128; edge and corner coverage checked on 37 × 29, 1025 × 769, and 4056 × 3040.
- A 30-step speed sample took 15.38 s; cold first batch 13.52 s; median later batch 0.04288 s (two tiles), about 46.6 tiles/s.
- Peak PyTorch allocation: 2,832.8 MiB (2.77 GiB). Batch 4 reached 3,360.8 MiB without a steady-state speed benefit; batch 2 was selected.
- Two full epochs: 4,108 steps, 243.42 s. Batch loss is **not** a full-image accuracy metric.

| Epoch | Steps | Mean batch loss | Median batch loss |
|---|---:|---:|---:|
| 1 | 2054 | 0.0115892 | 0.0004506 |
| 2 | 2054 | 0.0015527 | 0.0000618 |

Discrete nvidia-smi samples showed approximately 70–87% GPU utilization and 72–77 °C during steady training; these are not continuous telemetry.

## Independent image evaluation

Threshold 0.5; 3-original-pixel matching tolerance; one-to-one correspondences. Validation selected the epoch; test was evaluated once after selection. **Recall is measured against available catalogue labels only, not against all actual stars.**

| Split | Matched / labeled | Label recall | All proposals | Errors in checked background | Unreviewed proposals | Median error | Runtime |
|---|---:|---:|---:|---:|---:|---:|---:|
| Validation (selected epoch) | 645 / 650 | 99.23% | 8,696 | 8 | 8,043 | 0.728 px | 0.757 s |
| Test | 826 / 871 | 94.83% | 275,555 | 193 | 274,536 | 1.939 px | 9.503 s |

Epoch 1 was selected. On validation, epoch 2 produced 98.00% label recall, 57 checked-background errors, and 12,073 candidates; epoch 1 produced 99.23%, 8, and 8,696 respectively. Intermediate checkpoints were retained.

**Critical limitation:** On test, 274,536 of 275,555 proposals were outside checked negative regions and unmatched to available labels; they may contain both real unlabeled stars and false positives. There were 193 confirmed errors in checked noise. Low training loss did not solve this issue. Full-image precision, F1, AP, phone/city generalization, and statistically robust uncertainty were not established: validation and test each contained only one image.

## Navigation and integration

The `ZenithFixDetector` adapter was tested on a real FITS image at native resolution. At the time of this original report, the existing application source was not available locally, so its UI/backend were not integrated during that experiment. **This historical statement does not describe the later GitHub application, which now contains a Flask backend and English web interface.**

The astronomical module uses identified catalogue stars, UTC, calibrated camera rays, and independent camera/vertical orientation. It does not accept GPS as a location prior. Without an independently known vertical, it cannot establish a geographic position. An Astropy round-trip mathematical test is not a real-world geolocation accuracy measurement.

**Geographic error: unknown (`null`).** Independent IMU/gravity measurements, lens projection/distortion calibration, verified mid-exposure UTC, and held-out reference coordinates are required for an actual benchmark. ASCal station orientation fitted using known site coordinates cannot independently validate reverse geolocation.

## Next steps

1. Fully review real-sky regions across multiple cameras/sites, including negatives such as hot pixels, cloud, glare, streetlights, and aircraft/satellite trails supported by temporal evidence.
2. Collect original-resolution, licensed single-exposure phone photos. Phone night mode often stacks frames; downscaled exports are inadequate.
3. Build independent nights, sites, urban environments, and phone-camera examples for both validation and testing.
4. Obtain verified UTC, independent orientation measurements, and reference coordinates **only for evaluation**, then report median/p90 geographic error and failure rate.

## Storage and artifacts

Working data including downloaded archives: 20.038 GB (18.662 GiB), below 24 GB and 24 GiB. Free space at report generation: 8.64 GiB. User-provided ZIP originals remained separately preserved; a checked installation wheel was deleted with official SHA-256 retained.

- Prototype checkpoint: `weights/star_detector_prototype.pt` (490,661 bytes); SHA-256 `1897d8b22a2e1c7ee8a707ce05f41117aed0ab59e7fb4475debf2b5a0734d524`. All 118,913 parameters changed from initialization.
- Training continuation: `runs/prototype/last.pt`; initialization, epoch_001, epoch_002, JSONL and runtime logs also saved. Resume was tested from step 30 to 35, restoring optimizer/scaler/RNG.
- `manifest.csv` tracks photo provenance, SHA-256, dimensions, source, license, time/site and exclusions; `annotations/` stores points and sparse masks; `reports/` and `audit/` store metrics, checksums and logs.
- `watch.py` reports checked image counts, epoch, loss, runtime, GPU and free space.

Sources: [ASCal](https://zenodo.org/records/23764194), [Eye2Sky](https://zenodo.org/records/12804613), [Eye2Sky format](https://eye2sky.de/data/data_description/), [DFN](https://zenodo.org/records/5763497), [Liverpool SkyCam](https://telescope.livjm.ac.uk/SkyCam/). Other file-specific terms are recorded in the manifest; quarantined or restricted files were not used for training.

## Unrecovered PDF image cards

Preview images were not substituted for originals. Some links returned 403/404 or network errors; others pointed to a dataset/gallery without an unambiguous source frame. Details and RAW candidates are preserved in audit logs. Recovery work remains incomplete.

Card numbers: 1, 2, 4, 7, 8, 16, 17, 18, 20, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 40, 41, 42, 52, 56.
