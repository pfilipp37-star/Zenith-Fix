import json
from pathlib import Path
from zenith.optical_refinement import refine_plate
from zenith.navigation import solve_from_gravity
from zenith.calibration import apple_metadata_up
root=Path(__file__).resolve().parent
job=json.loads((root/'navigation_runs/f85278b9eee34b6792903bb54e306ec7/status.json').read_text())
photo1=job['result']['plate']
photo2=json.loads(Path('C:/Codex/zenith-fix/reports/navigation/wide_phone_12/plate.json').read_text())
rows=[]
for name,p in [('iphone_m31',photo1),('iphone_orion',photo2)]:
    q=refine_plate(p)
    row={'photo':name,'refinement':q.get('optical_refinement')}
    if name=='iphone_m31':
        up=apple_metadata_up(job['metadata']);s=solve_from_gravity(q['camera_rays'],q['ra_deg'],q['dec_deg'],q['utc'],up,orientation_source='apple_documented_nominal_axes')
        row['prediction']=[s['latitude'],s['longitude']]
    rows.append(row)
(root/'optical_refinement_report.json').write_text(json.dumps(rows,indent=2))
print(json.dumps(rows,indent=2))
