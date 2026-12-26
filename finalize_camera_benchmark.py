"""Merge the conditional fallback results without hiding initial failures."""
import json,copy
from pathlib import Path
root=Path(__file__).resolve().parent;folder=root/'camera_benchmark'
base=json.loads((folder/'UNSEEN_CAMERA_BENCHMARK.json').read_text())
fallback=json.loads((folder/'STRICT_FALLBACK_CHECK.json').read_text())
report=copy.deepcopy(base)
report.pop('training_or_calibration_performed',None)
report.update(model_training_performed=False,cross_photo_sensor_calibration_performed=False,per_photo_optical_fit=True,
              runtime_kind='Offline evaluation including exhaustive fallback diagnostics; deployment caps fallback at two region sizes.')
report['candidate_before_strict_fallback_identified']=base['candidate_identified']
for row in report['cases']:
    extra=next((r for r in fallback if r['id']==row['id']),None)
    if extra is None:continue
    previous=copy.deepcopy(row['phases']['candidate']);row['phases']['candidate_before_fallback']=previous
    row['strict_fallback_check']=extra
    if extra['status']=='catalogue_identified':
        row['phases']['candidate']=copy.deepcopy(extra)
    row['phases']['candidate']['seconds']=previous['seconds']+extra['seconds']
report['candidate_identified']=sum(r['phases']['candidate']['status']=='catalogue_identified' for r in report['cases'])
report['evaluation_used_for_development']=True
report['limitations'].append('The fallback was developed after initial recognition failures were inspected. This is a development/regression evaluation, not a fully blind final benchmark.')
(folder/'FINAL_CAMERA_EVALUATION.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('Previous',report['previous_identified'],'candidate',report['candidate_identified'],'of',len(report['cases']),flush=True)
