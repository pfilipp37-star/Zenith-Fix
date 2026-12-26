"""Catalogue-coordinate checks with real Astropy; no generated images."""
import warnings
import numpy as np
import pytest
from astropy.coordinates import SkyCoord
from astropy.time import Time
from astropy import units as u
from zenith import star_database as database


def catalogue():
    return np.array([[1,10,20,5,100,-50], [2,359.999,89.99,5,1000,-6000],
                     [3,0,-89.9,5,-200,300]],float)


def test_motion_near_both_poles_matches_astropy(monkeypatch):
    rows=catalogue();monkeypatch.setattr(database,'load_hipparcos',lambda:rows)
    table=np.zeros((3,6));result=database.propagate_to_epoch(table,[1,2,3],2025.)
    for row,prediction in zip(rows,result):
        star=SkyCoord(ra=row[1]*u.deg,dec=row[2]*u.deg,pm_ra_cosdec=row[4]*u.mas/u.yr,
            pm_dec=row[5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'))
        with warnings.catch_warnings():
            warnings.simplefilter('ignore');expected=star.apply_space_motion(new_obstime=Time(2025.,format='jyear'))
        got=SkyCoord(ra=prediction[0]*u.rad,dec=prediction[1]*u.rad)
        assert got.separation(expected).arcsec<.05
    assert np.allclose(np.linalg.norm(result[:,2:5],axis=1),1)
    assert np.array_equal(table,np.zeros((3,6)))


def test_unknown_ids_are_preserved_and_bad_dimensions_rejected(monkeypatch):
    monkeypatch.setattr(database,'load_hipparcos',catalogue)
    table=np.ones((2,6));result=database.propagate_to_epoch(table,[1,999],2025.)
    assert np.array_equal(result[1],table[1])
    with pytest.raises(ValueError):database.propagate_to_epoch(table,[1],2025.)
    with pytest.raises(ValueError):database.propagate_to_epoch(table,[1,2],float('nan'))
