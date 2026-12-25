import hashlib,json,shutil
from pathlib import Path
import torch
ROOT=Path(__file__).resolve().parent
def main():
 candidates=[]
 for epoch in [1,2]:
  p=ROOT/f'reports/validation_epoch{epoch}.json'
  if p.exists():
   m=json.loads(p.read_text());fp=sum(x['verified_background_false_positives'] for x in m['images']);candidates.append((m['recall_on_partial_labels'],-fp,epoch,p))
 if not candidates:raise ValueError('No validation measurements')
 recall,negative_fp,epoch,report=max(candidates)
 checkpoint=ROOT/f'runs/prototype/epoch_{epoch:03d}.pt';c=torch.load(checkpoint,map_location='cpu',weights_only=True)
 init=torch.load(ROOT/'runs/prototype/initialization.pt',map_location='cpu',weights_only=True)
 changed=sum(int(torch.count_nonzero(c['model'][k]!=v)) for k,v in init['model'].items())
 if changed==0:raise ValueError('Model has not changed from random initialization')
 out=ROOT/'weights/star_detector_prototype.pt';out.parent.mkdir(exist_ok=True)
 bundle={k:c[k] for k in ['model','architecture','status','epoch','step','training_images','data_fingerprint']}
 bundle.update(threshold=.5,training_source='https://zenodo.org/records/23764194',training_source_license='CC-BY-4.0',
    validation_selection='highest partial-catalogue recall, then fewest reviewed-background FP; test not used for selection',
    limitations='Sparse silver labels, one training camera; precision/AP and geographic accuracy not established')
 torch.save(bundle,out);digest=hashlib.sha256(out.read_bytes()).hexdigest()
 selection={'selected_epoch':epoch,'completed_training_epochs':2,'training_steps_in_selected_weights':c['step'],'validation_partial_recall':recall,'validation_reviewed_background_false_positives':-negative_fp,
   'changed_tensor_elements_from_random_initialization':changed,'weights':out.relative_to(ROOT).as_posix(),'weights_sha256':digest,
   'selection_criterion':bundle['validation_selection'],'precision':None,'geographic_accuracy_m':None}
 (ROOT/'reports/selection.json').write_text(json.dumps(selection,indent=2));shutil.copyfile(report,ROOT/'reports/validation.json');print(json.dumps(selection,indent=2))
if __name__=='__main__':main()
