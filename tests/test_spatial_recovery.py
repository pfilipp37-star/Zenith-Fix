"""A virtual crop axis must never escape as a physical camera axis."""
import pytest
from zenith import spatial_recovery as spatial


def setup(monkeypatch,refined):
    class Image:
        size=(4032,3024)
        def __enter__(self):return self
        def __exit__(self,*args):pass
    monkeypatch.setattr(spatial.Image,'open',lambda p:Image())
    monkeypatch.setattr(spatial,'solve_photo',lambda *a,**kw:{'star_count':15})
    monkeypatch.setattr(spatial,'refine_plate',lambda *a,**kw:dict(refined))


@pytest.mark.parametrize('result',[
    {'projection_model':'full_native_radial_polynomial','full_field_refinement':{'status':'not_accepted'}},
    {'projection_model':'crop_camera','full_field_refinement':{'status':'accepted'}},
])
def test_unverified_or_virtual_geometry_cannot_be_used(monkeypatch,result):
    setup(monkeypatch,result)
    with pytest.raises(spatial.PlateSolveError):spatial.recover_spatial_plate('photo','utc',focal_35mm=24)


def test_only_verified_native_projection_can_return(monkeypatch):
    setup(monkeypatch,{'projection_model':'full_native_radial_polynomial','full_field_refinement':{'status':'accepted'}})
    result=spatial.recover_spatial_plate('photo','utc',focal_35mm=24)
    assert result['virtual_crop_camera'] is False
    assert result['coordinate_frame']=='full_native_camera_after_verified_reconstruction'
