from pathlib import Path
import numpy as np
import pytest
from zenith.plate import solve_photo,PlateSolveError


@pytest.mark.parametrize('matches,rmse',[(9,10.),(10,81.)])
def test_strict_fallback_rejects_insufficient_or_inaccurate_matches(monkeypatch,matches,rmse):
    # Real local source; no photographs are generated for this functional test.
    source=Path(__file__).resolve().parents[1]/'capture_series/search_20261226/p0_00.jpg'
    if not source.exists():pytest.skip('Real published source fixture is not bundled')
    import tetra3
    from zenith import plate
    monkeypatch.setattr(tetra3,'get_centroids_from_image',lambda *a,**k:np.array([[100+i*30,100+i*20] for i in range(12)],float))
    class Solver:
        def solve_from_centroids(self,*a,**k):
            assert k['match_threshold']==1e-10
            return {'Matches':matches,'RMSE':rmse}
    monkeypatch.setattr(plate,'solver_at_epoch',lambda year:Solver())
    with pytest.raises(PlateSolveError):
        solve_photo(source,'2024-02-05T04:19:42.593Z',allow_contrast=False,focal_35mm=23,_catalogue_only=True)

