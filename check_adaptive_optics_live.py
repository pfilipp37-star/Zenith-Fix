"""Upload both controls afresh; save predictions before external reference check."""
import json,time,hashlib,math
from pathlib import Path
import requests
from PIL import Image

root=Path(__file__).resolve().parent;base='http://127.0.0.1:8765'
cases=['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']
frozen=[]
for ident in cases:
    original=root/'navigation_runs'/ident/'original.jpg'
    old=json.loads((root/'navigation_runs'/ident/'status.json').read_text())
    with original.open('rb') as f:r=requests.post(base+'/api/photo',files={'photo':(original.name,f,'image/jpeg')},timeout=30)
    r.raise_for_status();job=r.json();assert job['photo_sha256']==hashlib.sha256(original.read_bytes()).hexdigest()
    r=requests.post(base+'/api/solve',json={'id':job['id'],'utc':job['metadata']['utc_from_exif'],'zenith_confirmed':False},timeout=15);r.raise_for_status()
    start=time.monotonic()
    while True:
        state=requests.get(base+'/api/job/'+job['id'],timeout=10).json()
        if state['status'] not in {'queued','working'}:break
        if time.monotonic()-start>300:raise TimeoutError(state.get('message'))
        time.sleep(1)
    assert state['status']=='done',state.get('message')
    assert state['result']['gps_used'] is False
    frozen.append({'baseline_id':ident,'new_id':job['id'],'result':state['result'],'baseline':old['result'],'original_file':str(original)})
    print('FROZEN',job['id'],state['result']['star_count'],state['result']['plate']['full_field_refinement']['status'],flush=True)
(root/'release/ADAPTIVE_OPTICS_FROZEN_PREDICTIONS.json').write_text(json.dumps(frozen,indent=2),encoding='utf-8')
def distance(a,b):
    x,y,z,t=map(math.radians,[*a,*b]);h=math.sin((x-z)/2)**2+math.cos(x)*math.cos(z)*math.sin((y-t)/2)**2
    return 12742*math.asin(math.sqrt(min(1,h)))
rows=[]
for row in frozen:
    # EXIF GPS is opened only after all predictions have been saved.
    with Image.open(row['original_file']) as im:g=im.getexif().get_ifd(34853)
    d=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
    reference=[d(g[2])*(-1 if g[1]=='S' else 1),d(g[4])*(-1 if g[3]=='W' else 1)]
    old=row['baseline'];new=row['result']
    before=distance([old['latitude'],old['longitude']],reference);after=distance([new['latitude'],new['longitude']],reference)
    rows.append({'baseline_id':row['baseline_id'],'id':row['new_id'],'url':base+'/?photo='+row['new_id'],
                 'reference':reference,'before_km':before,'after_km':after,'improvement_km':before-after,
                 'predicted':[new['latitude'],new['longitude']], 'seed_stars':new['plate'].get('seed_star_count',new['star_count']),
                 'catalogue_associations':new['star_count'],'refinement':new['plate']['full_field_refinement']['status'],
                 'gps_used_for_fit':False,'original_unchanged':hashlib.sha256(Path(row['original_file']).read_bytes()).hexdigest()==new['photo_sha256']})
assert rows[0]['after_km']<=rows[0]['before_km']+.001 and rows[1]['after_km']<rows[1]['before_km']
(root/'release/ADAPTIVE_OPTICS_LIVE_CHECK.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
# Switch curated saved-result buttons only after both live runs finish successfully.
records=[{'id':rows[0]['id'],'title':'iPhone · near zenith'},{'id':rows[1]['id'],'title':'iPhone · full-image optical refinement'}]
p=root/'data/navigation_demos.json';temporary=p.with_suffix('.partial');temporary.write_text(json.dumps(records,indent=2),encoding='utf-8');temporary.replace(p)
print(json.dumps(rows,indent=2),flush=True)
