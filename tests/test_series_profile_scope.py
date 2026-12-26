import copy
import numpy as np
import pytest
from solve_with_series_profile import calibrated_up,require_native_geometry


def example():
    metadata={'model':'iPhone 17 Pro','focal_35mm':24,'exif_orientation':'1',
              'width':4032,'height':3024,'apple_acceleration_vector':[.03,.02,.999]}
    profile={'model':'iPhone 17 Pro','focal_35mm':24,'gps_used_for_fit':False,
             'nominal_camera_to_calibrated_camera':np.eye(3).tolist()}
    return metadata,profile


def test_nominal_axes_and_unit_length():
    metadata,profile=example();up=calibrated_up(metadata,profile)
    assert np.allclose(up,np.array([.02,.03,.999])/np.linalg.norm([.02,.03,.999]))


@pytest.mark.parametrize('change',[{'model':'iPhone 16 Pro Max'}, {'focal_35mm':48},
                                  {'exif_orientation':'6'}, {'width':3024,'height':4032}])
def test_profile_does_not_transfer_to_another_camera_or_rotation(change):
    metadata,profile=example();metadata.update(change)
    with pytest.raises(ValueError):calibrated_up(metadata,profile)


def test_reflection_and_reference_fitted_profile_are_rejected():
    metadata,profile=example();profile['nominal_camera_to_calibrated_camera']=(-np.eye(3)).tolist()
    with pytest.raises(ValueError):calibrated_up(metadata,profile)


def test_unstable_and_virtual_camera_axes_do_not_produce_calibrated_locations():
    for plate in [{}, {'projection_model':'full_native_radial_polynomial',
                       'full_field_refinement':{'status':'not_accepted'}},
                      {'projection_model':'full_native_radial_polynomial',
                       'full_field_refinement':{'status':'accepted'},'virtual_crop_camera':True}]:
        with pytest.raises(ValueError):require_native_geometry(plate)
    require_native_geometry({'projection_model':'full_native_radial_polynomial',
                             'full_field_refinement':{'status':'accepted'}})
    metadata,profile=example();profile['gps_used_for_fit']=True
    with pytest.raises(ValueError):calibrated_up(metadata,profile)
