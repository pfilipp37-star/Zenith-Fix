"""Exercise the local demo and confirm originals are byte-identical."""
import requests,time,json,hashlib
from pathlib import Path
base='http://127.0.0.1:8765';root=Path(__file__).resolve().parent
rows=[]
cases=[('f85278b9eee34b6792903bb54e306ec7','2024-11-03T02:47:39.636Z'),('51e0d3e3c9914036a910dfab3fed4914','2024-11-04T04:26:09.653Z')]
for i,(ident,utc) in enumerate(cases):
    j=requests.get(base+'/api/job/'+ident,timeout=10).json()
    if j['status']!='working':
        response=requests.post(base+'/api/solve',json={'id':ident,'utc':utc,'zenith_confirmed':False},timeout=10);response.raise_for_status()
    started=time.monotonic()
    while True:
        j=requests.get(base+'/api/job/'+ident,timeout=10).json()
        if j['status'] not in {'queued','working'}:break
        if time.monotonic()-started>300:raise TimeoutError(j.get('message'))
        time.sleep(1)
    assert j['status']=='done',j.get('message')
    digest=hashlib.sha256((root/'navigation_runs'/ident/'original.jpg').read_bytes()).hexdigest()
    assert digest==j['photo_sha256']
    assert j['result']['gps_used'] is False
    r=requests.get(base+'/api/report/'+ident,timeout=10);r.raise_for_status()
    rows.append({'id':ident,'stars':j['result']['star_count'],'latitude':j['result']['latitude'],'longitude':j['result']['longitude'],'original_unchanged':True,'plate_seconds':j['result']['plate']['seconds'],'gps_used':False})
    print(rows[-1],flush=True)
assert requests.post(base+'/api/solve',json={'latitude':0,'longitude':0},timeout=10).status_code==400
assert requests.get(base+'/api/reference-sky',timeout=10).status_code==200
assert requests.get(base+'/assets/vendor/leaflet/leaflet.js',timeout=10).status_code==200
(root/'LIVE_DEMO_CHECK.json').write_text(json.dumps(rows,indent=2))
print('Live demo verified',flush=True)
