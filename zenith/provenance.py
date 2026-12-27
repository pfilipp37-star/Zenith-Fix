"""Reproducibility: version, fingerprints and a traceable manifest per run.

Every analysis result must be traceable to:
  * which original photo was processed (SHA-256);
  * which code version and weights produced it;
  * which star database and calibration were applied;
  * how many stars matched and which geometry checks passed;
  * whether coordinates were computed;
  * where the reference position for error evaluation came from.

Manifests are plain JSON so a saved run can be audited months later, and a
new code version can be compared with a previous one on the very same inputs.
No GPS field is ever read or recorded here.
"""
import hashlib
import json
import os
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / 'zenith'
MANIFEST_NAME = 'run_manifest.json'

# Files that define the behaviour of a run. Changes elsewhere (reports,
# submissions) must not silently alter recognition results.
TRACKED_CODE = (
    'zenith/navigation.py', 'zenith/plate.py', 'zenith/calibration.py',
    'zenith/series_calibration.py', 'zenith/full_field.py', 'zenith/optical_refinement.py',
    'zenith/star_database.py', 'zenith/star_catalog.py', 'zenith/infer.py', 'zenith/model.py',
    'zenith/image_io.py', 'zenith/android_metadata.py', 'zenith/uncertainty.py',
    'zenith/capture_evidence.py', 'zenith/provenance.py', 'zenith/tiles.py', 'zenith/splits.py',
    'navigation_app.py',
)


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def code_version():
    """Commit identity when git is available, plus a content fingerprint.

    The content fingerprint hashes the tracked source files themselves, so a
    modified working tree is always distinguishable from a clean checkout even
    without git metadata (for example in a released ZIP).
    """
    files = {}
    combined = hashlib.sha256()
    for relative in TRACKED_CODE:
        path = ROOT / relative
        if not path.exists():
            continue
        digest = _sha256_file(path)
        files[relative] = digest
        combined.update(digest.encode('ascii'))
    version = {
        'source_fingerprint': combined.hexdigest(),
        'tracked_files': files,
        'python': platform.python_version(),
        'platform': platform.platform(),
    }
    try:
        version['git_commit'] = subprocess.run(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True,
            text=True, timeout=5, check=True).stdout.strip()
        status = subprocess.run(['git', 'status', '--porcelain', '--', *TRACKED_CODE],
                                cwd=ROOT, capture_output=True, text=True, timeout=5, check=True).stdout
        version['git_tracked_files_dirty'] = bool(status.strip())
        describe = subprocess.run(['git', 'describe', '--tags', '--always'],
                                  cwd=ROOT, capture_output=True, text=True, timeout=5)
        if describe.returncode == 0:
            version['git_describe'] = describe.stdout.strip()
    except (OSError, subprocess.SubprocessError, FileNotFoundError):
        version['git_commit'] = None
    return version


def weights_fingerprint(weights_path):
    """SHA-256 of detector weights; None when the file is absent."""
    if not weights_path:
        return None
    path = Path(weights_path)
    if not path.exists():
        return None
    return {'path': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
            'sha256': _sha256_file(path), 'bytes': path.stat().st_size}


def star_database_fingerprint():
    """Which catalogue database a run would load, with its checksum.

    The active database is the same file restore_parts() selects, so this
    describes exactly the recognition behaviour of the run.
    """
    from .star_database import DATABASES, TETRA_DATA
    for name, prefix, checksum in DATABASES:
        target = TETRA_DATA / name
        if target.exists():
            return {'file': name, 'sha256': _sha256_file(target),
                    'bytes': target.stat().st_size}
        parts = sorted(TETRA_DATA.glob(prefix + '*'))
        if parts:
            expected = (TETRA_DATA / checksum).read_text().strip()
            digest = hashlib.sha256()
            for part in parts:
                digest.update(part.read_bytes())
            return {'file': name + ' (assembled from parts)', 'sha256': digest.hexdigest(),
                    'parts_sha256': expected, 'assembled': False}
    return None


def environment_versions():
    """Best-effort dependency versions that can change numerical results."""
    versions = {}
    for module in ('numpy', 'scipy', 'astropy', 'torch', 'PIL', 'tetra3'):
        try:
            imported = __import__(module)
            versions[module] = getattr(imported, '__version__', 'unknown')
        except Exception:
            versions[module] = 'not_installed'
    return versions


def _atomic_write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.partial')
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, path)


def build_manifest(*, photo_sha256, utc, weights_path=None, phase, status,
                   orientation_source=None, calibration=None, plate=None,
                   solution=None, reference_position=None, failure_reason=None,
                   photo_file=None):
    """Assemble the manifest describing one analysis run.

    phase: 'sky_identification' or 'geolocation'. The manifest never contains
    a GPS reading; a reference position may be attached later, during external
    evaluation, together with its human-readable provenance.
    """
    plate = plate or {}
    solution = solution or {}
    weights = weights_fingerprint(weights_path)
    if weights is None and plate.get('weights_sha256'):
        weights = {'sha256': plate['weights_sha256'], 'source': 'recorded_in_sky_solution'}
    manifest = {
        'schema': 'zenith-fix-run-manifest/1',
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'code_version': code_version(),
        'environment': environment_versions(),
        'weights': weights,
        'star_database': star_database_fingerprint(),
        'photo': {'sha256': photo_sha256, 'file': photo_file},
        'utc': utc,
        'phase': phase,
        'status': status,
        'gps_used': False,
        'recognition': {
            'weights_sha256': plate.get('weights_sha256'),
            'star_count': plate.get('star_count'),
            'inlier_star_count': solution.get('inlier_star_count'),
            'rejected_star_count': solution.get('rejected_star_count'),
            'angular_rms_deg': plate.get('angular_rms_deg') or solution.get('angular_rms_deg'),
            'plate_rmse_arcsec': plate.get('plate_rmse_arcsec'),
            'attempts': len(plate.get('attempts') or []),
            'accepted_plate_solutions': plate.get('accepted_plate_solutions'),
            'detector': plate.get('detector'),
            'projection_model': plate.get('projection_model'),
            'full_field_refinement_status': (plate.get('full_field_refinement') or {}).get('status'),
        },
        'orientation': {
            'source': solution.get('orientation_source') or orientation_source,
            'calibration': calibration,
            'measured_body_tilt_deg': solution.get('measured_body_tilt_deg'),
            'uncertainty_source': solution.get('uncertainty_source'),
            'orientation_error_bound_deg': solution.get('orientation_error_bound_deg'),
            'camera_alignment_error_bound_deg': solution.get('camera_alignment_error_bound_deg'),
        },
        'location': None if not solution or 'latitude' not in solution else {
            'latitude': solution.get('latitude'),
            'longitude': solution.get('longitude'),
            'estimated_radius_m': solution.get('estimated_radius_m'),
            'radius_kind': solution.get('radius_kind'),
            'result_stage': solution.get('result_stage'),
            'minimum_star_elevation_deg': solution.get('minimum_star_elevation_deg'),
        },
        'failure_reason': failure_reason,
        'reference_position': reference_position,
    }
    return manifest


def write_run_manifest(folder, manifest):
    """Persist run_manifest.json atomically next to the saved originals."""
    _atomic_write_json(Path(folder) / MANIFEST_NAME, manifest)
    return Path(folder) / MANIFEST_NAME


def read_run_manifest(folder):
    path = Path(folder) / MANIFEST_NAME
    if not path.exists():
        raise FileNotFoundError(f'No run manifest in {folder}')
    manifest = json.loads(path.read_text(encoding='utf-8'))
    if manifest.get('schema') != 'zenith-fix-run-manifest/1':
        raise ValueError(f'Unsupported manifest schema in {path}')
    return manifest


def summarize_run(folder):
    """Compact per-run summary used for version comparison and honest statistics."""
    manifest = read_run_manifest(folder)
    location = manifest.get('location') or {}
    return {
        'folder': str(Path(folder).name),
        'photo_sha256': (manifest.get('photo') or {}).get('sha256'),
        'utc': manifest.get('utc'),
        'status': manifest.get('status'),
        'phase': manifest.get('phase'),
        'star_count': (manifest.get('recognition') or {}).get('star_count'),
        'full_field_refinement_status': (manifest.get('recognition') or {}).get('full_field_refinement_status'),
        'orientation_source': (manifest.get('orientation') or {}).get('source'),
        'latitude': location.get('latitude'),
        'longitude': location.get('longitude'),
        'result_stage': location.get('result_stage'),
        'code_source_fingerprint': (manifest.get('code_version') or {}).get('source_fingerprint'),
        'weights_sha256': ((manifest.get('weights') or {}).get('sha256')),
        'failure_reason': manifest.get('failure_reason'),
    }
