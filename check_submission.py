"""Check the local submission without launching training or photo analysis."""
import argparse
import hashlib
import importlib
import json
import shutil
import subprocess
import sys
from datetime import datetime,timezone
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent


def sha(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url',default='http://127.0.0.1:8765/')
    parser.add_argument('--output',type=Path,default=ROOT/'release/submission_readiness.json')
    args=parser.parse_args();checks=[]
    def check(name,action):
        try:detail=action();checks.append({'check':name,'passed':True,'detail':detail})
        except Exception as error:checks.append({'check':name,'passed':False,'detail':str(error)})
    for module in ('torch','astropy','pillow_heif','flask','scipy'):
        check('dependency_'+module,lambda module=module: str(getattr(importlib.import_module(module),'__version__','imported')))
    weights=ROOT/'weights/star_detector_best_step46000_test_2a9c693d.pt'
    def weights_check():
        digest=sha(weights)
        if digest!='2a9c693d694bf41e710fe9ef748d26f25f73f23755fc109ba97dce393ea69a96':raise ValueError('Detector weights differ from the frozen baseline')
        return digest
    check('frozen_detector_weights',weights_check)
    def catalogue():
        database=ROOT/'dependencies/tetra3/tetra3/data/zenith_database.npz'
        if not database.exists():database=database.with_name('default_database.npz')
        if not database.exists() or database.stat().st_size<1_000_000:raise ValueError('Restore or build the star database')
        return {'path':str(database.relative_to(ROOT)),'bytes':database.stat().st_size,'sha256':sha(database)}
    check('catalogue_file',catalogue)
    def fetch(relative):
        with urlopen(args.url.rstrip('/')+'/'+relative,timeout=10) as response:return response.read()
    def service():
        status=json.loads(fetch('api/status'))
        if status.get('gps_enabled') is not False:raise ValueError('Expected GPS-free service')
        return status
    check('live_service',service)
    for endpoint,path in (('', 'web_navigation/index.html'),('assets/app.js?v=submission-time-1','web_navigation/app.js'),
                          ('assets/capture-time.js?v=submission-1','web_navigation/capture-time.js')):
        def verify_asset(endpoint=endpoint,path=path):
            expected=(ROOT/path).read_bytes();actual=fetch(endpoint)
            if actual!=expected:raise ValueError('Server is serving another or stale source copy')
            return hashlib.sha256(actual).hexdigest()
        check('live_asset_'+path,verify_asset)
    def run(command):
        result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=300)
        output=(result.stdout+'\n'+result.stderr).strip()
        if result.returncode:raise ValueError(output[-6000:])
        return output[-6000:]
    check('capture_time_tests',lambda:run(['node','--test','tests/capture-time.test.cjs']))
    check('geometry_and_capture_tests',lambda:run([sys.executable,'-X','utf8','-m','pytest','-q',
        'tests/test_session_fix.py','tests/test_capture_window.py','tests/test_capture_window_api.py',
        'tests/test_robust_series_calibration.py','tests/test_series_calibration.py',
        'tests/test_crop_projection.py','tests/test_spatial_recovery.py','tests/test_full_field.py',
        'tests/test_geometry_audit.py','tests/test_series_profile_scope.py','tests/test_heif_orientation.py',
        'tests/test_apple_axes.py','tests/test_robust_rotation_ransac.py','tests/test_geolocation_benchmark.py',
        'tests/test_capture_evidence.py','tests/test_refraction_safety.py','tests/test_tilted_capture.py']))
    result={'checked_utc':datetime.now(timezone.utc).isoformat(),'all_checks_passed':all(x['passed'] for x in checks),
            'checks':checks,'free_disk_bytes':shutil.disk_usage(ROOT).free,
            'geographic_accuracy_validated':False,'detector_rerun':False,
            'note':'Engineering readiness checks do not establish geographic accuracy or universal photo recognition.'}
    args.output.parent.mkdir(exist_ok=True,parents=True)
    args.output.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    for row in checks:print(('PASS' if row['passed'] else 'FAIL')+' '+row['check'])
    print('Report:',args.output)
    return 0 if result['all_checks_passed'] else 1


if __name__=='__main__':raise SystemExit(main())
