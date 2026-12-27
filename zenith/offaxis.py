"""Recognise sky that lies outside the centre of a wide-angle photograph.

A crop away from the image centre is not a pinhole image about its own centre:
the lens axis stays in the middle of the frame. Each tile is therefore
re-projected into a virtual pinhole camera looking at the tile centre (a proper
rotation, so chirality and scale are preserved) and solved there. The matched
stars are then taken back to their ORIGINAL pixels, one physical camera is fitted
over the full frame, and that camera must predict catalogue stars which took no
part in solving. Virtual rays are never returned as camera rays.
"""
import numpy as np
from scipy.ndimage import label, median_filter
from scipy.optimize import least_squares
from scipy.spatial import cKDTree
from scipy.stats import binom

from .navigation import proper_rotation, robust_rotation, unit_rows

TILE_GRID = [(fx, fy) for fy in (.25, .5, .75) for fx in (.5, .25, .75)]
MIN_TILE_MATCHES = 10
MATCH_THRESHOLD = 1e-10
HELD_OUT_MIN_HITS = 8
HELD_OUT_MAX_P = 1e-6


def focal_from_35mm(width, height, focal_35mm):
    return float(np.hypot(width, height) * float(focal_35mm) / 43.2666153)


def tile_size(width, height, focal_35mm):
    """Virtual tile side in pixels, or None when tiles cannot help.

    Only wide lenses leave large areas outside the central crop; the database
    covers 10-30 degrees, so the tile must stay inside that range.
    """
    if focal_35mm is None or not 5 < float(focal_35mm) <= 40:
        return None
    focal = focal_from_35mm(width, height, focal_35mm)
    size = int(min(width, height, 1400, 2 * focal * np.tan(np.deg2rad(14))))
    if np.rad2deg(2 * np.arctan(size / (2 * focal))) < 12 or size > .6 * max(width, height):
        return None
    return size


def virtual_basis(centre_xy, image_size, focal):
    """Columns are the right/down/forward axes of the virtual camera."""
    h, w = image_size
    axis = np.array([(centre_xy[0] - w / 2) / focal, (centre_xy[1] - h / 2) / focal, 1.])
    axis /= np.linalg.norm(axis)
    right = np.array([1., 0., -axis[0] / axis[2]])
    right /= np.linalg.norm(right)
    return np.column_stack([right, np.cross(axis, right), axis])


def to_virtual(yx, image_size, focal, basis, size):
    h, w = image_size
    yx = np.asarray(yx, float).reshape(-1, 2)
    rays = np.column_stack([(yx[:, 1] - w / 2) / focal, (yx[:, 0] - h / 2) / focal, np.ones(len(yx))])
    v = rays @ basis
    return np.column_stack([focal * v[:, 1] / v[:, 2] + size / 2, focal * v[:, 0] / v[:, 2] + size / 2])


def fit_full_frame(yx, xyz, image_size, initial_fov_deg):
    """One pinhole (+ tetra3 radial distortion) camera for all matched stars."""
    from .plate import camera_rays

    # Drop gross outliers first: they would drag the camera parameters.
    _, _, keep = robust_rotation(camera_rays(yx, image_size, initial_fov_deg, 0.), xyz,
                                 threshold_deg=1.0, min_inliers=MIN_TILE_MATCHES)

    # Distortion is optimised as 1 + k: SciPy scales its finite-difference step
    # by the parameter value, and a step near k = 0 drowns in float32 noise.
    def residual(v):
        rays = camera_rays(yx, image_size, v[0], v[1] - 1)[keep]
        rotation, _ = proper_rotation(rays, xyz[keep])
        return np.rad2deg((rays @ rotation.T - xyz[keep])).ravel()

    fit = least_squares(residual, [initial_fov_deg, 1.], loss='soft_l1', f_scale=.05, diff_step=1e-4,
                        bounds=([initial_fov_deg * .85, .88], [initial_fov_deg * 1.15, 1.12]))
    fov, distortion = float(fit.x[0]), float(fit.x[1] - 1)
    rays = camera_rays(yx, image_size, fov, distortion)
    rotation, error, inliers = robust_rotation(rays, xyz, threshold_deg=.12, min_inliers=MIN_TILE_MATCHES)
    return fov, distortion, rays, rotation, error, np.flatnonzero(inliers)


def predict_pixels(vectors, rotation, image_size, fov_deg, distortion):
    """Full-image pixel positions (y, x) of sky vectors in front of the camera."""
    from tetra3.tetra3 import _distort_centroids

    h, w = image_size
    camera = vectors @ rotation
    focal = (w / 2) / np.tan(np.deg2rad(fov_deg) / 2)
    half_diagonal = np.hypot(w, h) / 2 / focal
    front = camera[:, 2] > 0
    projected = camera[front, :2] / camera[front, 2:3]
    front_index = np.flatnonzero(front)
    close = np.linalg.norm(projected, axis=1) < half_diagonal * 1.05
    projected, index = projected[close], front_index[close]
    yx = np.column_stack([projected[:, 1] * focal + h / 2, projected[:, 0] * focal + w / 2])
    if distortion and len(yx):
        yx = _distort_centroids(yx, image_size, distortion)
    return yx, index


def has_point_source(grey, y, x, radius=7):
    """A compact source within `radius` pixels, judged against the local sky."""
    y, x = int(round(y)), int(round(x))
    half = 20
    if not (half <= y < grey.shape[0] - half and half <= x < grey.shape[1] - half):
        return None
    patch = grey[y - half:y + half + 1, x - half:x + half + 1].astype(np.float32)
    smooth = median_filter(patch, size=3)
    flat = patch - median_filter(patch, size=11)
    noise = float(np.median(np.abs(flat - np.median(flat))) * 1.4826) + .5
    contrast = smooth - np.median(patch)
    window = contrast[half - radius:half + radius + 1, half - radius:half + radius + 1]
    peak = float(window.max())
    if peak < 5 * noise:
        return False
    blobs, _ = label(contrast > peak / 2)
    py, px = np.unravel_index(int(np.argmax(window)), window.shape)
    component = blobs[half - radius + py, half - radius + px]
    return bool(component) and int((blobs == component).sum()) <= 60


def held_out_check(grey, predicted_yx):
    """Compare hits at predicted star positions with hits at displaced positions."""
    offsets = [(dy, dx) for dy in (-47, 0, 47) for dx in (-47, 0, 47) if dy or dx]
    hits = tested = chance_hits = chance_tested = 0
    for y, x in predicted_yx:
        found = has_point_source(grey, y, x)
        if found is None:
            continue
        tested += 1
        hits += found
        for dy, dx in offsets:
            other = has_point_source(grey, y + dy, x + dx)
            if other is not None:
                chance_tested += 1
                chance_hits += other
    rate = (chance_hits + 1) / (chance_tested + 2)
    p_value = float(binom.sf(hits - 1, tested, rate)) if tested else 1.
    return {'predicted': tested, 'detected': int(hits), 'chance_rate': round(rate, 4),
            'p_value': p_value,
            'passed': bool(hits >= HELD_OUT_MIN_HITS and p_value < HELD_OUT_MAX_P and hits / max(tested, 1) > 3 * rate)}


def search_tiles(rgb, neural, solver, focal_35mm, attempts, progress=None, budget_ms=4000):
    """Solve off-axis tiles; return matched original pixels and catalogue ids."""
    import tetra3

    h, w = rgb.shape[:2]
    size = tile_size(w, h, focal_35mm)
    if size is None:
        return None
    focal = focal_from_35mm(w, h, focal_35mm)
    fov = float(np.rad2deg(2 * np.arctan(size / (2 * focal))))
    tree = cKDTree(neural) if len(neural) else None
    rmse_limit = 180 if len(neural) else 80
    stars, tiles = {}, []
    for number, (fx, fy) in enumerate(TILE_GRID):
        centre = (w * fx, h * fy)
        half = int(size * .75)
        x0, x1 = int(max(centre[0] - half, 0)), int(min(centre[0] + half, w))
        y0, y1 = int(max(centre[1] - half, 0)), int(min(centre[1] + half, h))
        if progress:
            progress(f'Searching off-centre sky: area {number + 1} of {len(TILE_GRID)}')
        spots = tetra3.get_centroids_from_image(rgb[y0:y1, x0:x1].mean(axis=2), sigma=3, min_area=4,
                                                max_area=250, max_axis_ratio=2.5, binary_open=True)
        native = spots + [y0, x0]
        if tree is not None and len(native):
            distance, _ = tree.query(native)
            native = native[distance <= (10 if len(neural) >= 6 else 14)]
        basis = virtual_basis(centre, (h, w), focal)
        virtual = to_virtual(native, (h, w), focal, basis, size)
        keep = np.all((virtual > 0) & (virtual < size), axis=1)
        virtual, native = virtual[keep][:80], native[keep][:80]
        attempt = {'size': size, 'centroid_mode': 'clean', 'region': [x0, y0], 'region_centred': False,
                   'proposal_mode': 'off_axis_virtual_camera', 'tile_centre': [fx, fy],
                   'photometric_sources': len(virtual)}
        attempts.append(attempt)
        if len(virtual) < MIN_TILE_MATCHES:
            continue
        result = solver.solve_from_centroids(virtual, (size, size), pattern_checking_stars=16,
                                             match_radius=.004, match_threshold=MATCH_THRESHOLD,
                                             solve_timeout=budget_ms, distortion=0, fov_estimate=fov,
                                             fov_max_error=3, return_matches=True)
        matches = result.get('Matches')
        attempt.update(solver_budget_ms=budget_ms, solver_elapsed_ms=float(result.get('T_solve') or 0.),
                       matches=None if matches is None else int(matches),
                       rmse_arcsec=None if result.get('RMSE') is None else float(result['RMSE']))
        if matches is None or matches < MIN_TILE_MATCHES or result['RMSE'] > rmse_limit:
            continue
        distance, index = cKDTree(virtual).query(np.asarray(result['matched_centroids']))
        for hip, position, gap in zip(result['matched_catID'], native[index], distance):
            if gap < .1:
                stars.setdefault(int(hip), position)
        tiles.append({'centre': [fx, fy], 'matches': int(matches), 'rmse_arcsec': float(result['RMSE']),
                      'false_match_probability': float(result['Prob'])})
        if len(tiles) == 3:
            break
    if not tiles:
        return None
    return {'ids': list(stars), 'yx': np.array([stars[k] for k in stars], float), 'tiles': tiles,
            'tile_fov_deg': fov}
