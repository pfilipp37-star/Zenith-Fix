from types import SimpleNamespace
from zenith.infer import model_for_image


def test_format_routing_uses_only_suffix_and_never_station_or_labels():
    frozen=object()
    model=SimpleNamespace(inference_config={'raw_expert_only':True},fallback_model=frozen)
    for path in ['never_seen_station.NEF','other_city.dng','new_camera.CR3']:
        assert model_for_image(model,path) is model
    for path in ['same_station.fits.gz','new_phone.jpg','unseen.TIFF']:
        assert model_for_image(model,path) is frozen
    universal=SimpleNamespace(inference_config={})
    assert model_for_image(universal,'camera.nef') is universal
