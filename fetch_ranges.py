import argparse,hashlib,json,os,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
import requests
def main():
 p=argparse.ArgumentParser();p.add_argument('record_json');p.add_argument('key');p.add_argument('output');a=p.parse_args()
 d=json.loads(Path(a.record_json).read_text());f=next(x for x in d['files'] if x['key']==a.key);size=f['size'];url=f['links']['self'];dst=Path(a.output);chunk=8*1024**2
 donefile=dst.with_suffix(dst.suffix+'.chunks.json');done=set(json.loads(donefile.read_text()) if donefile.exists() else [])
 if not dst.exists():done=set()
 if not done:
  with dst.open('wb') as w:w.truncate(size)
 def fetch(i):
  lo=i*chunk;hi=min(size-1,lo+chunk-1)
  for attempt in range(6):
   try:
    r=requests.get(url,headers={'Range':f'bytes={lo}-{hi}'},timeout=(12,35));r.raise_for_status()
    if r.status_code!=206 or len(r.content)!=hi-lo+1:raise ValueError('Bad Range response')
    with dst.open('r+b') as w:w.seek(lo);w.write(r.content)
    return i
   except Exception as e:
    print('RETRY',i,attempt,type(e).__name__,flush=True)
    if attempt==5:raise
 with ThreadPoolExecutor(max_workers=5) as pool:
  for fut in as_completed([pool.submit(fetch,i) for i in range((size+chunk-1)//chunk) if i not in done]):
   done.add(fut.result());donefile.write_text(json.dumps(sorted(done)));print('chunks',len(done),'of',(size+chunk-1)//chunk,flush=True)
 alg,expected=f['checksum'].split(':');h=hashlib.new(alg)
 with dst.open('rb') as r:
  for b in iter(lambda:r.read(4*1024**2),b''):h.update(b)
 if h.hexdigest()!=expected:raise ValueError('Publisher checksum mismatch')
 print('VERIFIED',dst,flush=True)
if __name__=='__main__':main()
