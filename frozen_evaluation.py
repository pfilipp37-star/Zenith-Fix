"""Frozen-prediction evaluation protocol and honest statistics.

Correct order of a defensible accuracy measurement:

  1. Freeze the code, weights, star database and calibration.
  2. Run and SAVE the predictions (this file, subcommand `predict`).
  3. Only then open the reference coordinates and score (`score`).
  4. Report every attempt, including refusals and recognition failures.

GPS is allowed only in step 3 as the external reference; it never enters the
computation itself. Once a photo's reference has been opened, that photo
becomes development material — a new convincing measurement needs new
held-out photos.

Commands:
  python frozen_evaluation.py predict --runs navigation_runs/<id> [...] --output predictions.json
  python frozen_evaluation.py score --predictions predictions.json --reference reference.json --output report.json
  python frozen_evaluation.py diff --old predictions_v9.json --new predictions_v10.json
"""
import argparse
import json
import math
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from zenith.plate import normalise_photo, solve_photo, PlateSolveError  # noqa: E402
from zenith.navigation import solve_from_gravity  # noqa: E402
from zenith.calibration import calibrated_vertical, apple_metadata_up  # noqa: E402
from zenith import provenance  # noqa: E402

THRESHOLD_KM = 19.0


def haversine_km(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _load_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _atomic_json(path, payload):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + '.' + uuid.uuid4().hex + '.partial')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(target)


def predict(args):
    """Phase A of the protocol: solve frozen inputs and save predictions."""
    runs = [Path(p) for p in args.runs]
    if not runs:
        raise SystemExit('Provide at least one saved run folder with the original photo.')
    predictions = {
        'schema': 'zenith-fix-predictions/1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'protocol': 'predictions_frozen_before_reference_coordinates_opened',
        'threshold_km': THRESHOLD_KM,
        'gps_used_in_computation': False,
        'code_version': provenance.code_version(),
        'star_database': provenance.star_database_fingerprint(),
        'entries': [],
    }
    for folder in runs:
        originals = sorted(folder.glob('original.*'))
        if not originals:
            raise SystemExit(f'{folder}: no original photo found.')
        status = folder / 'status.json'
        job = _load_json(status) if status.exists() else {}
        utc = args.utc or job.get('utc')
        if not utc:
            raise SystemExit(f'{folder}: no capture UTC. Pass --utc or reuse a run that has one.')
        photo = originals[0]
        digest = job.get('photo_sha256')
        working = folder / 'frozen_working.png'
        entry = {'run': folder.name, 'photo_sha256': digest, 'utc': utc, 'phase': 'sky_identification'}
        try:
            metadata = normalise_photo(photo, working)
            plate = solve_photo(working, utc, focal_35mm=metadata.get('focal_35mm'))
            entry.update(star_count=plate['star_count'],
                         inlier_star_count=plate.get('star_count'),
                         plate_rmse_arcsec=plate.get('plate_rmse_arcsec'),
                         detector=plate.get('detector'),
                         weights_sha256=plate.get('weights_sha256'),
                         recognition='sky_identified')
            gravity = args.gravity and json.loads(Path(args.gravity).read_text(encoding='utf-8'))
            if gravity is not None and gravity.get('photo_sha256') == entry['photo_sha256']:
                up, bounds, quality = calibrated_vertical(gravity, entry['photo_sha256'], utc)
                solution = solve_from_gravity(plate['camera_rays'], plate['ra_deg'], plate['dec_deg'],
                                              utc, up, orientation_source='accelerometer_capture',
                                              orientation_error_deg=bounds[0], utc_error_s=bounds[1],
                                              camera_alignment_error_deg=bounds[2])
                entry.update(phase='geolocation', latitude=solution['latitude'],
                            longitude=solution['longitude'],
                            estimated_radius_m=solution.get('estimated_radius_m'),
                            orientation_source='accelerometer_capture')
            else:
                entry.update(phase='sky_identification',
                             refusal_reason='No capture-time gravity evidence for this photo.')
        except (PlateSolveError, ValueError, OSError) as error:
            entry.update(recognition='failed', refusal_reason=str(error)[:400])
        predictions['entries'].append(entry)
        print(f"{folder.name}: {entry.get('recognition')}"
              f"{' -> ' + str(entry.get('latitude')) if 'latitude' in entry else ''}")
    _atomic_json(args.output, predictions)
    print(f'Predictions frozen and saved to {args.output}. '
          'Reference coordinates may now be opened for scoring.')
    return predictions


def score(args):
    """Phase B of the protocol: open references, compute errors including failures."""
    predictions = _load_json(args.predictions)
    if predictions.get('schema') != 'zenith-fix-predictions/1':
        raise SystemExit('Unsupported predictions file.')
    reference = _load_json(args.reference)
    entries = predictions['entries']
    attempts = len(entries)
    sky_identified = [e for e in entries if e.get('recognition') == 'sky_identified']
    located = [e for e in entries if 'latitude' in e]
    errors = []
    scored = []
    over_threshold = 0
    for entry in located:
        key = entry.get('photo_sha256') or entry['run']
        truth = reference.get(key) or reference.get(entry['run'])
        if truth is None:
            scored.append({**entry, 'error_km': None, 'reference': None,
                           'note': 'No reference coordinate available.'})
            continue
        error_km = haversine_km(entry['latitude'], entry['longitude'],
                                truth['latitude'], truth['longitude'])
        errors.append(error_km)
        over_threshold += error_km > THRESHOLD_KM
        scored.append({**entry, 'error_km': round(error_km, 3),
                       'reference': {'latitude': truth['latitude'], 'longitude': truth['longitude'],
                                     'source': truth.get('source', 'unspecified'),
                                     'measured_by': truth.get('measured_by', 'unspecified')}})
    errors_sorted = sorted(errors)
    median = errors_sorted[len(errors_sorted) // 2] if errors else None
    report = {
        'schema': 'zenith-fix-evaluation-report/1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'predictions_file': str(Path(args.predictions).name),
        'reference_file': str(Path(args.reference).name),
        'protocol': 'references opened only after predictions were frozen',
        'code_source_fingerprint': (predictions.get('code_version') or {}).get('source_fingerprint'),
        'statistics': {
            'attempts': attempts,
            'sky_identified': len(sky_identified),
            'sky_recognition_rate': round(len(sky_identified) / attempts, 4) if attempts else None,
            'located': len(located),
            'located_with_error_reference': len(errors),
            'location_rate': round(len(located) / attempts, 4) if attempts else None,
            'refusals': attempts - len(located),
            'refusal_reasons': [e.get('refusal_reason') for e in entries if 'latitude' not in e],
            'median_error_km': round(median, 3) if median is not None else None,
            'max_error_km': round(max(errors), 3) if errors else None,
            'min_error_km': round(min(errors), 3) if errors else None,
            'over_threshold_count': over_threshold,
            'threshold_km': THRESHOLD_KM,
            'per_result': scored,
            'per_device': _per_device(scored, entries),
        },
    }
    _atomic_json(args.output, report)
    _print_statistics(report)
    return report


def _per_device(scored, entries):
    devices = {}
    for entry in entries:
        device = entry.get('device') or 'unknown'
        devices.setdefault(device, {'attempts': 0, 'located': 0, 'errors': []})
        devices[device]['attempts'] += 1
        if 'latitude' in entry:
            devices[device]['located'] += 1
    for row in scored:
        if row.get('error_km') is None:
            continue
        device = row.get('device') or 'unknown'
        devices[device]['errors'].append(row['error_km'])
    summary = {}
    for device, data in devices.items():
        errors = data['errors']
        summary[device] = {
            'attempts': data['attempts'], 'located': data['located'],
            'located_with_error_reference': len(errors),
            'median_error_km': round(sorted(errors)[len(errors) // 2], 3) if errors else None,
            'max_error_km': round(max(errors), 3) if errors else None,
            'over_threshold_count': sum(e > THRESHOLD_KM for e in errors),
        }
    return summary


def _print_statistics(report):
    s = report['statistics']
    print(f"Attempts: {s['attempts']}  sky identified: {s['sky_identified']}  located: {s['located']}  refusals: {s['refusals']}")
    print(f"Median error: {s['median_error_km']} km  Max error: {s['max_error_km']} km  over {THRESHOLD_KM} km: {s['over_threshold_count']}")
    for device, data in s['per_device'].items():
        print(f"  {device}: {data['located']}/{data['attempts']} located, median {data['median_error_km']} km")


def diff(args):
    """Compare two prediction sets on the same input photos (item 1 discipline)."""
    old, new = _load_json(args.old), _load_json(args.new)
    def index(payload):
        return {(e.get('photo_sha256') or e['run']): e for e in payload['entries']}
    old_index, new_index = index(old), index(new)
    shared = sorted(set(old_index) & set(new_index))
    if not shared:
        raise SystemExit('The two prediction files share no common photos; nothing to compare.')
    rows = []
    for key in shared:
        a, b = old_index[key], new_index[key]
        row = {'photo_sha256': key,
               'old': {k: a.get(k) for k in ('star_count', 'latitude', 'longitude', 'recognition', 'refusal_reason')},
               'new': {k: b.get(k) for k in ('star_count', 'latitude', 'longitude', 'recognition', 'refusal_reason')}}
        if 'latitude' in a and 'latitude' in b:
            row['moved_km'] = round(haversine_km(a['latitude'], a['longitude'],
                                                 b['latitude'], b['longitude']), 3)
        rows.append(row)
    comparison = {
        'schema': 'zenith-fix-version-comparison/1',
        'old_fingerprint': (old.get('code_version') or {}).get('source_fingerprint'),
        'new_fingerprint': (new.get('code_version') or {}).get('source_fingerprint'),
        'same_code_version': (old.get('code_version') or {}).get('source_fingerprint')
                              == (new.get('code_version') or {}).get('source_fingerprint'),
        'old_weights': old.get('weights_sha256'), 'new_weights': new.get('weights_sha256'),
        'shared_photos': len(shared),
        'only_in_old': sorted(set(old_index) - set(new_index)),
        'only_in_new': sorted(set(new_index) - set(old_index)),
        'rows': rows,
    }
    _atomic_json(args.output, comparison)
    for row in rows:
        print(f"{row['photo_sha256'][:12]}: {row['old']} -> {row['new']} moved {row.get('moved_km')} km")
    print(f'Comparison saved to {args.output}.')
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('predict', help='Freeze predictions before references are opened')
    p.add_argument('--runs', nargs='+', required=True)
    p.add_argument('--utc', default=None, help='Capture UTC override for all photos')
    p.add_argument('--gravity', default=None, help='Capture-evidence JSON for geolocation')
    p.add_argument('--output', required=True)
    p.set_defaults(func=predict)
    s = sub.add_parser('score', help='Open references and score frozen predictions')
    s.add_argument('--predictions', required=True)
    s.add_argument('--reference', required=True)
    s.add_argument('--output', required=True)
    s.set_defaults(func=score)
    d = sub.add_parser('diff', help='Compare two prediction sets on the same inputs')
    d.add_argument('--old', required=True)
    d.add_argument('--new', required=True)
    d.add_argument('--output', required=True)
    d.set_defaults(func=diff)
    args = parser.parse_args()
    args.func(args)


if __name__ == '__main__':
    main()
