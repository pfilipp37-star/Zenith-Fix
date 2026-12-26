"""Regression checks for robust star matching with false detections."""
import numpy as np
import pytest
from zenith.navigation import robust_rotation


def test_recovers_rotation_with_thirty_percent_false_correspondences():
    rng = np.random.default_rng(42)
    a = rng.normal(size=(20, 3))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    angle = np.deg2rad(37)
    rotation = np.array([[np.cos(angle), -np.sin(angle), 0],
                         [np.sin(angle), np.cos(angle), 0],
                         [0, 0, 1]])
    b = a @ rotation.T
    b[14:] = rng.normal(size=(6, 3))
    b[14:] /= np.linalg.norm(b[14:], axis=1, keepdims=True)
    recovered, residual, inliers = robust_rotation(a, b, threshold_deg=0.1)
    assert inliers.sum() == 14
    assert np.allclose(recovered, rotation, atol=1e-6)
    assert np.max(residual[inliers]) < 1e-4


def test_rejects_unrelated_star_fields():
    rng = np.random.default_rng(7)
    a = rng.normal(size=(18, 3))
    b = rng.normal(size=(18, 3))
    a /= np.linalg.norm(a, axis=1, keepdims=True)
    b /= np.linalg.norm(b, axis=1, keepdims=True)
    with pytest.raises(ValueError, match='Insufficient geometrically consistent'):
        robust_rotation(a, b, threshold_deg=0.1)
