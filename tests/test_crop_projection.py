import numpy as np
from zenith.crop_projection import tangent_centroids,native_centroids


def test_off_axis_centroids_round_trip_without_resampling_pixels():
    original=np.array([[400,400],[700,700],[950,650],[500,1000]],float)
    virtual,context=tangent_centroids(original,origin=(2016,0),size=1400,
        image_size=(4032,3024),focal_35mm=24)
    assert len(virtual)==len(original)
    assert np.allclose(native_centroids(virtual,context),original+[0,2016],atol=1e-10)
    assert np.allclose(context['rotation'].T@context['rotation'],np.eye(3))
    assert np.isclose(np.linalg.det(context['rotation']),1)
