"""Build a time-current, denser tetra3 star database from the bundled Hipparcos catalogue.

The shipped tetra3 default database was generated at epoch 2023 from stars
brighter than magnitude 7.0. This script rebuilds an equivalent multiscale
(10-30 degree) lost-in-space database directly from data/catalogs/hipparcos_full.tsv
with:
  * star positions propagated by proper motion to the requested epoch (default:
    the current year, so pattern geometry follows time instead of drifting),
  * a deeper magnitude limit so the pattern grid is filled more completely,
  * more verification stars per field of view,
  * largest-edge storage for faster solving.

No external catalogue download is required: the same bundled TSV that feeds
zenith.star_catalog is converted into the pipe-delimited hip_main.dat layout
that tetra3.generate_database expects.
"""
import argparse
import hashlib
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TETRA_PKG = ROOT / 'dependencies/tetra3/tetra3'
TETRA_DATA = TETRA_PKG / 'data'
SOURCE = ROOT / 'data/catalogs/hipparcos_full.tsv'
TARGET = TETRA_DATA / 'zenith_database.npz'
PART_SIZE = 45_000_000


def load_rows():
    import csv

    with SOURCE.open(encoding='utf-8-sig') as handle:
        lines = [r for r in handle if r.strip() and not r.startswith('#')]
    rows = []
    for row in csv.DictReader(lines, delimiter='\t'):
        try:
            values = [float(row[k]) for k in ('HIP', 'RAICRS', 'DEICRS', 'Vmag', 'pmRA', 'pmDE')]
        except (ValueError, TypeError, KeyError):
            continue
        if all(abs(v) < 1e30 for v in values):
            rows.append(values)
    if len(rows) < 100000:
        raise ValueError('The bundled Hipparcos catalogue is incomplete')
    return rows


def write_hip_main_dat(rows, destination):
    """Write the pipe-delimited fields tetra3 reads from hip_main.dat."""
    with destination.open('w') as out:
        for hip, ra, dec, mag, pmra, pmde in rows:
            out.write(f'Z|{int(hip)}||| |{mag}| | |{ra}|{dec}| | |{pmra}|{pmde}|\n')


def build(epoch, magnitude, pattern_stars, verification_stars, max_fov, min_fov,
          save_largest_edge=True, range_dec=None):
    sys.path.insert(0, str(ROOT / 'dependencies/tetra3'))
    import tetra3

    synthetic = TETRA_PKG / 'hip_main.dat'
    if synthetic.exists():
        raise SystemExit(f'Remove the existing {synthetic} first')
    write_hip_main_dat(load_rows(), synthetic)
    try:
        solver = tetra3.Tetra3(load_database=None)
        temporary_target = TARGET.with_name('zenith_database.building.npz')
        started = time.perf_counter()
        kwargs = {}
        if range_dec is not None:
            kwargs['range_dec'] = range_dec
        solver.generate_database(
            max_fov=max_fov, min_fov=min_fov, star_catalog='hip_main',
            pattern_stars_per_fov=pattern_stars,
            verification_stars_per_fov=verification_stars,
            star_max_magnitude=magnitude,
            epoch_proper_motion=epoch,
            save_largest_edge=save_largest_edge,
            save_as=str(temporary_target), **kwargs)
        temporary_target.replace(TARGET)
        print(f'Generation took {time.perf_counter() - started:.0f} s')
    finally:
        synthetic.unlink(missing_ok=True)


def split_parts():
    if not TARGET.exists():
        raise SystemExit('Build the database first')
    for old in sorted(TETRA_DATA.glob('zenith_database.npz.part*')):
        old.unlink()
    digest = hashlib.sha256()
    with TARGET.open('rb') as src:
        index = 0
        while True:
            chunk = src.read(PART_SIZE)
            if not chunk:
                break
            part = TETRA_DATA / f'zenith_database.npz.part{index:02d}'
            part.write_bytes(chunk)
            digest.update(chunk)
            print(f'wrote {part.name} ({part.stat().st_size} bytes)')
            index += 1
    (TETRA_DATA / 'zenith_database.sha256').write_text(digest.hexdigest() + '\n')
    print('sha256', digest.hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--epoch', type=float, default=None,
                        help='proper-motion epoch for star positions (default: current year)')
    parser.add_argument('--magnitude', type=float, default=8.0,
                        help='faintest apparent magnitude kept in the database')
    parser.add_argument('--pattern-stars', type=int, default=10)
    parser.add_argument('--verification-stars', type=int, default=40)
    parser.add_argument('--max-fov', type=float, default=30.0)
    parser.add_argument('--min-fov', type=float, default=10.0)
    parser.add_argument('--range-dec', type=float, nargs=2, default=None,
                        help='restrict to a declination band (timing test only)')
    parser.add_argument('--split', action='store_true',
                        help='split the built database into GitHub-sized parts')
    args = parser.parse_args()
    epoch = args.epoch
    if epoch is None:
        from datetime import datetime

        now = datetime.utcnow()
        epoch = now.year + (now.timetuple().tm_yday / 366.0)
    build(epoch, args.magnitude, args.pattern_stars, args.verification_stars,
          args.max_fov, args.min_fov, range_dec=args.range_dec)
    if args.split:
        split_parts()

