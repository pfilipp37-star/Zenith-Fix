"""Package code, trained prototype, manifest, annotations, metrics and resumable weights.

Original photos and environments remain local to avoid duplicating tens of gigabytes.
"""
import csv,hashlib,json,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def main():
 files=[]
 for pattern in ['*.py','*.ps1','*.cmd','*.md','*.html','*.ini','requirements*.txt','zenith/*.py','tests/*.py',
  'weights/*.pt','annotations/*.json','reports/*.json','runs/prototype/*.json','runs/prototype/*.jsonl','runs/prototype/*.pt',
  'runs/pilot/config.json','runs/pilot/metrics.jsonl','runs/benchmark_b4/*.json','runs/benchmark_b4/*.jsonl',
  'reports/*_candidates.csv.gz','runs/auto/settings.json','runs/auto/state.json','runs/auto/status.json',
  'annotations_v6_reviewed/*.json','reports/multicam_v6/*.json','reports/multicam_v6/*.pt','manifest_v6_reviewed.csv',
  'runs/multicam_v6b/*.pt','runs/multicam_v6b/*.json','runs/multicam_v6b/*.jsonl',
  'data/multicam/sources.json','data/multicam/labels/*/*.json','audit/multicam/*.json']:
  files.extend(ROOT.glob(pattern))
 for pattern in ['reports/fix_v7/*.json','runs/fix_v7/pilot_step1200.pt','runs/fix_v7/initialization.pt','runs/fix_v7/*.json','runs/fix_v7/*.jsonl','audit/fix_v7_pilot.log']:
  files.extend(ROOT.glob(pattern))
 files.append(ROOT/'manifest.csv')
 for name in ['archives.json','publisher_archive_checksums.json','inventory_summary.json','final_inventory.json','gallery_card_status.json',
  'gallery_resolution.json','gallery_recovery.json','gallery_recovery_extra.json','gallery_skitter.json','gallery_drive.json','gallery_purenight.json',
  'ascal_inventory.json','geometry_roundtrip.json','discovery.json','tests.log','integration_smoke.log','training.log']:
  p=ROOT/'audit'/name
  if p.exists():files.append(p)
 files.append(ROOT/'dependencies/torch_wheel_provenance.json')
 files=sorted(set(p for p in files if p.is_file()));hashes=[];snapshots={}
 # Hash exactly the bytes packaged, including progress files updated by a live trainer.
 for p in files:
  blob=p.read_bytes();name=p.relative_to(ROOT).as_posix();snapshots[name]=blob
  hashes.append({'path':name,'bytes':len(blob),'sha256':hashlib.sha256(blob).hexdigest()})
 check=ROOT/'ARTIFACTS.csv'
 with check.open('w',newline='',encoding='utf-8-sig') as f:
  w=csv.DictWriter(f,fieldnames=['path','bytes','sha256']);w.writeheader();w.writerows(hashes)
 snapshots[check.name]=check.read_bytes();dest=ROOT/'ZenithFix_v7_bundle.zip'
 with zipfile.ZipFile(dest,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for name,blob in snapshots.items():z.writestr(name,blob)
 with zipfile.ZipFile(dest) as z:
  bad=z.testzip()
  if bad:raise ValueError('Package integrity failed: '+bad)
 print(json.dumps({'bundle':str(dest),'bytes':dest.stat().st_size,'files':len(snapshots),'sha256':hashlib.sha256(dest.read_bytes()).hexdigest(),'original_photos_included':False},indent=2))
if __name__=='__main__':main()
