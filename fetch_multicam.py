"""Fetch explicit observatory originals; preserve compressed downloads and native FITS."""
import bz2
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import time
import urllib.request
from astropy.io import fits
from unlzw3 import unlzw

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'data/multicam'
JOBS=[]
for name in ['2026_09_12__22_30_03','2026_09_12__23_30_23','2026_09_13__00_30_11','2026_09_13__01_30_04']:
    JOBS.append({'id':'MMT_'+name,'location_id':'MMT_MtHopkins','camera':'MMT skycam; native FITS camera identity from header',
        'url':'https://skycam.mmto.arizona.edu/skycam/archive/2026-09-12/'+name+'.fits.bz2',
        'source_page':'https://skycam.mmto.arizona.edu/skycam/archive/2026-09-12/',
        'license':'not explicitly declared in public scientific archive; no redistribution or commercial grant inferred',
        'credit':'MMT Observatory, University of Arizona / Smithsonian Institution','compression':'bz2',
        'lat':31.686667,'lon':-110.884167,'elev_m':2606,'split':'train'})
for stamp in ['2026-09-12T07:00:39.004','2026-09-12T04:02:30.002']:
    JOBS.append({'id':'MASCOT_'+stamp.replace(':','-'),'location_id':'ESO_Paranal_MASCOT',
        'camera':'ESO MASCOT monochrome CCD','url':'https://dataportal.eso.org/dataPortal/file/MASCOT.'+stamp,
        'source_page':'https://archive.eso.org/','license':'public ESO scientific archive data; acknowledgement required; raw-data CC licence not asserted',
        'credit':'ESO Science Archive Facility / MASCOT','compression':'Z',
        'lat':-24.6276,'lon':-70.4051,'elev_m':2648,'split':'train'})


def sha(b):return hashlib.sha256(b).hexdigest()


def fetch(job):
    result=dict(job);folder=OUT/job['location_id'];folder.mkdir(parents=True,exist_ok=True)
    native=folder/(job['id']+'.fits');original=folder/(job['id']+'.fits.'+job['compression'])
    try:
        if not original.exists():
            if shutil.disk_usage(ROOT).free<3*1024**3:raise RuntimeError('Less than 3GiB free')
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(job['url'],timeout=35) as r:
                        blob=r.read(40*1024**2+1)
                        if len(blob)>40*1024**2:raise ValueError('Original exceeds per-file budget')
                        result['http_headers']=dict(r.headers)
                    temp=original.with_suffix(original.suffix+'.partial');temp.write_bytes(blob);temp.replace(original);break
                except Exception:
                    if attempt==2:raise
                    time.sleep(1)
        encoded=original.read_bytes()
        decoded=bz2.decompress(encoded) if job['compression']=='bz2' else unlzw(encoded)
        if not native.exists():native.write_bytes(decoded)
        elif native.read_bytes()!=decoded:raise ValueError('Existing native original differs')
        with fits.open(native) as hdus:
            hdus.verify('exception');hdu=next(h for h in hdus if h.data is not None);h=hdu.header
            result.update(shape=list(hdu.data.shape),header={k:str(h.get(k,'')) for k in ['DATE-OBS','EXPTIME','EXPOSURE','INSTRUME','TELESCOP','BUNIT','NCOMBINE','NAXIS1','NAXIS2','XBINNING','YBINNING','CCD-TEMP']})
        result.update(status='original_downloaded_and_decoded',path=native.relative_to(ROOT).as_posix(),
            compressed_path=original.relative_to(ROOT).as_posix(),sha256=sha(decoded),compressed_sha256=sha(encoded),
            bytes=len(decoded),compressed_bytes=len(encoded),original_resolution_preserved=True,
            publisher_sha256_available=False)
    except Exception as e:result.update(status='failed',error=type(e).__name__+': '+str(e))
    print(json.dumps(result,ensure_ascii=True),flush=True);return result


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(fetch,JOBS))
    (OUT/'sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__=='__main__':main()
