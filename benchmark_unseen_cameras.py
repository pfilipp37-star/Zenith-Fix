"""Frozen external-camera recognition benchmark, no training or GPS evaluation.

Published sample originals are preserved; their source and exact resolution are
reported. Missing independent gravity means geographic accuracy is not scored.
"""
import json,time,hashlib,csv
from pathlib import Path
from zenith import plate as plate_module
from zenith.plate import normalise_photo,solve_photo,PlateSolveError
from zenith.full_field import refine_plate

root=Path(__file__).resolve().parent
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
cases=[r for r in manifest if r.get('model') in {'Galaxy S24 Ultra','OnePlus 12','Pixel 9 Pro XL'} and not r.get('duplicate_of')]
assert len(cases)==8
folder=root/'camera_benchmark';folder.mkdir(exist_ok=True)
train_hashes=set();indexes=[]
for path in Path('C:/Codex/zenith-fix').glob('manifest*.csv'):
    with path.open(encoding='utf-8-sig',newline='') as f:
        train_hashes.update(r.get('sha256','') for r in csv.DictReader(f))
    indexes.append(str(path))
adaptive_sizes=plate_module.candidate_crop_sizes
rows=[]
for case in cases:
    source=Path(case['file']);digest=hashlib.sha256(source.read_bytes()).hexdigest()
    assert digest==case['sha256']
    row={'id':case['id'],'model':case['model'],'sha256':digest,'source_original':case['source_original'],
         'source_page':case['source_page'],'width':case['width'],'height':case['height'],
         'focal_35mm':case['focal_35mm'],'exact_hash_in_local_dataset_indexes':digest in train_hashes,
         'geographic_error_km':None,'missing_geolocation_evidence':['independent capture-time camera vertical'],
         'gps_used':False,'phases':{}}
    work=folder/(case['id']+'.png');metadata=normalise_photo(source,work)
    print('START',case['id'],case['model'],case['focal_35mm'],'dataset hash hit',row['exact_hash_in_local_dataset_indexes'],flush=True)
    for phase in ['previous','candidate']:
        if phase=='previous':
            plate_module.candidate_crop_sizes=lambda w,h,f,requested:tuple(dict.fromkeys(min(int(v),w,h) for v in requested))
        else:plate_module.candidate_crop_sizes=adaptive_sizes
        start=time.monotonic()
        try:
            solution=solve_photo(work,metadata['utc_from_exif'],focal_35mm=metadata.get('focal_35mm'))
            seed_count=solution['star_count']
            if phase=='candidate':solution=refine_plate(work,solution)
            (folder/f"{case['id']}_{phase}.json").write_text(json.dumps(solution,indent=2),encoding='utf-8')
            row['phases'][phase]={'status':'catalogue_identified','blind_seed_matches':seed_count,
                                  'catalogue_associations':solution['star_count'],
                                  'blind_false_match_probability':solution['plate_false_match_probability'],
                                  'blind_rmse_arcsec':solution['plate_rmse_arcsec'],
                                  'full_field_refinement':solution.get('full_field_refinement',{}).get('status','not_attempted'),
                                  'constellations':solution['constellations'],'seconds':time.monotonic()-start}
        except PlateSolveError as error:
            row['phases'][phase]={'status':'no_reliable_catalogue_match','attempts':error.attempts,'seconds':time.monotonic()-start}
        except Exception as error:
            row['phases'][phase]={'status':'processing_error','error':str(error),'seconds':time.monotonic()-start}
        print(case['id'],phase,row['phases'][phase]['status'],row['phases'][phase].get('catalogue_associations'),round(time.monotonic()-start,1),flush=True)
    rows.append(row)
    (folder/'results.partial.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
plate_module.candidate_crop_sizes=adaptive_sizes
report={'cases':rows,'training_or_calibration_performed':False,'gps_used':False,'dataset_indexes_checked':indexes,
        'exact_hash_overlap':sum(r['exact_hash_in_local_dataset_indexes'] for r in rows),
        'models':sorted({r['model'] for r in rows}),
        'previous_identified':sum(r['phases']['previous']['status']=='catalogue_identified' for r in rows),
        'candidate_identified':sum(r['phases']['candidate']['status']=='catalogue_identified' for r in rows),
        'limitations':['Eight published original samples from one author; not a representative camera benchmark.',
                       'Exact-hash separation does not prove absence of all recompressed near-duplicates.',
                       'Publisher-provided sizes are preserved; full sensor-resolution provenance is not independently verified.',
                       'No complete manual star/background truth; no detector recall or false-positive rate claimed.',
                       'No independent capture-time gravity, so no geographic-error claim for these Android photos.']}
(folder/'UNSEEN_CAMERA_BENCHMARK.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('COMPLETE',report['previous_identified'],report['candidate_identified'],'of',len(rows),'models',report['models'],flush=True)
