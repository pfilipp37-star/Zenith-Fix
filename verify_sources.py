"""Verify publisher archive digests; checksums are integrity checks, not image authenticity proof."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
 record=json.loads((ROOT/'audit/zenodo_12804613.json').read_text(encoding='utf-8'));files={f['key']:f for f in record['files']};rows=[]
 for r in json.loads((ROOT/'audit/archives.json').read_text()):
  p=Path(r['archive']);key='WESTE.zip' if p.name=='WESTE(1).zip' else p.name;pub=files[key];alg,expected=pub['checksum'].split(':');h=hashlib.new(alg)
  with p.open('rb') as f:
   for b in iter(lambda:f.read(4*1024**2),b''):h.update(b)
  match=h.hexdigest()==expected and p.stat().st_size==pub['size'];rows.append({'archive':str(p),'published_key':key,'algorithm':alg,'publisher_checksum':expected,'match':match,'sha256':r['sha256']});print(p.name,match,flush=True)
 (ROOT/'audit/publisher_archive_checksums.json').write_text(json.dumps(rows,indent=2))
 if not all(r['match'] for r in rows):raise ValueError('Publisher archive integrity mismatch')
if __name__=='__main__':main()
