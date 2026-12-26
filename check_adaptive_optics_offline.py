"""Exercise the production optical gate on saved real-photo blind seeds."""
import json
from pathlib import Path
from zenith.full_field import refine_plate
from zenith.navigation import solve_from_gravity
from zenith.calibration import apple_metadata_up

root=Path(__file__).resolve().parent;rows=[]
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    state=json.loads((root/'navigation_runs'/ident/'status.json').read_text())
    plate=refine_plate(root/'navigation_runs'/ident/'working.png',state['result']['plate'])
    prediction=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],
                                 apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    rows.append({'id':ident,'prediction':prediction,'plate':plate,'gps_used_for_fit':False})
    print(ident,plate['full_field_refinement']['status'],plate['star_count'],prediction['latitude'],prediction['longitude'],flush=True)
(root/'capture_series/adaptive_module_predictions.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
