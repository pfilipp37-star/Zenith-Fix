"""Recover publisher RAW samples; filter/no-filter pairs remain quarantined candidates."""
import hashlib,json,shutil,subprocess,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
URL='https://s3.amazonaws.com/lonelyspeck/purenight/lonely-speck-pure-night-raw-image-samples-3-shots.zip'
def main():
 archive=ROOT/'data/gallery/purenight_three_raw.zip'
 if not zipfile.is_zipfile(archive):
  subprocess.run(['curl.exe','--fail','--location','--connect-timeout','20','--max-time','120','--continue-at','-','--output',str(archive),URL],check=True)
 rows=[]
 with zipfile.ZipFile(archive) as z:
  for i in z.infolist():
   if i.is_dir():continue
   dst=ROOT/'data/gallery/purenight'/Path(i.filename).name;dst.parent.mkdir(exist_ok=True)
   if not dst.exists() or dst.stat().st_size!=i.file_size:
    with z.open(i) as q,dst.open('wb') as w:shutil.copyfileobj(q,w)
   if dst.suffix.lower() not in ['.dng','.arw','.cr2','.nef']:continue
   n=55 if 'alabama' in dst.name else (54 if 'new-zealand' in dst.name else 53)
   rows.append({'gallery_id':n,'related_gallery_ids':[53,54,55],'path':dst.relative_to(ROOT).as_posix(),
    'source_page':'https://www.lonelyspeck.com/purenight/','original_url':URL,
    'status':'publisher_DNG_sample_archive; candidate_group_exact_card_and_capture_pipeline_unverified; quarantine',
    'license':'CC-BY-NC-SA-4.0 as gallery; independently verify archive conditions',
    'sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'bytes':dst.stat().st_size,'is_raw':True})
 (ROOT/'audit/gallery_purenight.json').write_text(json.dumps(rows,indent=2));print('Publisher DNG candidates',len(rows))
if __name__=='__main__':main()
