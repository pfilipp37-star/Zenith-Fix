"""Use publisher's anonymous original-download forms with their normal CSRF session."""
import hashlib,io,json,re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
from PIL import Image
ROOT=Path(__file__).resolve().parent
def main():
 rows=json.loads((ROOT/'audit/gallery_resolution.json').read_text(encoding='utf-8'))
 def go(n):
  u=rows[n-1]['source_page']
  try:
   s=requests.Session();r=s.get(u,timeout=(15,35));r.raise_for_status();text=r.text
   m=re.search(r'<form[^>]*action="([^"]+/download)"[^>]*>(.*?)</form>',text,re.S)
   if not m:raise ValueError('No publisher download form')
   token=re.search(r'name="_token"[^>]*value="([^"]+)"',m[2])[1]
   r=s.post(m[1],data={'_token':token},headers={'Referer':u},timeout=(15,60));r.raise_for_status();blob=r.content
   with Image.open(io.BytesIO(blob)) as im:im.load();w,h=im.size
   digest=hashlib.sha256(blob).hexdigest();p=ROOT/'data/gallery'/f'{n:03d}_{digest[:20]}.jpg';p.write_bytes(blob)
   return {'gallery_id':n,'source_page':u,'original_url':m[1],'download_method':'publisher anonymous POST form','path':p.relative_to(ROOT).as_posix(),'sha256':digest,'bytes':len(blob),'width':w,'height':h,'license':'CC0-1.0','license_evidence':'publisher page: all images CC0','status':'publisher_original_download'}
  except Exception as e:return {'gallery_id':n,'source_page':u,'error':str(e)[:250]}
 with ThreadPoolExecutor(max_workers=3) as pool:r=list(pool.map(go,[43,44,45,46,47]))
 (ROOT/'audit/gallery_skitter.json').write_text(json.dumps(r,indent=2));print(json.dumps(r,indent=2))
if __name__=='__main__':main()
