"""Build a local demo bundle with checksums and two unchanged real originals."""
import zipfile,hashlib,json,argparse
from pathlib import Path
root=Path(__file__).resolve().parent
out=root/'release';out.mkdir(exist_ok=True)
parser=argparse.ArgumentParser();parser.add_argument('--name',default='ZenithFix_Demo.zip');args=parser.parse_args()
if Path(args.name).name!=args.name or not args.name.endswith('.zip'):raise ValueError('Expected a ZIP basename')
paths=[]
for name in ['navigation_app.py','launch_navigation.py','START_ZENITH_FIX.cmd','SETUP_ZENITH_FIX.cmd','restore_catalogue_db.py','calibrate_sky_series.py','README.md','DEMO_README_RU.md','QUALITY_UPDATE.md','APPLE_AXIS_FIX.md','ANDROID_EMBEDDED_ANGLES.md','ANDROID_TILTED_CAPTURE.md','FORGEHACKS_SUBMISSION.md','requirements.txt','requirements-navigation.txt','requirements-lock.txt','LICENSE','two_real_external_evaluation.json','LIVE_DEMO_CHECK.json','verify_demo_live.py']:
    paths.append(root/name)
paths += [root/name for name in ['ADAPTIVE_OPTICS.md','CROSS_CAMERA_UPDATE.md','DEMO_GUIDE_EN.md','render_quality_reports.py','check_adaptive_optics_offline.py','check_adaptive_optics_live.py','check_other_camera_live.py','build_precision_result_page.py','data/navigation_demos.json','release/ADAPTIVE_OPTICS_LIVE_CHECK.json','release/OTHER_CAMERA_LIVE_CHECK.json','camera_benchmark/UNSEEN_CAMERA_BENCHMARK.json','camera_benchmark/FINAL_CAMERA_EVALUATION.json','camera_benchmark/STRICT_FALLBACK_CHECK.json'] if (root/name).exists()]
paths+=list((root/'zenith').glob('*.py'))
paths.append(root/'training_window.py')
paths += [root/'tests'/name for name in ['test_navigation.py','test_robust_navigation.py','test_apple_axes.py','test_tilted_capture.py','test_android_metadata.py','test_series_calibration.py','test_english_ui_map.py','test_demo_release.py']]
paths.append(root/'tests/test_full_field.py')
paths.append(root/'tests/test_catalogue_fallback.py')
paths+=[p for p in (root/'web_navigation').rglob('*') if p.is_file()]
paths+=[root/'data/catalogs/hipparcos_full.tsv',root/'data/catalogs/hipparcos_full.tsv.source.json',root/'weights/star_detector_best_step46000_test_2a9c693d.pt']
dep=root/'dependencies/tetra3'
paths += [dep/p for p in ['setup.py','README.rst','LICENSE.txt','requirements.txt']]
paths+=list((dep/'tetra3').glob('*.py'))
paths.append(dep/'tetra3/data/default_database.npz')
demo_ids=['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']
latest=root/'data/navigation_demos.json'
if latest.exists():demo_ids += [r['id'] for r in json.loads(latest.read_text(encoding='utf-8'))]
for ident in dict.fromkeys(demo_ids):
    folder=root/'navigation_runs'/ident
    paths += [folder/n for n in ['original.jpg','preview.jpg','status.json','sky_solution.json','solution.json']]
manifest=[];target=out/args.name
with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(set(paths)):
        data=p.read_bytes();name=p.relative_to(root).as_posix()
        z.writestr('ZenithFix/'+name,data)
        manifest.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    z.writestr('ZenithFix/RELEASE_MANIFEST.json',json.dumps(manifest,indent=2))
with zipfile.ZipFile(target) as z:
    bad=z.testzip()
    if bad:raise ValueError(bad)
(out/'RELEASE_MANIFEST.json').write_text(json.dumps(manifest,indent=2))
(out/(target.name+'.sha256')).write_text(hashlib.sha256(target.read_bytes()).hexdigest()+'  '+target.name+'\n')
print('Bundle',target,'files',len(manifest),'bytes',target.stat().st_size)
