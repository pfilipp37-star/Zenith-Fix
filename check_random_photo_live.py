"""Run the selected original through the server, then compare externally."""
import requests,json,time,math,hashlib
from pathlib import Path
from PIL import Image

root=Path(__file__).resolve().parent;base='http://127.0.0.1:8765'
p=root/'examples/random_test.jpg'
with p.open('rb') as f:
    response=requests.post(base+'/api/photo',files={'photo':(p.name,f,'image/jpeg')},timeout=30)
response.raise_for_status();job=response.json()
assert job['photo_sha256']==hashlib.sha256(p.read_bytes()).hexdigest()
utc=job['metadata']['utc_from_exif']
response=requests.post(base+'/api/solve',json={'id':job['id'],'utc':utc,'zenith_confirmed':False},timeout=15)
response.raise_for_status()
(root/'release/LATEST_PHOTO_CHECK.json').write_text(json.dumps({'id':job['id'],'url':base+'/?photo='+job['id']}))
print(base+'/?photo='+job['id'],flush=True)
start=time.monotonic()
while True:
    status=requests.get(base+'/api/job/'+job['id'],timeout=10).json()
    if status['status'] not in {'queued','working'}:break
    if time.monotonic()-start>300:raise TimeoutError(status.get('message'))
    time.sleep(1)
assert status['status']=='done',status.get('message')
result=status['result']
(root/'release/LATEST_PHOTO_PREDICTION.json').write_text(json.dumps(result,indent=2))
# Prediction is fixed before reference GPS is read. No GPS is sent to the server.
with Image.open(p) as im:g=im.getexif().get_ifd(34853)
deg=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
lat=deg(g[2])*(-1 if g[1]=='S' else 1);lon=deg(g[4])*(-1 if g[3]=='W' else 1)
a,b,c,d=map(math.radians,[result['latitude'],result['longitude'],lat,lon])
h=math.sin((a-c)/2)**2+math.cos(a)*math.cos(c)*math.sin((b-d)/2)**2
report={'id':job['id'],'url':base+'/?photo='+job['id'],'stars':result['star_count'],
        'predicted':[result['latitude'],result['longitude']],'reference':[lat,lon],
        'error_km':12742*math.asin(math.sqrt(min(1,h))),
        'gps_used_in_solver':result['gps_used'],'reference_source':'Original EXIF GPS; not independently surveyed',
        'plate_seconds':result['plate']['seconds']}
(root/'release/LATEST_PHOTO_CHECK.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report),flush=True)
