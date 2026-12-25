"""Follow publisher-labelled originals, RAW files and repository assets; log every decision."""
import csv,hashlib,html,io,json,re,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin,urlparse,unquote
import requests
from PIL import Image
ROOT=Path(__file__).resolve().parent
def main():
 rows=json.loads((ROOT/'audit/gallery_resolution.json').read_text(encoding='utf-8'));jobs=[];discovery=[]
 for r in rows[:56]:
  if r.get('path'):continue
  n=r['gallery_id'];p=ROOT/f'audit/gallery_source_{n:03d}.html';urls=[]
  if p.exists():
   text=p.read_text(encoding='utf-8')
   links=[urljoin(r['source_page'],html.unescape(x)) for x in re.findall(r'(?:href|src)=["\x27]([^"\x27]+)',text)]
   if 'commons.wikimedia.org' in r['source_page']:
    urls=[x.split('?')[0] for x in links if 'upload.wikimedia.org/' in x and '/thumb/' not in x and re.search(r'\.(?:jpg|jpeg|png)$',x.split('?')[0],re.I)]
   urls+= [x for x in links if re.search(r'\.(?:CR2|CR3|NEF|DNG|ARW|RAF|ORF)(?:\?|$)',x,re.I)]
   urls+= [x for x in links if '/images/original/' in x and re.search(r'\.(?:tif|tiff|jpg|png)$',x,re.I)]
   # NASA's image-asset endpoint exposes orig JPEG, without guessing a preview URL.
   if 'images.nasa.gov/details/' in r['source_page']:
    ident=r['source_page'].rstrip('/').split('/')[-1];urls.append(f'https://images-assets.nasa.gov/{ident}/collection.json')
  if not p.exists() and re.search(r'\.(jpg|png)$',r['source_page'],re.I):urls=[r['source_page']]
  urls=list(dict.fromkeys(urls));discovery.append({'gallery_id':n,'candidate_urls':urls,'status':'candidates' if urls else 'original_not_identified_in_publisher_page'})
  if urls:jobs.append((r,urls[:2]))
 (ROOT/'audit/gallery_original_candidates.json').write_text(json.dumps(discovery,ensure_ascii=False,indent=2),encoding='utf-8')
 def go(job):
  r,urls=job;r=r.copy();n=r['gallery_id'];results=[]
  for j,u in enumerate(urls):
   try:
    if u.endswith('collection.json'):
     d=requests.get(u,timeout=(15,35));d.raise_for_status();urls2=d.json()
     u=next(x for x in urls2 if '~orig' in x and x.lower().endswith(('.jpg','.jpeg','.png')))
    with requests.get(u,stream=True,timeout=(15,65)) as resp:
     resp.raise_for_status();parts=[];size=0
     for b in resp.iter_content(1024**2):
      size+=len(b)
      if size>180*1024**2:raise ValueError('180 MiB per-original cap; needs separate budget')
      parts.append(b)
    raw=b''.join(parts);digest=hashlib.sha256(raw).hexdigest();suffix=Path(unquote(urlparse(u).path)).suffix.lower()
    is_raw=suffix in ['.cr2','.cr3','.nef','.dng','.arw','.raf','.orf']
    extra={}
    if not is_raw:
     with Image.open(io.BytesIO(raw)) as im:im.load();extra={'width':im.width,'height':im.height,'format':im.format}
    dest=ROOT/'data/gallery'/f'{n:03d}_{digest[:20]}{suffix}';dest.write_bytes(raw)
    results.append({'gallery_id':n,'path':dest.relative_to(ROOT).as_posix(),'source_page':r['source_page'],'original_url':u,'sha256':digest,'bytes':size,'is_raw':is_raw,'status':'publisher_raw_original' if is_raw else 'publisher_original_link','license':'unverified',**extra})
   except Exception as e:results.append({'gallery_id':n,'url':u,'error':str(e)[:250]})
  print(json.dumps(results),flush=True);return results
 with ThreadPoolExecutor(max_workers=4) as pool:results=[r for group in pool.map(go,jobs) for r in group]
 (ROOT/'audit/gallery_recovery.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
if __name__=='__main__':main()
