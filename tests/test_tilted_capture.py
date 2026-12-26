import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from zenith.calibration import calibrated_vertical
from zenith.navigation import solve_from_gravity

def test_android_si_gravity_and_capture_binding():
    r=dict(platform='android',photo_sha256='photo',utc='2024-11-03T02:47:39Z',sensor_to_camera=np.eye(3).tolist(),gravity_m_s2=[0,8.4957,4.905],axis_alignment_source='independent_camera_calibration',stationary=True)
    up,bounds=calibrated_vertical(r,'photo',r['utc'])
    assert np.allclose(up,[0,np.sqrt(3)/2,.5],atol=1e-4)
    assert bounds==[None,None,None]
    with pytest.raises(ValueError):calibrated_vertical(r,'wrong-photo',r['utc'])
    with pytest.raises(ValueError):calibrated_vertical(r,'photo','2024-11-03T02:48:39Z')
    r['axis_alignment_source']='assumed'
    with pytest.raises(ValueError):calibrated_vertical(r,'photo',r['utc'])

def test_known_vertical_allows_nonhorizontal_camera():
    # Pure functional geometry test, not a real-photo accuracy claim.
    rays=np.array([[0,0,1],[.1,0,1],[0,.1,1],[-.2,.1,1],[.2,-.1,1],[-.1,-.2,1]],float)
    rays/=np.linalg.norm(rays,axis=1)[:,None]
    ra=np.degrees(np.arctan2(rays[:,1],rays[:,0]))%360
    dec=np.degrees(np.arcsin(rays[:,2]))
    utc='2024-11-03T02:47:39Z';up=np.array([0,0,1.])
    base=solve_from_gravity(rays,ra,dec,utc,up,orientation_source='accelerometer_capture')
    rotation=Rotation.from_euler('x',60,degrees=True).as_matrix()
    tilted=solve_from_gravity(rays@rotation.T,ra,dec,utc,rotation@up,orientation_source='accelerometer_capture')
    assert abs(base['latitude']-tilted['latitude'])<1e-8
    assert abs(base['longitude']-tilted['longitude'])<1e-8
