"""Fit stationary accelerometer sphere without sky/GPS reference inputs."""
import json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
root=Path(__file__).resolve().parent
rows=json.loads((root/'capture_series/metadata.json').read_text())
training=[r for r in rows if r['index'] not in {'04','12'}]
a=np.array([r['apple_acceleration'] for r in training])
def fit(a):
    result=least_squares(lambda x:np.linalg.norm(a-x[:3],axis=1)-x[3],[0,0,0,1],bounds=([-.03,-.03,-.03,.97],[.03,.03,.03,1.03]),max_nfev=1000)
    s=np.linalg.svd(result.jac,compute_uv=False)
    return result.x,float(s[0]/s[-1])
x,condition=fit(a)
leave=[]
for i in range(len(a)):
    v,c=fit(np.delete(a,i,axis=0));leave.append(v[:3].tolist())
report={'bias_g':x[:3].tolist(),'radius_g':float(x[3]),'condition_number':condition,'fit_norm_rms_g':float(np.sqrt(np.mean((np.linalg.norm(a-x[:3],axis=1)-x[3])**2))),
    'training_indices':[r['index'] for r in training],'heldout_indices':['04','12'],'leave_one_out_bias_g':leave,'gps_used_for_fitting':False}
(root/'capture_series/accelerometer_bias_fit.json').write_text(json.dumps(report,indent=2))
print(json.dumps(report,indent=2),flush=True)
predictions=[]
from zenith.navigation import solve_from_gravity
from zenith.calibration import apple_metadata_up
for ident,index in [('f85278b9eee34b6792903bb54e306ec7','04'),('51e0d3e3c9914036a910dfab3fed4914','12')]:
    job=json.loads((root/'navigation_runs'/ident/'status.json').read_text());m=job['metadata'];p=job['result']['plate']
    corrected=np.array(m['apple_acceleration_vector'])-x[:3]
    corrected=corrected/np.linalg.norm(corrected)
    meta={**m,'apple_acceleration_vector':corrected.tolist()}
    up=apple_metadata_up(meta)
    prediction=solve_from_gravity(p['camera_rays'],p['ra_deg'],p['dec_deg'],p['utc'],up,orientation_source='apple_documented_nominal_axes')
    before=abs(np.linalg.norm(m['apple_acceleration_vector'])-x[3]);after=abs(np.linalg.norm(np.array(m['apple_acceleration_vector'])-x[:3])-x[3])
    predictions.append({'id':ident,'index':index,'prediction':prediction,'heldout_norm_residual_before_g':float(before),'heldout_norm_residual_after_g':float(after)})
(root/'capture_series/bias_corrected_predictions.json').write_text(json.dumps(predictions,indent=2))
print([(r['index'],r['prediction']['latitude'],r['prediction']['longitude'],r['heldout_norm_residual_before_g'],r['heldout_norm_residual_after_g']) for r in predictions])
