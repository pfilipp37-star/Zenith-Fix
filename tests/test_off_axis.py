import numpy as np
import pytest

from zenith import offaxis
from zenith.navigation import unit_rows
from zenith.plate import camera_rays

SIZE = (3024, 4032)
FOCAL = offaxis.focal_from_35mm(4032, 3024, 24)


def rotation_about(axis, angle):
    k = unit_rows(np.array([axis], float))[0]
    cross = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * cross @ cross


@pytest.mark.parametrize('centre', [(1008, 756), (3024, 756), (2016, 2268)])
def test_virtual_camera_is_a_rotation_that_keeps_chirality(centre):
    basis = offaxis.virtual_basis(centre, SIZE, FOCAL)
    assert np.allclose(basis.T @ basis, np.eye(3), atol=1e-12)
    assert np.linalg.det(basis) == pytest.approx(1)
    at_centre = offaxis.to_virtual([[centre[1], centre[0]]], SIZE, FOCAL, basis, 1400)
    assert at_centre[0] == pytest.approx([700, 700])
    right = offaxis.to_virtual([[centre[1], centre[0] + 50]], SIZE, FOCAL, basis, 1400)[0]
    assert right[1] > 700 and abs(right[0] - 700) < 5


def test_full_frame_fit_returns_inlier_indices_and_rejects_outliers():
    rng = np.random.default_rng(1)
    yx = rng.uniform((100, 100), (1500, 3900), (30, 2))
    truth = rotation_about((1, 2, 3), .7)
    xyz = camera_rays(yx, SIZE, 71.6, .01) @ truth.T
    xyz[:3] = xyz[3:6]
    fov, distortion, _, rotation, _, inliers = offaxis.fit_full_frame(yx, xyz, SIZE, 72.)
    assert sorted(inliers) == list(range(3, 30))
    assert fov == pytest.approx(71.6, abs=.05) and distortion == pytest.approx(.01, abs=.002)
    predicted, index = offaxis.predict_pixels(xyz[inliers], rotation, SIZE, fov, distortion)
    assert len(index) == len(inliers)
    assert np.abs(predicted - yx[inliers]).max() < 2


def test_held_out_check_needs_sources_where_predicted():
    rng = np.random.default_rng(2)
    grey = rng.normal(40, 2, (600, 800))
    stars = [(y, x) for y in range(80, 560, 90) for x in range(80, 760, 110)]
    for y, x in stars:
        grey[y - 1:y + 2, x - 1:x + 2] += 60
    assert offaxis.held_out_check(grey, stars)['passed']
    assert not offaxis.held_out_check(grey, [(y + 23, x + 31) for y, x in stars])['passed']


@pytest.mark.parametrize('focal_35mm', [None, 3, 121])
def test_tiles_are_only_used_for_known_wide_lenses(focal_35mm):
    assert offaxis.tile_size(4032, 3024, focal_35mm) is None


def test_main_iphone_camera_gets_tiles():
    assert offaxis.tile_size(4032, 3024, 24) == 1394 or offaxis.tile_size(4032, 3024, 24) == 1400
