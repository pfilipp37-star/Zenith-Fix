"""Evaluate the general fallback only where the frozen neural pipeline failed."""
import json,time,sys
from pathlib import Path
from zenith.plate import solve_photo,PlateSolveError
from zenith.full_field import refine_plate

root=Path(__file__).resolve().parent
folder=root/'camera_benchmark'
benchmark=folder/'UNSEEN_CAMERA_BENCHMARK.json'
rows=json.loads(benchmark.read_text())['cases'] if benchmark.exists() else json.loads((folder/'results.partial.json').read_text())
existing=folder/'STRICT_FALLBACK_CHECK.json'
results=json.loads(existing.read_text()) if existing.exists() else []
done={r['id'] for r in results}
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
for row in rows:
    if row['phases']['candidate']['status']=='catalogue_identified' or row['id'] in done:continue
    case=next(r for r in manifest if r['id']==row['id']);start=time.monotonic()
    print('START strict fallback',case['id'],case['model'],flush=True)
    try:
        solution=solve_photo(folder/(case['id']+'.png'),case['utc_from_exif'],focal_35mm=case['focal_35mm'],_catalogue_only=True)
        seed=solution['star_count'];solution=refine_plate(folder/(case['id']+'.png'),solution)
        (folder/f"{case['id']}_strict_fallback.json").write_text(json.dumps(solution,indent=2),encoding='utf-8')
        result={'id':case['id'],'status':'catalogue_identified','blind_seed_matches':seed,'catalogue_associations':solution['star_count'],
                'blind_false_match_probability':solution['plate_false_match_probability'],'blind_rmse_arcsec':solution['plate_rmse_arcsec'],
                'full_field_refinement':solution['full_field_refinement']['status'],'constellations':solution['constellations'],
                'proposal_mode':'strict_catalogue_photometry','gps_used':False}
    except PlateSolveError as error:
        result={'id':case['id'],'status':'no_reliable_catalogue_match','attempts':error.attempts,'gps_used':False}
    result['seconds']=time.monotonic()-start;results.append(result)
    existing.write_text(json.dumps(results,indent=2),encoding='utf-8')
    print('RESULT',case['id'],result['status'],result.get('catalogue_associations'),round(result['seconds'],1),flush=True)
print('Fallback checks saved',len(results),flush=True)
