"""Explain what the solver receives from a photograph, attempt by attempt.

Reports, for every centred crop and centroid mode: the noise estimate tetra3
uses, a foreground-resistant noise estimate, how many spots are extracted, how
many have neural support, and how many supported spots are lost because the
list is cut before the neural filter is applied. No solving, no GPS.

    python diagnose_recognition.py photo.jpg --output diagnosis.json
"""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import uniform_filter
from scipy.spatial import cKDTree

from zenith.image_io import read_rgb
from zenith.infer import detect
from zenith.plate import DEFAULT_WEIGHTS, candidate_crop_sizes, detector, normalise_photo

MODES = {'clean': (4, 250, 2.5, 80, True), 'sensitive': (3, 600, 4, 100, False)}


def noise_levels(crop):
    """tetra3 'global_root_square' sigma and a median-based sigma of one crop."""
    flat = crop.astype(np.float32)
    flat = flat - uniform_filter(flat, size=25)
    return float(np.sqrt(np.mean(flat ** 2))), float(np.median(np.abs(flat)) * 1.48)


def extract(crop, mode, sigma_mode='global_root_square', limit=None):
    import tetra3
    min_area, max_area, ratio, _, opening = MODES[mode]
    return tetra3.get_centroids_from_image(crop, sigma=3, min_area=min_area, max_area=max_area,
                                           max_axis_ratio=ratio, max_returned=limit,
                                           binary_open=opening, sigma_mode=sigma_mode)


def diagnose(photo):
    with tempfile.TemporaryDirectory() as folder:
        working = Path(folder) / 'working.png'
        metadata = normalise_photo(photo, working)
        with read_rgb(working) as im:
            rgb = np.asarray(im).copy()
        model = detector(str(DEFAULT_WEIGHTS.resolve()))
        found, _ = detect(working, model, device=next(model.parameters()).device.type)
    neural = np.asarray([[s['y'] + .5, s['x'] + .5] for s in found['stars']]).reshape(-1, 2)
    h, w = rgb.shape[:2]
    focal = metadata.get('focal_35mm')
    low, high = np.percentile(rgb, [1, 99.9])
    report = {'photo_sha256': hashlib.sha256(Path(photo).read_bytes()).hexdigest(), 'size': [w, h],
              'focal_35mm': focal, 'percentile_1': float(low), 'percentile_99_9': float(high),
              'neural_candidates': len(neural), 'crops': []}
    for size in candidate_crop_sizes(w, h, focal, (1400, 1024, 900, 700, 500, 400, 350)):
        x0, y0 = (w - size) // 2, (h - size) // 2
        crop = rgb[y0:y0 + size, x0:x0 + size].mean(axis=2)
        root, median = noise_levels(crop)
        row = {'size': size, 'sigma_root_square': round(root, 3), 'sigma_median_abs': round(median, 3),
               'noise_inflation': round(root / max(median, 1e-6), 2), 'modes': {}}
        if focal is not None and 5 < float(focal) < 500:
            diagonal = 43.2666153 * w / np.hypot(w, h)
            row['hinted_fov_deg'] = round(float(np.rad2deg(2 * np.arctan(size * diagonal / (2 * w * float(focal))))), 2)
        for mode in MODES:
            limit = MODES[mode][3]
            spots = extract(crop, mode)
            supported = np.zeros(len(spots), bool)
            if len(neural) and len(spots):
                distance, _ = cKDTree(neural).query(spots + [y0, x0])
                supported = distance <= (10 if len(neural) >= 6 else 14)
            row['modes'][mode] = {'spots': len(spots), 'limit': limit,
                                  'supported_within_limit': int(supported[:limit].sum()),
                                  'supported_total': int(supported.sum()),
                                  'spots_with_median_sigma': len(extract(crop, mode, 'global_median_abs'))}
        report['crops'].append(row)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('photo')
    parser.add_argument('--output')
    args = parser.parse_args()
    text = json.dumps(diagnose(args.photo), indent=1)
    if args.output:
        Path(args.output).write_text(text)
    else:
        print(text)


if __name__ == '__main__':
    main()
