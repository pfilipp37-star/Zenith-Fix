"""Run the fixed real-photo recognition set and record machine-readable results.

Each case runs in its own process with a hard time limit. Results are cached by
a fingerprint of the input pixels, solver code, weights and star database, so a
changed input is never served from the cache.

    python recognition_regression.py --label baseline
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / 'experiments/recognition_2026_12_27'
CODE = ('recognition_regression.py', 'zenith/plate.py', 'zenith/star_database.py', 'zenith/infer.py',
        'zenith/navigation.py', 'zenith/optical_refinement.py', 'dependencies/tetra3/tetra3/tetra3.py')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(case, photo):
    from zenith.plate import DEFAULT_WEIGHTS
    from zenith.star_database import restore_parts
    parts = [json.dumps(case, sort_keys=True), sha(photo), sha(DEFAULT_WEIGHTS), sha(restore_parts())]
    parts += [sha(ROOT / name) for name in CODE]
    return hashlib.sha256('|'.join(parts).encode()).hexdigest()


def prepare(case, folder):
    """Working PNG from the original file; transforms only build negative controls."""
    from zenith.plate import normalise_photo
    working = Path(folder) / 'working.png'
    metadata = normalise_photo(ROOT / case['path'], working)
    if case.get('transform'):
        with Image.open(working) as im:
            if case['transform'] == 'mirror':
                out = ImageOps.mirror(im)
            elif case['transform'] == 'bottom_half':
                out = im.crop((0, im.height // 2, im.width, im.height))
            else:
                raise ValueError(case['transform'])
        out.save(working)
    return working, metadata


def run_one(case, output):
    from zenith.plate import PlateSolveError, solve_photo
    with tempfile.TemporaryDirectory() as folder:
        working, metadata = prepare(case, folder)
        start = time.perf_counter()
        try:
            result = solve_photo(working, case['utc'], focal_35mm=case.get('focal_35mm'))
            keys = ('status', 'star_count', 'plate_rmse_arcsec', 'angular_rms_deg', 'plate_false_match_probability',
                    'pointing_ra_deg', 'pointing_dec_deg', 'fov_crop_deg', 'crop', 'distortion', 'detector',
                    'neural_candidates', 'rotation_camera_to_icrs', 'attempts')
            record = {k: result.get(k) for k in keys}
        except PlateSolveError as error:
            record = {'status': 'recognition_failed', 'attempts': error.attempts}
        record['seconds'] = round(time.perf_counter() - start, 1)
    Path(output).write_text(json.dumps(record))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--label', default='baseline')
    parser.add_argument('--only', nargs='*')
    parser.add_argument('--timeout', type=int, default=900)
    parser.add_argument('--one', nargs=2, metavar=('CASE_JSON', 'OUTPUT'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        run_one(json.loads(args.one[0]), args.one[1])
        return
    cases = json.loads((FOLDER / 'fixed_set.json').read_text())
    cache = ROOT / '.recognition_cache'
    cache.mkdir(exist_ok=True)
    report = FOLDER / f'{args.label}.json'
    rows = json.loads(report.read_text()) if report.exists() else {}
    for case in cases:
        if args.only and case['id'] not in args.only:
            continue
        original = ROOT / case['path']
        before = sha(original)
        if before != case['sha256']:
            raise ValueError(f"{case['id']}: original differs from the manifest")
        target = cache / f'{fingerprint(case, original)}.json'
        cached = target.exists()
        if not cached:
            command = [sys.executable, __file__, '--one', json.dumps(case), str(target)]
            try:
                subprocess.run(command, cwd=ROOT, timeout=args.timeout, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except subprocess.TimeoutExpired:
                rows[case['id']] = {'status': 'harness_timeout', 'seconds': args.timeout, 'kind': case['kind']}
                print(case['id'], 'harness_timeout', flush=True)
                continue
        record = json.loads(target.read_text())
        record.update(kind=case['kind'], original_unchanged=sha(original) == before)
        rows[case['id']] = record
        report.write_text(json.dumps(rows, indent=1))
        print(case['id'], record['status'], record.get('star_count'), record.get('plate_rmse_arcsec'),
              record.get('crop'), record['seconds'], 'cached' if cached else '', flush=True)


if __name__ == '__main__':
    main()
