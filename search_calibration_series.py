"""Download published full-original links and audit a GPS-free metadata whitelist."""
import re, json, hashlib, csv
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from PIL import Image
from zenith.plate import normalise_photo

root=Path(__file__).resolve().parent
folder=root/'capture_series/search_20261226';folder.mkdir(parents=True,exist_ok=True)
pages=[
 'https://www.tomsguide.com/phones/i-tried-astrophotography-on-the-iphone-16-pro-max-vs-galaxy-s24-ultra-vs-pixel-9-pro-xl-heres-the-phone-that-won-me-over',
 'https://www.tomsguide.com/phones/iphones/i-shot-over-1-000-photos-with-the-iphone-16-pro-max-and-the-iphone-17-pro-max-has-its-work-cut-out-for-itself',
 'https://www.tomsguide.com/phones/iphones/i-tried-astrophotography-on-my-iphone-16-pro-max-to-shoot-galaxies-nebulas-and-star-clusters-these-were-my-best-captures']
heldout={'d9b20d3d13c03c86688a690ab1bbf03092a28e3a4a806273430fd4486e1818ba',
         'dafbdf42cf939ae32562bd8beb7a1264dd35fb12764e262398435bddef126d7f'}
tasks=[]
for page_index,page in enumerate(pages):
    cache=folder/f'page_{page_index}.html'
    if cache.exists():text=cache.read_text(encoding='utf-8')
    elif page_index==2:
        text=Path('C:/Codex/zenith-fix/reports/navigation/toms_page.html').read_text(encoding='utf-8')
        cache.write_text(text,encoding='utf-8')
    else:
        response=requests.get(page,timeout=35);response.raise_for_status()
        text=response.text;cache.write_text(text,encoding='utf-8')
    urls=list(dict.fromkeys(re.findall(r'class="surroundings__view-original" href="([^"]+)"',text)))
    tasks.extend((f'p{page_index}_{i:02d}',page,url) for i,url in enumerate(urls))
    print('page',page_index,'original links',len(urls),flush=True)
def download(task):
    ident,page,url=task;p=folder/(ident+'.jpg')
    try:
        if not p.exists():
            response=requests.get(url,timeout=35);response.raise_for_status()
            if len(response.content)>35_000_000:raise ValueError('Original exceeds per-file research budget')
            with Image.open(__import__('io').BytesIO(response.content)) as im:im.verify()
            p.write_bytes(response.content)
        sha=hashlib.sha256(p.read_bytes()).hexdigest()
        metadata=normalise_photo(p,folder/(ident+'.working.png'))
        (folder/(ident+'.working.png')).unlink()
        row={'id':ident,'file':str(p),'source_page':page,'source_original':url,'sha256':sha,
             'license':'John Velasco / Future; no open licence asserted; local evaluation only',
             'heldout':sha in heldout,**metadata}
        print(ident,metadata.get('model'),metadata.get('focal_35mm'),metadata.get('utc_from_exif'),'heldout' if row['heldout'] else '',flush=True)
        return row
    except Exception as e:return {'id':ident,'source_page':page,'source_original':url,'error':str(e)}
with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(download,tasks))
seen={}
for row in rows:
    sha=row.get('sha256')
    if sha:row['duplicate_of']=seen.setdefault(sha,row['id']) if sha in seen else None;seen.setdefault(sha,row['id'])
(folder/'manifest.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
fields=['id','file','source_page','source_original','sha256','license','heldout','duplicate_of','model','focal_35mm','focal_mm','utc_from_exif','width','height','multi_frame','zenith_tilt_deg','error']
with (folder/'manifest.csv').open('w',newline='',encoding='utf-8-sig') as f:
    writer=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
print('Saved',len(rows),'rows; unique originals',len(seen),flush=True)
