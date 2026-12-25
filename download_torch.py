"""Range download of official wheel where a large single response stalls; checksum verified."""
import hashlib,json,os,re,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
from urllib.parse import unquote,urljoin
import requests
ROOT=Path(__file__).resolve().parent
def main():
 base='https://download.pytorch.org/whl/cu128/torch/'
 page=requests.get(base,timeout=(15,40));page.raise_for_status()
 href=next(x for x in re.findall(r'href="([^"]+)"',page.text) if 'torch-2.8.0%2Bcu128-cp311-cp311-win_amd64.whl' in x or 'torch-2.8.0+cu128-cp311-cp311-win_amd64.whl' in x)
 url,frag=urljoin(base,href).split('#');expected=frag.split('=',1)[1]
 folder=ROOT/'dependencies';folder.mkdir(exist_ok=True);target=folder/'torch-2.8.0+cu128-cp311-cp311-win_amd64.whl';size=3461420395;chunk=16*1024**2
 donefile=folder/'torch_download_chunks.json';done=set(json.loads(donefile.read_text()) if donefile.exists() else [])
 if not target.exists():
  done=set()
  with target.open('wb') as f:f.truncate(size)
 def fetch(i):
  if i in done:return i
  lo=i*chunk;hi=min(size-1,lo+chunk-1)
  for attempt in range(8):
   try:
    def piece(bounds):
     start,end=bounds;r=requests.get(url,headers={'Range':f'bytes={start}-{end}'},timeout=(12,25))
     if r.status_code!=206 or len(r.content)!=end-start+1 or not r.headers.get('Content-Range','').startswith(f'bytes {start}-{end}/'):raise ValueError('Invalid range response')
     return r.content
    # Smaller requests recover slow tail ranges without restarting completed blocks.
    if len(done)>190:
     bounds=[(k,min(hi,k+2*1024**2-1)) for k in range(lo,hi+1,2*1024**2)]
     with ThreadPoolExecutor(max_workers=8) as sub:blob=b''.join(sub.map(piece,bounds))
    else:blob=piece((lo,hi))
    with target.open('r+b') as f:f.seek(lo);f.write(blob)
    return i
   except Exception as e:
    print('RETRY',i,attempt,type(e).__name__,flush=True)
    if attempt==7:raise
 start=time.time();todo=list(range((size+chunk-1)//chunk))
 with ThreadPoolExecutor(max_workers=8) as pool:
  for future in as_completed([pool.submit(fetch,i) for i in todo if i not in done]):
   i=future.result()
   done.add(i);donefile.write_text(json.dumps(sorted(done)))
   if len(done)%10==0:print(json.dumps({'chunks':len(done),'total':len(todo),'seconds':round(time.time()-start,1)}),flush=True)
 h=hashlib.sha256()
 with target.open('rb') as f:
  for b in iter(lambda:f.read(4*1024**2),b''):h.update(b)
 if h.hexdigest()!=expected:raise ValueError('Official wheel SHA256 mismatch')
 (folder/'torch_wheel_provenance.json').write_text(json.dumps({'url':url,'sha256':expected,'bytes':size,'verification':'matched official PyTorch index'},indent=2));print('VERIFIED',target,flush=True)
if __name__=='__main__':main()
