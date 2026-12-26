# Time-current star database

The plate solver used to rely on the unmodified upstream tetra3 database: stars brighter than magnitude 7, positions propagated to epoch 2023, 8,818 verification stars. Two effects made the "Several recognition strategies were attempted, but no reliable star-catalogue match was found" rejection more common than it needs to be:

1. **Epoch drift.** The database star table is static. Photographs are taken years later; for stars with fast proper motion the verifier match can fail even though the pattern hash still matches.
2. **Sparse coverage.** At magnitude 7 the pattern grid has holes in star-poor sky regions, and only ~8.8k stars are available for verification.

## What changed

* **`dependencies/tetra3/tetra3/data/zenith_database.npz`** (built by `build_star_database.py`):
  * built from the bundled `data/catalogs/hipparcos_full.tsv` — no external catalogue download;
  * star positions propagated to the build epoch (2026.98);
  * magnitude limit 8.0 → the pattern grid is filled completely and 16,810 verification stars (vs 8,818) are available for matching;
  * `pattern_largest_edge` stored, which speeds up every solve;
  * multiscale 10–30 deg FOV range, same pattern tolerance (`pattern_max_error` 0.005) as the upstream default.
* **`zenith/star_database.py`**: restores the database from its parts, and `solver_at_epoch(year)` re-propagates the verifier star table to the photograph's capture year (linear Hipparcos proper motion, epoch 1991.25, same convention as `tetra3.generate_database`). The pattern hashes are untouched: their binned edge ratios change by orders of magnitude less than `pattern_max_error`. Solvers are cached per year, so the refresh costs one pass over ~17k stars.
* **`zenith/plate.py`** robustness changes (all failure-path only; accepted-solution geometry is unchanged and still gated by the RANSAC rotation fit):
  * if the neural detector proposes fewer than six stars, photometric centroids are no longer discarded outright — they are accepted near any proposal with a wider radius (`neural_support: relaxed` is recorded in the attempts log);
  * when an EXIF focal length hint exists, a late **hint-free retry** of the largest crops runs after every hinted attempt fails, so one wrong focal length cannot end recognition;
  * the strict catalogue-only fallback now retries the three largest crops (was two);
  * solver budgets raised (4 s hinted / 9 s unhinted, first attempt 12 s);
  * neural-mode plate RMSE gate relaxed 180→240 arcsec and verifier match radius 0.004→0.005 deg; the strict catalogue-only thresholds (80 arcsec, 0.004 deg, minimum 10 stars) are unchanged.

## Verification

* Synthetic pinhole frames at seven pointings (including near the pole, 10 deg FOV with 19 sources, and capture years 2024 and 2030 that exercise the epoch refresh): 7/7 solved, pointing recovered to <0.01 deg.
* All six bundled real iPhone photographs solve end-to-end with the new pipeline (23–28 s each, CPU), with pointing consistent with the previously saved solutions.
* The strict catalogue-only fallback also solves the near-zenith reference photo (27 stars, RMSE 41").
* Test suite: 106 passed, 4 pre-existing failures (missing local fixtures, unchanged from before).

## Rebuilding

```bash
python build_star_database.py --split          # current epoch, magnitude 8.0
python build_star_database.py --epoch 2030.0 --magnitude 8.5 --split
```

Generation takes a few minutes and about 2 GB of RAM, and writes the
`.npz` plus `zenith_database.npz.partXX` / `zenith_database.sha256` under
`dependencies/tetra3/tetra3/data/`. Until the file exists, `zenith/star_database.py`
uses the upstream default database — the per-year epoch refresh then works on that
table instead, so nothing breaks before the first build.


## Current merge qualification

The verification section above records upstream-reported experiments. This merge does not claim to have reproduced those real-photo timings or to have completed a new local database build. See QUALITY_WORK_STATUS.md for actual checks. The local merge retains primary 180-arcsecond RMSE and 0.004 match-radius gates while preserving epoch-aware loading, sparse-proposal handling and hint-free retries. Near-pole proper motion is propagated in tangent-vector coordinates and checked against Astropy. No new geographic accuracy claim follows from a deeper catalogue alone.
