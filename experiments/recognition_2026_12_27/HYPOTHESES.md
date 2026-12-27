# Pre-registered hypotheses (written after the baseline failure of case C, before any experiment)

Observed baseline: case C (real frame, sky + trees + house) ends in
"Several recognition strategies were attempted..." after 45 attempts and 542 s.

## H1 - the sky that can be recognised is outside every searched region
* Claim: all attempts use centred crops; the usable star field lies elsewhere.
* Experiment: solve off-axis tiles of the same frame through a virtual pinhole
  camera (tile centre = virtual axis), matched pixels mapped back to the original.
* Expected: at least one tile reaches >= 8 matches, RMSE <= 180 arcsec,
  match threshold 1e-10, match_radius 0.004 (no gate is relaxed).
* Accept: after a full-frame camera fit, catalogue stars NOT used for solving
  coincide with detected sources far more often than at shifted positions.
* Limits: 15 minutes, 2 GB.

## H2 - solve_timeout is not enforced
* Claim: tetra3 checks the deadline only between image patterns, so one pattern
  with many catalogue candidates overruns (observed: 72 s on a 9 s budget).
* Experiment: check the deadline inside the catalogue-candidate loop.
* Expected: solver_elapsed_ms <= budget + 1 s on every attempt.
* Accept: identical solutions on the frames that solve today.
* Limits: 15 minutes.
