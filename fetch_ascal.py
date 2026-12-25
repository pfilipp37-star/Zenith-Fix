import hashlib,json,os,time,zipfile,shutil
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parent
def main():
 d=json.loads((ROOT/'audit/zenodo_23764194.json').read_text(encoding='utf-8'))
 out=ROOT/'data/ascal';out.mkdir(parents=True,exist_ok=True)
 for f in d['files']:
  if f['key']=='skyfit2_comparison.zip':continue
  dst=out/f['key']; part=dst.with_suffix(dst.suffix+'.partial')
  if not dst.exists() or dst.stat().st_size!=f['size']:
   print('DOWNLOAD',f['key'],f['size'],flush=True)
   url=f['links']['self'];start=time.time()
   for attempt in range(4):
    try:
     with requests.get(url,stream=True,timeout=(20,90)) as r:
      r.raise_for_status()
      with part.open('wb') as w:
       for b in r.iter_content(1024**2):w.write(b)
     if part.stat().st_size!=f['size']:raise ValueError('Size mismatch')
     os.replace(part,dst);break
    except Exception as e:
     print(type(e).__name__,str(e)[:150],flush=True)
     if attempt==3:raise
   print('DOWNLOADED',dst.name,round(time.time()-start,1),flush=True)
  algorithm,expected=f['checksum'].split(':');h=hashlib.new(algorithm)
  with dst.open('rb') as r:
   for b in iter(lambda:r.read(1024**2),b''):h.update(b)
  if h.hexdigest()!=expected:raise ValueError('Zenodo checksum mismatch '+dst.name)
  if dst.suffix=='.zip':
   with zipfile.ZipFile(dst) as z:
    for i in z.infolist():
     target=(out/dst.stem/i.filename).resolve()
     if not target.is_relative_to((out/dst.stem).resolve()):raise ValueError('Unsafe ZIP path')
     if i.is_dir():target.mkdir(parents=True,exist_ok=True);continue
     target.parent.mkdir(parents=True,exist_ok=True)
     if not target.exists() or target.stat().st_size!=i.file_size:
      with z.open(i) as r,target.open('wb') as w:shutil.copyfileobj(r,w)
   print('EXTRACTED',dst.name,len(z.infolist()),flush=True)
 print('COMPLETE',flush=True)
if __name__=='__main__':main()
