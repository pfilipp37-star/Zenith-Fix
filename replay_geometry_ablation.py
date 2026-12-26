"""Replay real-photo saved blind seeds with actual Astropy; score only after saving predictions.

This is a known-photo regression, not an independent accuracy benchmark.
No neural identification is rerun by this script. Use the live application for that.
"""
import json, sys, tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'dependencies/tetra3'))
import zenith.full_field as ff
from zenith.navigation import solve_from_gravity, unit_rows
from zenith.calibration import apple_metadata_up
from benchmark_geolocation import distance_km

PHOTOS = {'near_zenith': 'f85278b9eee34b6792903bb54e306ec7',
          'tilted_55': '51e0d3e3c9914036a910dfab3fed4914'}
AIR = dict(pressure_hpa=1010., temperature_c=10.)


def refine_and_capture(image, seed):
    original = ff.fit_projection
    calls = []
    def spy(xy, xyz, initial, **kw):
        out = original(xy, xyz, initial, **kw)
        if kw.get('weights') is not None:
            calls.append((xy, xyz, kw['weights'], kw['free_centre'], out))
        return out
    ff.fit_projection = spy
    try:
        plate = ff.refine_plate(image, seed)
    finally:
        ff.fit_projection = original
    n = plate['full_field_refinement']['psf_catalogue_associations']
    finals = {free: [c for c in calls if c[3] == free and len(c[0]) == n][-1]
              for free in (True, False)}
    return plate, finals


def locate(rays, plate, up, **air):
    return solve_from_gravity(rays, plate['ra_deg'], plate['dec_deg'], plate['utc'], up,
        orientation_source='apple_documented_nominal_axes', **air)


def predict():
    out = {}
    with tempfile.TemporaryDirectory() as folder:
        for name, ident in PHOTOS.items():
            state = json.loads((ROOT/'navigation_runs'/ident/'status.json').read_text(encoding='utf-8'))
            work = Path(folder)/(name+'.png')
            with Image.open(ROOT/'navigation_runs'/ident/'original.jpg') as im:
                ImageOps.exif_transpose(im).convert('RGB').save(work)
            seed = state['result']['plate']
            up = unit_rows(apple_metadata_up(state['metadata']))
            row = {'variants': {'blind_seed': locate(seed['camera_rays'], seed, up),
                               'blind_seed+refraction': locate(seed['camera_rays'], seed, up, **AIR)}}
            plate, finals = refine_and_capture(work, seed)
            row['optics'] = plate['full_field_refinement']
            row['variants']['deployed'] = locate(plate['camera_rays'], plate, up)
            row['variants']['deployed+refraction'] = locate(plate['camera_rays'], plate, up, **AIR)
            for free, label in ((True, 'full_free_centre'), (False, 'full_fixed_centre')):
                xy, xyz, _, _, (p, _, _) = finals[free]
                stub = {'ra_deg': np.degrees(np.arctan2(xyz[:,1],xyz[:,0])) % 360,
                        'dec_deg': np.degrees(np.arcsin(xyz[:,2])), 'utc': seed['utc']}
                row['variants'][label] = locate(ff.optical_rays(xy, p), stub, up)
                row['variants'][label+'+refraction'] = locate(ff.optical_rays(xy, p), stub, up, **AIR)
            out[name] = row
            print(name, 'predicted; optical gate:', row['optics']['status'], flush=True)
    return out


def score_reference():
    records = json.loads((ROOT/'release/ADAPTIVE_OPTICS_LIVE_CHECK.json').read_text(encoding='utf-8'))
    return {r['baseline_id']: r['reference'] for r in records}


def main():
    target = ROOT/'geometry_ablation'
    target.mkdir(exist_ok=True)
    predictions = predict()
    (target/'predictions.json').write_text(json.dumps(predictions, indent=2), encoding='utf-8')
    predictions = json.loads((target/'predictions.json').read_text(encoding='utf-8'))
    reference = score_reference()
    table = {name: {variant: distance_km(r['latitude'], r['longitude'], *reference[PHOTOS[name]])
                   for variant, r in row['variants'].items()} for name, row in predictions.items()}
    (target/'external_scores_km.json').write_text(json.dumps(table, indent=2), encoding='utf-8')
    print(json.dumps(table, indent=2), flush=True)


if __name__ == '__main__':
    main()
