"""Download only explicit publisher originals; record unresolved native-resolution status."""
import hashlib,io,json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse
import requests
from PIL import Image
ROOT=Path(__file__).resolve().parent
JOBS=[(17,'https://www.lonelyspeck.com/wp-content/uploads/2015/05/photographing-milky-way-smartphone-jpeg-unprocessed-1.jpg'),
 (38,'https://www.nps.gov/npgallery/GetAsset/5C3915F0-1DD8-B71C-074790499F04F082/original.jpg'),
 (39,'https://npgallery.nps.gov/GetAsset/2ef91b9f-ad6d-4c60-9a57-d2386724aeb7/original.jpg'),
 (48,'https://deography.com/images/MilkyWay-May1.jpg'),(49,'https://deography.com/images/milkyway-traintracks.jpg'),
 (50,'https://fschuindt.722.network/images/2020-02-25-improvised-dslr-single-shot-of-the-southern-cross-crux/IMG_0536.png')]
def main():
 def fetch(job):
  n,u=job
  try:
   r=requests.get(u,timeout=(15,45));r.raise_for_status();blob=r.content
   with Image.open(io.BytesIO(blob)) as im:im.load();w,h=im.size
   digest=hashlib.sha256(blob).hexdigest();p=ROOT/'data/gallery'/(f'{n:03d}_{digest[:20]}'+Path(urlparse(u).path).suffix);p.write_bytes(blob)
   return {'gallery_id':n,'path':p.relative_to(ROOT).as_posix(),'original_url':u,'sha256':digest,'width':w,'height':h,'bytes':len(blob),'status':'publisher_download_link; native_sensor_resolution_unverified' if n==17 else 'publisher_download_link'}
  except Exception as e:return {'gallery_id':n,'url':u,'error':str(e)[:250]}
 with ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(fetch,JOBS))
 (ROOT/'audit/gallery_recovery_extra.json').write_text(json.dumps(rows,indent=2));print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
