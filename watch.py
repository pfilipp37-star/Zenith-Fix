"""Read-only console status: verified counts, epoch/loss/time/GPU and free disk."""
import argparse,json,shutil,subprocess,time
from pathlib import Path
def main():
 p=argparse.ArgumentParser();p.add_argument('--run',default='runs/prototype');p.add_argument('--once',action='store_true');a=p.parse_args()
 while True:
  status={};p=Path(a.run)/'metrics.jsonl'
  if p.exists():
   with p.open('rb') as f:f.seek(max(0,p.stat().st_size-8192));lines=f.read().decode('utf-8',errors='replace').splitlines()
   if lines:
    try:status=json.loads(lines[-1])
    except ValueError:pass
  inv=Path('audit/inventory_summary.json')
  if inv.exists():status['technically_checked_photos']=json.loads(inv.read_text())['photos']
  final=Path('audit/final_inventory.json')
  if final.exists():status['technically_checked_photos']=json.loads(final.read_text())['photo_records']
  status['free_disk_gib']=round(shutil.disk_usage('.').free/1024**3,2)
  r=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True)
  status['gpu_util_memory_temp_power']=r.stdout.strip();print(json.dumps(status,ensure_ascii=False),flush=True)
  if a.once:break
  time.sleep(3)
if __name__=='__main__':main()
