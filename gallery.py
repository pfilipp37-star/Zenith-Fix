"""Resolve gallery sources; previews are evidence only, never training originals."""
import csv,hashlib,html,io,json,re,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse,unquote,urljoin
import requests
from PIL import Image
ROOT=Path(__file__).resolve().parent
def main():
 pages=json.loads((ROOT/'audit/gallery_pages.json').read_text(encoding='utf-8'))
 links=[u for p in pages for u in p['links']];out=ROOT/'data/gallery';out.mkdir(parents=True,exist_ok=True)
 def resolve(pair):
  n,u=pair;r={'gallery_id':n,'source_page':u,'status':'unresolved','original_url':'','path':'','license':'unverified','error':''}
  if n>=57:r['status']='resolved_to_ascal_deposit';return r
  try:
   s=requests.Session();s.headers['User-Agent']='ZenithFix/0.1 (image provenance research)'
   v=s.get(u,timeout=(12,35));r['http_status']=v.status_code;v.raise_for_status()
   if v.headers.get('content-type','').startswith('image/'):
    raw=v.content;original=u;r['status']='publisher_original_endpoint'
   else:
    text=v.text;(ROOT/'audit'/f'gallery_source_{n:03d}.html').write_text(text,encoding='utf-8')
    original=''
    if 'commons.wikimedia.org' in u:
     # Publisher file-page's fullImageLink; never choose thumb/ or og:image.
     m=re.search(r'<div[^>]*class="fullImageLink"[^>]*>\s*<a[^>]*href="([^"]+)"',text)
     if m:original=html.unescape(m.group(1))
    if not original:
     r['status']='source_saved_original_needs_resolution';return r
    b=s.get(urljoin(u,original),timeout=(12,60));b.raise_for_status();raw=b.content;r['status']='publisher_full_image_link'
   if '/thumb/' in original or re.search(r'/(?:small|thumbnail)/',original):raise ValueError('Preview URL rejected')
   with Image.open(io.BytesIO(raw)) as im:
    im.load();r['width'],r['height']=im.size;ext=Image.registered_extensions()
    suffix={ 'JPEG':'.jpg','PNG':'.png','TIFF':'.tif','WEBP':'.webp'}.get(im.format)
    if not suffix:raise ValueError('Unsupported image format')
   sha=hashlib.sha256(raw).hexdigest();p=out/f'{n:03d}_{sha[:20]}{suffix}';p.write_bytes(raw)
   r.update(original_url=original,path=p.relative_to(ROOT).as_posix(),sha256=sha,bytes=len(raw))
  except Exception as e:r['status']='download_failed';r['error']=str(e)[:250]
  print(json.dumps(r,ensure_ascii=False),flush=True);return r
 with ThreadPoolExecutor(max_workers=5) as pool:rows=list(pool.map(resolve,enumerate(links,1)))
 (ROOT/'audit/gallery_resolution.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
 keys=sorted(set(k for r in rows for k in r))
 with (ROOT/'gallery_manifest.csv').open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
if __name__=='__main__':main()
