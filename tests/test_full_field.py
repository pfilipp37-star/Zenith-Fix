import copy
import numpy as np
from zenith.full_field import optical_rays,refinement_passes
from zenith.plate import camera_rays
from zenith.plate import candidate_crop_sizes


def test_full_frame_model_preserves_seed_crop_ray_convention():
    # Algebraic rays only, not generated photographs.
    size=1400;fov=28.;k=.01
    yx=np.array([[700,700],[350,500],[900,1000],[600,1100],[1050,600]],float)
    f=size/(2*np.tan(np.deg2rad(fov)/2))*(1-k)
    xy=yx[:,::-1]+[1316,812]
    rays=optical_rays(xy,[f,2016,1512,-4*k*f*f/size**2,0])
    assert np.allclose(rays,camera_rays(yx,(size,size),fov,k),atol=1e-7)


def test_optical_acceptance_requires_both_accuracy_and_axis_stability():
    folds=[{'stars':20,'fixed_centre_arcsec':100.,'free_centre_arcsec':75.,'axis_spread_deg':.01} for _ in range(5)]
    assert refinement_passes(folds,[2800,2010,1515,0,0],(4032,3024))
    unstable=copy.deepcopy(folds);unstable[2]['axis_spread_deg']=.04
    assert not refinement_passes(unstable,[2800,2010,1515,0,0],(4032,3024))
    worse=copy.deepcopy(folds);worse[0]['free_centre_arcsec']=200
    assert not refinement_passes(worse,[2800,2010,1515,0,0],(4032,3024))


def test_narrow_camera_uses_more_native_pixels_without_resizing():
    requested=(1400,1024,900,700)
    assert candidate_crop_sizes(4080,3072,24,requested)==requested
    narrow=candidate_crop_sizes(4080,3072,110,requested)
    assert narrow[:2]==(3072,2611)
    assert len(set(narrow))==len(narrow)
    assert max(narrow)<=3072


def test_gate_scales_to_another_camera_resolution():
    folds=[{'stars':20,'fixed_centre_arcsec':100.,'free_centre_arcsec':75.,'axis_spread_deg':.01} for _ in range(5)]
    assert refinement_passes(folds,[1400,1005,755,0,0],(2000,1500))
    assert not refinement_passes(folds,[1400,1200,755,0,0],(2000,1500))
def test_distortion_term_on_its_limit_is_never_accepted():
    from zenith.full_field import refinement_passes
    folds=[{'stars':20,'fixed_centre_arcsec':100.,'free_centre_arcsec':75.,'axis_spread_deg':.01} for _ in range(5)]
    assert not refinement_passes(folds,[2800,2010,1515,-.19,.4],(4032,3024))
    folds[3]['bound_reached']=True
    assert not refinement_passes(folds,[2800,2010,1515,0,0],(4032,3024))

