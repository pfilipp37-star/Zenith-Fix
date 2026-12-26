import json,math
from pathlib import Path
from zenith.plate import normalise_photo
from zenith.calibration import apple_metadata_up
from zenith.navigation import solve_from_gravity
root=Path(__file__).resolve().parent
jobs=['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']
rows=[]
for ident in jobs:
    folder=root/'navigation_runs'/ident
    original=next(folder.glob('original.*'))
    meta=normalise_photo(original,folder/'working.png')
    plate=json.loads((folder/'sky_solution.json').read_text())
    up=apple_metadata_up(meta)
    prediction=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],up,orientation_source='apple_documented_nominal_axes')
    row={'id':ident,'metadata':meta,'prediction':prediction}
    rows.append(row)
(root/'two_real_predictions.json').write_text(json.dumps(rows,indent=2))
print([(r['id'],r['metadata']['zenith_tilt_deg'],r['prediction']['latitude'],r['prediction']['longitude']) for r in rows])
# External evaluation starts only after predictions have been saved.
from PIL import Image
for row in rows:
    with Image.open(next((root/'navigation_runs'/row['id']).glob('original.*'))) as im:g=im.getexif().get_ifd(34853)
    deg=lambda x:float(x[0])+float(x[1])/60+float(x[2])/3600
    lat=deg(g[2])*(-1 if g[1]=='S' else 1);lon=deg(g[4])*(-1 if g[3]=='W' else 1)
    r=row['prediction'];a,b,c,d=map(math.radians,[r['latitude'],r['longitude'],lat,lon]);h=math.sin((a-c)/2)**2+math.cos(a)*math.cos(c)*math.sin((b-d)/2)**2
    row['external_evaluation']={'reference':[lat,lon],'distance_km':12742*math.asin(math.sqrt(h))}
print([(r['id'],r['external_evaluation']) for r in rows])
(root/'two_real_external_evaluation.json').write_text(json.dumps(rows,indent=2))
