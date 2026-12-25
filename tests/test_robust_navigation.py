"""Regression tests for robust celestial attitude estimation."""
import numpy as np
import pytest
from zenith.navigation import robust_rotation, proper_rotation


def _directions():
    raw=np.array([[1.,0.,1.],[0.,1.,1.],[-1.,0.,1.],[0.,-1.,1.],
                  [.7,.4,1.],[-.4,.8,1.],[.6,-.9,1.],[.3,.7,1.]])
    return raw/np.linalg.norm(raw,axis=1,keepdims=True)


def test_one_false_catalogue_match_is_rejected():
    rays=_directions()
    target=rays.copy()
    target[3]=np.array([0.,0.,-1.])
    rotation,residual,mask=robust_rotation(rays,target)
    assert mask.sum()==7
    assert not mask[3]
    assert np.max(residual[mask])<1e-4
    assert np.allclose(rotation,np.eye(3),atol=1e-5)


def test_clean_match_keeps_all_stars():
    rays=_directions()
    rotation,residual,mask=robust_rotation(rays,rays)
    assert mask.all()
    assert np.max(residual)<1e-4


def test_bad_matches_cannot_be_claimed_as_precise():
    rays=_directions()
    target=np.roll(rays,3,axis=0)
    with pytest.raises(ValueError):
        robust_rotation(rays,target,threshold_deg=.01)
