"""Lossless, resumable local archive inventory. Never writes into source folders."""
import argparse, csv, hashlib, io, json, os, shutil, time, zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path, PurePosixPath
from PIL import Image, ImageOps
import numpy as np

ROOT = Path(__file__).resolve().parent
SOURCE = Path(__import__('os').environ.get('ZENITH_SOURCE', 'zenih'))
FIELDS = ['id','path','archive','archive_member','bytes','sha256','width','height','decode_status',
          'source_page','original_url','license','license_evidence','capture_utc','location_id',
          'latitude_reference_only','longitude_reference_only','camera','exposure_evidence',
          'real_photo_status','stars_status','visual_review','synthetic_status','panorama_status',
          'stack_status','phone','urban','dhash','duplicate_of','split','exclusion_reason']

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(4*1024**2), b''): h.update(b)
    return h.hexdigest()

def safe_member(name):
    # ceilometer's published ZIP uses ../ceil/...; explicitly remap to archive-local ceil/.
    p=PurePosixPath(name.replace('\\','/'))
    parts=list(p.parts)
    if parts[:2]==['..','ceil']: parts=parts[1:]
    if p.is_absolute() or any(x in ('..','') or ':' in x for x in parts):
        raise ValueError(f'Unsafe archive member: {name}')
    return Path(*parts)

def extract():
    out=ROOT/'data'/'originals';out.mkdir(parents=True,exist_ok=True)
    archives=list(SOURCE.glob('*.zip')); total=0; inventory=[]
    for p in archives:
        if p.name=='ceilometer.zip': continue
        with zipfile.ZipFile(p) as z:
            total+=sum(i.file_size for i in z.infolist())
    if total>24*1024**3: raise RuntimeError('Unpacked dataset exceeds 24 GiB')
    existing=sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
    if shutil.disk_usage(ROOT).free < max(0,total-existing)+7*1024**3:
        raise RuntimeError('Insufficient disk space: preserve 7 GiB for dependencies/checkpoints')
    for p in archives:
        start=time.time(); dest=out/p.stem
        if p.name=='ceilometer.zip':
            inventory.append({'archive':str(p),'sha256':sha(p),'bytes':p.stat().st_size,'extraction_status':'deferred_non_photographic_netcdf_and_plots_to_preserve_cuda_install_space'})
            (ROOT/'audit'/'archives.json').write_text(json.dumps(inventory,indent=2),encoding='utf-8')
            print('DEFERRED non-photo ceilometer archive; original preserved',flush=True)
            continue
        with zipfile.ZipFile(p) as z:
            entries=z.infolist()
            for idx,i in enumerate(entries):
                target=dest/safe_member(i.filename)
                if not target.resolve().is_relative_to(dest.resolve()): raise ValueError('Path escape')
                if i.is_dir(): target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                if not target.exists() or target.stat().st_size!=i.file_size:
                    temp=target.with_name(target.name+'.partial')
                    with z.open(i) as src, open(temp,'wb') as dst: shutil.copyfileobj(src,dst,1024**2)
                    os.replace(temp,target)
                if idx%3000==0: print(json.dumps({'stage':'extract','archive':p.name,'entries':idx,'total':len(entries),'elapsed_s':round(time.time()-start,1)}),flush=True)
        inventory.append({'archive':str(p),'sha256':sha(p),'bytes':p.stat().st_size,'unpacked_bytes':sum(x.file_size for x in entries),'entries':len(entries)})
        (ROOT/'audit'/'archives.json').write_text(json.dumps(inventory,indent=2),encoding='utf-8')
        print('EXTRACTED',p.name,round(time.time()-start,1),flush=True)

def inventory():
    import yaml
    meta={}
    for p in (ROOT/'data'/'originals'/'asi_meta').rglob('*.yaml'):
        d=yaml.safe_load(p.read_text(encoding='utf-8'))
        if isinstance(d,dict) and d.get('camera_name'):meta.setdefault(d['camera_name'],[]).append(d)
    paths=sorted((ROOT/'data'/'originals'/'ASI_20220620').rglob('*.jpg'))
    def inspect(p):
        rel=p.relative_to(ROOT); s=p.relative_to(ROOT/'data'/'originals'/'ASI_20220620').parts[0]
        stamp=p.stem.split('_')[0];dt=datetime.strptime(stamp,'%Y%m%d%H%M%S').isoformat()+'Z'
        valid=[x for x in meta.get(s,[]) if str(x.get('mounted',''))[:10]<=dt[:10] and str(x.get('demounted','9999'))[:10]>dt[:10]]
        m=valid[0] if len(valid)==1 else {}
        row=dict.fromkeys(FIELDS,'unknown')
        row.update(id='',path=rel.as_posix(),archive='ASI_20220620.zip',archive_member=p.relative_to(ROOT/'data'/'originals'/'ASI_20220620').as_posix(),
           bytes=p.stat().st_size,sha256=sha(p),source_page='https://zenodo.org/records/12804613',
           original_url='https://zenodo.org/records/12804613/files/ASI_20220620.zip',license='CC-BY-SA-3.0',
           license_evidence='https://eye2sky.de/data/',capture_utc=dt,location_id=s,
           latitude_reference_only=m.get('latitude','unknown'),longitude_reference_only=m.get('longitude','unknown'),
           camera=m.get('camera_model','unknown'),exposure_evidence='individual original ASI JPG; filename exposure=160; physical integration not independently audited',
           real_photo_status='source_documented',stars_status='unreviewed',visual_review='not_reviewed',
           synthetic_status='source_documented_camera',panorama_status='fisheye_single_camera',stack_status='not_independently_verified',
           phone='no',urban='unknown',duplicate_of='',split='quarantine',exclusion_reason='no_verified_star_labels; single shared acquisition day')
        row['id']=row['sha256'][:24]
        try:
            with Image.open(p) as im:
                im.load();row['width'],row['height']=im.size;row['decode_status']='ok'
                # Only a fingerprint is resized. Saved originals remain byte-identical.
                a=np.asarray(im.convert('L').resize((9,8)),dtype=np.int16)
                row['dhash']=hex(sum(int(v)<<i for i,v in enumerate((a[:,1:]>a[:,:-1]).ravel())))[2:].zfill(16)
        except Exception as e: row['decode_status']=str(e);row['exclusion_reason']='decode_failed'
        return row
    dst=ROOT/'manifest.csv'; seen={}; counts=Counter();start=time.time()
    with dst.open('w',newline='',encoding='utf-8-sig') as f,ThreadPoolExecutor(max_workers=8) as pool:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader()
        for n,r in enumerate(pool.map(inspect,paths),1):
            if r['sha256'] in seen: r['duplicate_of']=seen[r['sha256']];r['exclusion_reason']='exact_duplicate'
            else: seen[r['sha256']]=r['path']
            counts[r['decode_status']]+=1;w.writerow(r)
            if n%500==0:
                f.flush();print(json.dumps({'stage':'decode_hash','photos_checked':n,'total':len(paths),'elapsed_s':round(time.time()-start,1),'counts':dict(counts)}),flush=True)
    (ROOT/'audit'/'inventory_summary.json').write_text(json.dumps({'photos':len(paths),'decode':dict(counts),'unique_sha256':len(seen),'seconds':time.time()-start},indent=2))

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['extract','inventory']);args=ap.parse_args()
    (ROOT/'audit').mkdir(exist_ok=True)
    extract() if args.stage=='extract' else inventory()
