"""Low-altitude refraction must not yield an overconfident radius."""
import numpy as np
from zenith.navigation import solve_from_gravity


def test_low_elevation_disables_unvalidated_radius():
    rays=np.array([[0,0,1],[.1,0,1],[0,.1,1],[-.2,.1,1],
                   [.2,-.1,1],[-.1,-.2,1],[1,0,.1]],float)
    rays/=np.linalg.norm(rays,axis=1)[:,None]
    ra=np.degrees(np.arctan2(rays[:,1],rays[:,0]))%360
    dec=np.degrees(np.arcsin(rays[:,2]))
    result=solve_from_gravity(rays,ra,dec,'2024-11-03T02:47:39Z',
        np.array([0,0,1.]),orientation_source='accelerometer_capture',
        orientation_error_deg=.1,utc_error_s=.1,camera_alignment_error_deg=.1)
    assert result['minimum_star_elevation_deg']<15
    assert result['low_elevation_refraction_warning'] is True
    assert result['atmospheric_refraction_corrected'] is False
    assert result['estimated_radius_m'] is None
    assert result['radius_kind']=='withheld_low_elevation_refraction'
