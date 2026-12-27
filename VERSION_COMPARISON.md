# Same-input version comparison — v10 stability work

The mainline recognition pipeline must not silently change results between
versions. Every change to recognition behaviour must be compared with the
previous version **on the same input files**, as required by the
reproducibility protocol.

## Procedure

1. Check out the old version and the new version side by side.
2. Run `python compare_saved_inputs.py <output.json>` in both checkouts; it
   replays the saved demo originals through `normalise_photo` → `solve_photo`
   → `apple_metadata_up` → `solve_from_gravity` with their saved capture UTC.
3. Compare star counts, angular RMS and coordinates bit-for-bit.

## Result (2026-12-27, main `7ac7c274` vs the stability branch, corrected)

Environment: CPU-only sandbox, upstream `default_database.npz`, frozen detector
weights `star_detector_best_step46000_test_2a9c693d.pt`
(SHA-256 `2a9c693d…69a96`), identical inputs.

A first pairwise run exposed that the branch had **silently re-applied the
relaxed neural-mode gates** (match radius 0.005 deg, RMSE 240 arcsec) and
**reverted the tangent-vector proper-motion propagation** (validated against
Astropy, near-pole safe) to a naive per-coordinate form. With those changes,
7 of 13 same-input plates differed from main. After restoring the frozen
mainline gates and the tangent-vector form (and the near-pole epoch test that
guards it), the full thirteen-photo comparison is:

**All 13 plates bit-identical to main** — status, star counts, angular RMS
and the fitted rotations. Inputs: eleven published iPhone 17 Pro series
originals (SHA-256 verified) plus the two historical control originals, full
detector + blind catalogue matching, run afresh in both checkouts. Raw
evidence: `release/STABILITY_V10_REPRODUCTION.json`. The previously published
two-photo comparison table was therefore incomplete and its
"strictly additive" claim was false until this fix; it is retained below
for the record.

| Photo | Version | Stars | Angular RMS (°) | Latitude | Longitude |
|---|---|---|---|---|---|
| `f85278b9…` (near zenith) | main | 21 | 0.0147630 | 40.578932 | -74.432886 |
| `f85278b9…` | stability branch | 21 | 0.0147630 | 40.578932 | -74.432886 |
| `51e0d3e3…` (tilted 55°) | main | 21 | 0.0118389 | 40.239245 | -74.326825 |
| `51e0d3e3…` | stability branch | 21 | 0.0118389 | 40.239245 | -74.326825 |

Note: these two checkpoints are the published demo originals; their older
saved results in `navigation_runs/` were produced with a locally rebuilt
`zenith_database.npz` and full-field refinement, so they differ slightly and
are not the comparison baseline. Known-photo regressions are not independent
accuracy validation.

## Ongoing rule

Repeat this comparison for every future version that touches
`zenith/plate.py`, `zenith/navigation.py`, `zenith/full_field.py`,
`zenith/star_database.py` or the weights, before merging. The
`run_manifest.json` files written by every app run (photo SHA-256, code
fingerprint, weights SHA-256, database fingerprint) make the comparison
mechanical: `python frozen_evaluation.py diff --old … --new …`.
