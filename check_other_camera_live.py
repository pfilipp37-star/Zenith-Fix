"""Verify a real non-iPhone upload without inventing capture orientation."""
import json,time,hashlib
from pathlib import Path
import requests
root=Path(__file__).resolve().parent;base='http://127.0.0.1:8765'
p=root/'capture_series/search_20261226/p0_00.jpg'
with p.open('rb') as f:r=requests.post(base+'/api/photo',files={'photo':(p.name,f,'image/jpeg')},timeout=30)
r.raise_for_status();job=r.json()
assert job['photo_sha256']==hashlib.sha256(p.read_bytes()).hexdigest()
r=requests.post(base+'/api/solve',json={'id':job['id'],'utc':job['metadata']['utc_from_exif'],'zenith_confirmed':False},timeout=15);r.raise_for_status()
start=time.monotonic()
while True:
    state=requests.get(base+'/api/job/'+job['id'],timeout=10).json()
    if state['status'] not in {'queued','working'}:break
    if time.monotonic()-start>300:raise TimeoutError(state.get('message'))
    time.sleep(1)
assert state['status']=='sky_only',state.get('message')
assert state['result']['location'] is None and state['result']['gps_used'] is False
assert state['metadata']['model']=='Galaxy S24 Ultra'
report={'id':job['id'],'url':base+'/?photo='+job['id'],'model':state['metadata']['model'],
        'catalogue_associations':state['result']['star_count'],'status':state['status'],'location':None,'gps_used':False,
        'full_field_refinement':state['result']['plate']['full_field_refinement']['status'],
        'original_sha256':job['photo_sha256'],'seconds':time.monotonic()-start,
        'reason':'Independent capture-time camera vertical is unavailable; geographic accuracy is not scored.'}
(root/'release/OTHER_CAMERA_LIVE_CHECK.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report,indent=2),flush=True)
