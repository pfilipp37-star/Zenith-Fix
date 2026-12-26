"""Counterfactual metadata test; pixel-identical real photo, never a location reference."""

import struct,json,hashlib,time,argparse

from pathlib import Path

from PIL import Image

import requests

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--base-url',default='http://127.0.0.1:8765')
baseurl=parser.parse_args().base_url.rstrip('/')
root=Path(__file__).resolve().parent;out=root/'release/proof';out.mkdir(parents=True,exist_ok=True)

source=root/'navigation_runs/51e0d3e3c9914036a910dfab3fed4914/original.jpg'

data=bytearray(source.read_bytes());base=data.index(b'Exif\x00\x00')+6

endian='<' if data[base:base+2]==b'II' else '>'

u16=lambda offset:struct.unpack_from(endian+'H',data,offset)[0]

u32=lambda offset:struct.unpack_from(endian+'I',data,offset)[0]

def entries(offset):

 return [offset+2+12*i for i in range(u16(offset))]

ifd=base+u32(base+4)

gps_entry=next(e for e in entries(ifd) if u16(e)==34853)

gps=base+u32(gps_entry+8)

for e in entries(gps):

 tag,kind,count=u16(e),u16(e+2),u32(e+4)

 if tag in (2,4):

  assert kind==5 and count==3

  at=base+u32(e+8)

  for i in range(3):struct.pack_into(endian+'II',data,at+8*i,0,1)

 if tag in (1,3):

  assert kind==2 and count==2

  data[e+8:e+10]=(b'N\x00' if tag==1 else b'E\x00')

copy=out/'metadata_counterfactual_not_a_location_reference.jpg';copy.write_bytes(data)

with Image.open(source) as a,Image.open(copy) as b:

 assert a.size==b.size and a.tobytes()==b.tobytes()

 assert all(float(v)==0 for v in b.getexif().get_ifd(34853)[2])

 assert all(float(v)==0 for v in b.getexif().get_ifd(34853)[4])

# Both photos are solved afresh by the same running application.
with source.open('rb') as f:
 original_job=requests.post(baseurl+'/api/photo',files={'photo':(source.name,f,'image/jpeg')},timeout=30)
original_job.raise_for_status();original_job=original_job.json()
r=requests.post(baseurl+'/api/solve',json={'id':original_job['id'],'utc':original_job['metadata']['utc_from_exif'],'zenith_confirmed':False},timeout=15);r.raise_for_status()
start=time.monotonic()
while True:
 original_state=requests.get(baseurl+'/api/job/'+original_job['id'],timeout=10).json()
 if original_state['status'] not in {'queued','working'}:break
 if time.monotonic()-start>300:raise TimeoutError(original_state.get('message'))
 time.sleep(1)
assert original_state['status']=='done',original_state.get('message')
original=original_state['result']

with copy.open('rb') as f:r=requests.post(baseurl+'/api/photo',files={'photo':(copy.name,f,'image/jpeg')},timeout=30)

r.raise_for_status();job=r.json()

r=requests.post(baseurl+'/api/solve',json={'id':job['id'],'utc':job['metadata']['utc_from_exif'],'zenith_confirmed':False},timeout=15);r.raise_for_status()

start=time.monotonic()

while True:

 state=requests.get(baseurl+'/api/job/'+job['id'],timeout=10).json()

 if state['status'] not in {'queued','working'}:break

 if time.monotonic()-start>300:raise TimeoutError(state.get('message'))

 time.sleep(1)

assert state['status']=='done',state.get('message')

result=state['result']

# Original output is a stored regression reference, not a fitting input.

# No missing historical run or frozen old-version coordinates are required.

difference=max(abs(result[k]-original[k]) for k in ['latitude','longitude'])

report={'test':'GPS metadata replaced by zero latitude/longitude','image_pixels_identical':True,'original_untouched':True,'counterfactual_is_geographic_reference':False,'original_estimate':[original['latitude'],original['longitude']],'counterfactual_estimate':[result['latitude'],result['longitude']],'max_coordinate_difference_deg':difference,'passed':difference<1e-6,'gps_used_reported_by_solver':result['gps_used'],'result_id':job['id'],'original_result_id':original_job['id'],'original_solved_afresh':True,'limitations':'Demonstrates invariance to this GPS metadata change, not geographic accuracy on independent captures.'}

(out/'GPS_INDEPENDENCE.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

print(json.dumps(report,indent=2),flush=True)

assert report['passed'] and result['gps_used'] is False

