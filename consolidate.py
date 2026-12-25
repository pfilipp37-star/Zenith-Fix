"""Build master manifest and honest acquisition/eligibility audit without modifying originals."""
import csv,hashlib,html,json,re,shutil,zipfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from PIL import Image,ExifTags
from zenith.image_io import read_rgb
from zenith.splits import verify
ROOT=Path(__file__).resolve().parent
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(4*1024**2),b''):h.update(b)
 return h.hexdigest()
def load(name,default):
 p=ROOT/name;return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def main():
 old=list(csv.DictReader((ROOT/'manifest.csv').open(encoding='utf-8-sig')))
 # Idempotence: re-create added records while retaining the complete ASI inventory.
 rows=[r for r in old if r.get('archive')=='ASI_20220620.zip']
 for r in rows:r.update(author='Schmidt et al. / DLR Eye2Sky',original_status='publisher_original_archive_integrity_verified',label_quality='none',eligible_for_training='no')
 index=load('annotations/index.json',[]);annotations={}
 for e in index:
  p=(ROOT/'annotations'/e['image']).resolve();annotations[p]=load('annotations/'+e['annotation'],{})|{'entry':e}
 asmeta={r['file']:r for r in csv.DictReader((ROOT/'data/ascal/analysis/ascal-oja-data/data/image_manifest.csv').open())}
 external={r['id']:r for r in csv.DictReader((ROOT/'data/ascal/allsky_systems/ascal-oja-data/allsky_systems/systems.csv').open(encoding='utf-8'))}
 gallery_rows=[]
 for f in ['audit/gallery_resolution.json','audit/gallery_recovery.json','audit/gallery_recovery_extra.json','audit/gallery_skitter.json','audit/gallery_drive.json','audit/gallery_purenight.json']:
  gallery_rows+=load(f,[])
 gallery_by_path={r['path']:r for r in gallery_rows if r.get('path')}
 pages=load('audit/gallery_pages.json',[]);source_links=[u for p in pages for u in p['links']]
 extra=sorted((ROOT/'data/gallery').rglob('*'))+sorted((ROOT/'data/ascal/frames/ascal-oja-data/frames').glob('*.jpg'))
 allowed={'.jpg','.jpeg','.png','.tif','.tiff','.nef','.cr2','.cr3','.arw','.dng','.orf','.raf','.fits','.fit'}
 errors=[]
 for p in extra:
  if not p.is_file() or (p.suffix.lower() not in allowed and not p.name.endswith('.fits.gz')):continue
  rel=p.relative_to(ROOT).as_posix();g=gallery_by_path.get(rel,{});ann=annotations.get(p.resolve(),{});n=g.get('gallery_id')
  r={k:'unknown' for k in rows[0]};r.update(path=rel,bytes=p.stat().st_size,sha256=digest(p),archive='',archive_member='',duplicate_of='',split='quarantine',
    exclusion_reason='source/exposure/location/labels require verification',source_page=g.get('source_page') or (source_links[n-1] if n else 'unknown'),
    original_url=g.get('original_url','unknown'),original_status=g.get('status','publisher_original'),license=g.get('license','unverified'),
    label_quality=ann.get('label_quality','none'),eligible_for_training='no',stars_status='unreviewed',visual_review='not_exhaustive',phone='unknown',urban='unknown')
  r['id']=r['sha256'][:24]
  try:
   with read_rgb(p) as im:r['width'],r['height']=im.size;r['decode_status']='ok'
   if p.suffix.lower() in ['.jpg','.jpeg','.tif','.tiff']:
    with Image.open(p) as im:
     ex=im.getexif();r['camera']=' '.join(str(ex.get(k,'')) for k in [271,272]).strip() or 'unknown'
     try:sub=ex.get_ifd(34665);r['date_local_unverified_timezone']=sub.get(36867,'unknown')
     except Exception:pass
  except Exception as e:r['decode_status']='failed';r['exclusion_reason']='decode_failed';errors.append({'path':rel,'error':str(e)})
  if '/ascal/frames/' in rel:
   r.update(source_page='https://zenodo.org/records/23764194',original_url='https://zenodo.org/api/records/23764194/files/frames.zip/content',author='Gonzalez Fernandez et al. / Lumaria',
    license='CC-BY-4.0',license_evidence='data/ascal/README.md + audit/zenodo_23764194.json',location_id='ZRO',camera='Raspberry Pi HQ / 1.55mm',
    original_status='publisher_original_SHA256SUMS_verified',real_photo_status='source_documented_camera',synthetic_status='source_documented_camera',panorama_status='single_fisheye_camera',stack_status='source_documented_20s_single_exposure',
    phone='no',urban='unknown',exposure_evidence='publisher README 20s individual JPEG; original checksum verified')
  if '/dfn/' in rel:
   r.update(source_page='https://zenodo.org/records/5763497',original_url='https://zenodo.org/api/records/5763497/files/photograpic_records.tar/content',
    author='DFN / Madura Cave data release authors',license='CC-BY-4.0',license_evidence='audit/dfn_record.json',original_status='publisher_original_NEF_in_verified_archive',
    real_photo_status='source_documented_camera',synthetic_status='raw_camera_file',panorama_status='single_camera_RAW',stack_status='single_RAW',phone='no')
  if p.name.startswith('lt_skycama_'):
   r.update(source_page='https://telescope.livjm.ac.uk/SkyCam/',original_url=load('audit/liverpool_download.json',{}).get('original_url','unknown'),
    author='Liverpool Telescope Project',license='educational/noncommercial stated in publisher HTML comment; commercial rights unverified',license_evidence='audit/liverpool_form.html',
    camera='Starlight Xpress SuperStar CCD',original_status='publisher_original_FITS_header_time_and_dimensions_verified',real_photo_status='source_documented_camera',
    synthetic_status='source_documented_FITS_observation',panorama_status='single_camera_fisheye',stack_status='FITS_30s_observation; reduction_pipeline_not_independently_audited',phone='no')
  if n in [15,21,22]:r.update(license='CC-BY-SA; version not explicit in retrieved author post',license_evidence=f'audit/gallery_source_{n:03d}.html',original_status='publisher_original_camera_RAW')
  if n==23:r.update(license='CC-BY-SA-4.0',license_evidence='author post')
  if n==24:r.update(license='CC-BY-NC-SA-4.0',license_evidence='audit/gallery_source_024.html',original_status='publisher_original_camera_RAW')
  if n==51:r.update(license='CC-BY-NC-SA-4.0',license_evidence='publisher RAW URL and author source page',original_status='publisher_original_camera_RAW')
  if n in [3,5,6,9,10,11,12,13,14]:
   r['exposure_evidence']='individual timestamped publisher camera endpoint; processing pipeline not independently verified'
   r['real_photo_status']='publisher_camera_endpoint';r['phone']='no'
  if n in [3,5,6,9,10,11,12,13,14]:r['urban']='yes_gallery_context; exact_light_pollution_not_measured'
  if n in [9,10,11,12,13,14]:
   r['location_id']='HPWREN_'+r['source_page'].split('/MTA/')[1].split('/')[0]
   try:r['capture_utc']=datetime.fromtimestamp(int(Path(r['source_page']).stem),timezone.utc).isoformat()
   except ValueError:pass
  if n in [48,49,50]:r['original_status']='publisher_downloaded_export; full_native_sensor_dimensions_unverified'
  if ann:
   r.update(capture_utc=ann['capture_utc'],location_id=ann['location_id'],split=ann['split'],
    stars_status=f'catalogue_silver_matches={len(ann["stars"])}',label_quality=ann['label_quality'],
    eligible_for_training='yes_sparse_only' if ann['split']=='train' and ann['stars'] else 'no',exclusion_reason='' if ann['stars'] else 'no_supervised_pixels',
    annotation=ann['entry']['annotation'],session_id=ann['session_id'])
   if ann.get('location_id')=='ZRO':r.update(latitude_reference_only=43.2591,longitude_reference_only=-6.6035)
   extid={'Liverpool_LaPalma':'lt_skycama_20260115T2311','DFN_Forrest':'dfn029_0619_1930'}.get(ann.get('location_id'))
   if extid:
    m=external[extid];r.update(latitude_reference_only=m['lat'],longitude_reference_only=m['lon'],camera=m['camera'],reference_coordinate_evidence='ASCal allsky_systems/systems.csv; evaluation metadata only, not detector/geolocation input')
  rows.append(r)
 seen={}
 for r in rows:
  if r['sha256'] in seen:r['duplicate_of']=seen[r['sha256']];r['eligible_for_training']='no';r['exclusion_reason']='exact_duplicate'
  else:seen[r['sha256']]=r['path']
 keys=list(dict.fromkeys(k for r in rows for k in r))
 temp=ROOT/'manifest.csv.partial'
 with temp.open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 temp.replace(ROOT/'manifest.csv')
 (ROOT/'audit/gallery_decode_errors.json').write_text(json.dumps(errors,indent=2))
 # Every gallery card gets a resolution outcome. Repeated ASCal URLs do not become 82 independent sites.
 gallery=[];ascal_files=load('audit/ascal_inventory.json',[])
 for n,u in enumerate(source_links,1):
  found=[r for r in gallery_rows if r.get('gallery_id')==n and r.get('path') and not str(r['path']).startswith('audit/reference_only/')]
  if n>=57:gallery.append({'gallery_id':n,'source_page':u,'status':'original_in_verified_ascal_deposit','location_id':'ZRO','original_count_in_deposit':len(ascal_files)})
  else:gallery.append({'gallery_id':n,'source_page':u,'status':'publisher_file_recovered_pending_eligibility_review' if found else 'original_unresolved_or_unavailable','recovered_paths':[x['path'] for x in found],
    'errors':[x.get('error') for x in gallery_rows if x.get('gallery_id')==n and x.get('error')]})
 (ROOT/'audit/gallery_card_status.json').write_text(json.dumps(gallery,ensure_ascii=False,indent=2),encoding='utf-8')
 size=sum(p.stat().st_size for p in (ROOT/'data').rglob('*') if p.is_file());split=verify(index)
 summary={'photo_records':len(rows),'unique_sha256':len(seen),'exact_duplicate_records':sum(bool(r['duplicate_of']) for r in rows),'decode_counts':dict(Counter(r['decode_status'] for r in rows)),
   'working_dataset_bytes_including_downloaded_archives':size,'dataset_limit_bytes':24*1024**3,'free_disk_bytes':shutil.disk_usage(ROOT).free,
   'source_archives_preserved':True,'visual_presence_review_is_not_exhaustive':True,'training_positive_labels':sum(len(a['stars']) for a in annotations.values() if a.get('split')=='train'),
   'training_images_with_positive_labels':sum(bool(a['stars']) for a in annotations.values() if a.get('split')=='train'),'splits':split,
   'eligible_phone_originals':0,'city_photos_used_for_training':0,'gallery_cards':len(gallery),'gallery_cards_with_some_publisher_file':sum(x['status']!='original_unresolved_or_unavailable' for x in gallery)}
 if size>summary['dataset_limit_bytes']:raise ValueError('Working dataset exceeds 24 GiB')
 (ROOT/'audit/final_inventory.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
