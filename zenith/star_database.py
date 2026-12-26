"""Time-aware star database: restores, epochs and loads the Zenith Fix catalogue.

The bundled tetra3 pattern database is static, but real photographs are taken
years after the epoch its star positions were propagated to. This module keeps
the pattern hashes (whose edge-ratio tolerance is far coarser than proper
motion) and re-propagates the verification star table to the capture year, so
catalogue positions always follow the photograph in time.

Two databases are supported, in order of preference:
  * zenith_database.npz  - rebuilt from the bundled Hipparcos catalogue with a
    current proper-motion epoch, magnitude 8.0 depth and denser verification
    (see build_star_database.py), stored in GitHub-sized parts;
  * default_database.npz - the unmodified upstream tetra3 database.

The proper-motion refresh uses the same linear propagation convention as
tetra3.generate_database (Hipparcos epoch 1991.25, ICRS, pmRA includes the
cos(dec) factor) and is applied to the star table only, in memory, once per
capture year.
"""
import csv
import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
TETRA_DATA = ROOT / 'dependencies/tetra3/tetra3/data'
DATABASES = (
    ('zenith_database.npz', 'zenith_database.npz.part', 'zenith_database.sha256'),
    ('default_database.npz', 'default_database.npz.part', 'default_database.sha256'),
)
HIPPARCOS_EPOCH = 1991.25


def restore_parts():
    """Reassemble the first available database from its GitHub-sized parts."""
    for name, prefix, checksum in DATABASES:
        target = TETRA_DATA / name
        if target.exists():
            return target
        parts = sorted(TETRA_DATA.glob(prefix + '*'))
        if not parts:
            continue
        temporary = target.with_suffix('.partial')
        digest = hashlib.sha256()
        with temporary.open('wb') as out:
            for part in parts:
                data = part.read_bytes()
                digest.update(data)
                out.write(data)
        expected = (TETRA_DATA / checksum).read_text().strip()
        if digest.hexdigest() != expected:
            temporary.unlink()
            raise ValueError(f'Database checksum mismatch for {name}')
        temporary.replace(target)
        return target
    raise FileNotFoundError('No star database found; run restore_catalogue_db.py')


def load_hipparcos():
    """HIP, RA (deg), Dec (deg), Vmag, pmRA (mas/yr), pmDE (mas/yr) as arrays."""
    path = ROOT / 'data/catalogs/hipparcos_full.tsv'
    with path.open(encoding='utf-8-sig') as handle:
        lines = [r for r in handle if r.strip() and not r.startswith('#')]
    rows = []
    for row in csv.DictReader(lines, delimiter='\t'):
        try:
            values = [int(row['HIP'])] + [float(row[k]) for k in ('RAICRS', 'DEICRS', 'Vmag', 'pmRA', 'pmDE')]
        except (ValueError, TypeError, KeyError):
            continue
        if all(np.isfinite(x) for x in values):
            rows.append(values)
    if len(rows) < 100000:
        raise ValueError('The bundled Hipparcos catalogue is incomplete')
    return np.asarray(rows, float)


def propagate_to_epoch(star_table, ids, epoch):
    """Re-propagate database star positions to a new proper-motion epoch.

    star_table columns are (ra_rad, dec_rad, x, y, z, magnitude) in the tetra3
    layout. Positions are recomputed from the bundled catalogue positions and
    proper motions; pattern hashes are untouched because their binned edge
    ratios are not regenerated here. Large epoch changes require a rebuilt
    pattern index and real-image validation.
    """
    if not np.isfinite(epoch):raise ValueError('Invalid catalogue epoch')
    updated=np.array(star_table,copy=True)
    identifiers=np.asarray(ids).ravel()
    if updated.ndim!=2 or updated.shape[1]<6 or len(identifiers)!=len(updated):
        raise ValueError('Star table and catalogue identifiers do not match')
    catalogue=load_hipparcos();lookup={int(row[0]):row[1:] for row in catalogue}
    replaced=0;years=float(epoch)-HIPPARCOS_EPOCH
    for index,hip in enumerate(identifiers):
        row=lookup.get(int(hip))
        if row is None:continue
        ra,dec=np.deg2rad(row[:2]);cos_dec=np.cos(dec);sin_dec=np.sin(dec)
        position=np.array([cos_dec*np.cos(ra),cos_dec*np.sin(ra),sin_dec])
        east=np.array([-np.sin(ra),np.cos(ra),0.])
        north=np.array([-sin_dec*np.cos(ra),-sin_dec*np.sin(ra),cos_dec])
        # Tangent-vector propagation avoids dividing by cos(dec), so proper
        # motion is not silently discarded within six degrees of a pole.
        motion=np.deg2rad(years/3.6e6)*(row[3]*east+row[4]*north)
        vector=position+motion;vector/=np.linalg.norm(vector)
        updated[index,0]=np.arctan2(vector[1],vector[0])%(2*np.pi)
        updated[index,1]=np.arctan2(vector[2],np.hypot(vector[0],vector[1]))
        updated[index,2:5]=vector;replaced+=1
    if replaced==0:raise ValueError('No database stars were found in the bundled catalogue')
    return updated



@lru_cache(maxsize=8)
def solver_at_epoch(year):
    """A tetra3 solver whose star table is propagated to the capture year."""
    import tetra3

    solver = tetra3.Tetra3(load_database=str(restore_parts()))
    database_epoch = float(solver.database_properties['epoch_proper_motion'])
    if abs(year - database_epoch) > 1.0:
        solver._star_table = propagate_to_epoch(solver.star_table, solver.star_catalog_IDs, float(year))
    return solver


@lru_cache(maxsize=1)
def default_solver():
    import tetra3

    return tetra3.Tetra3(load_database=str(restore_parts()))

