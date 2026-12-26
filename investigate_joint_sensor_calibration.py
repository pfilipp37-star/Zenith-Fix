"""GPS-free joint sensor-bias/axis experiment with leave-one-exposure-out checks."""
import json
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from zenith.navigation import unit_rows,solve_from_gravity
from zenith.calibration import apple_metadata_up

root=Path(__file__).resolve().parent
series=json.loads((root/'capture_series/real_series_alignment_predictions.json').read_text())
manifest=json.loads((root/'capture_series/search_20261226/manifest.json').read_text(encoding='utf-8'))
attitudes=np.array([r['rotation_camera_to_itrs'] for r in series['input_rows']])
raw=[]
for row in series['input_rows']:
    metadata=next(m for m in manifest if m.get('sha256')==row['photo_sha256'])
    acceleration=np.array(metadata['apple_acceleration_vector'])
    raw.append(acceleration[[1,0,2]])
raw=np.array(raw)
normal0=unit_rows(np.mean(np.einsum('nij,nj->ni',attitudes,unit_rows(raw)),axis=0))
u=unit_rows(np.cross(normal0,np.eye(3)[np.argmin(np.abs(normal0))]));v=np.cross(normal0,u)
def unpack(x):
    rotation=Rotation.from_rotvec(x[:3]).as_matrix()
    return rotation,x[3:6],unit_rows(normal0+x[6]*u+x[7]*v)
def fit(mask):
    def residual(x):
        rotation,bias,normal=unpack(x)
        up=unit_rows(raw-bias)@rotation.T
        return (np.einsum('nij,nj->ni',attitudes[mask],up[mask])-normal).ravel()
    return least_squares(residual,np.zeros(8),bounds=([-np.deg2rad(3)]*3+[-.03]*3+[-.2]*2,[np.deg2rad(3)]*3+[.03]*3+[.2]*2),
                         x_scale=[.01]*3+[.01]*3+[.01]*2,loss='soft_l1',f_scale=np.deg2rad(.1),max_nfev=2000,
                         ftol=1e-12,gtol=1e-12,xtol=1e-12)
def separation(a,b):
    return np.rad2deg(np.arctan2(np.linalg.norm(np.cross(a,b),axis=-1),np.sum(a*b,axis=-1)))
mask=np.ones(len(raw),dtype=bool)
full=fit(mask);rotation,bias,normal=unpack(full.x)
up=unit_rows(raw-bias)@rotation.T
angles=separation(np.einsum('nij,nj->ni',attitudes,up),normal)
sv=np.linalg.svd(full.jac,compute_uv=False)
folds=[]
for k in range(len(raw)):
    train=mask.copy();train[k]=False
    result=fit(train);r,b,n=unpack(result.x)
    predicted=attitudes[k]@r@unit_rows(raw[k]-b)
    folds.append({'omitted':series['input_rows'][k]['name'],'heldout_error_deg':float(separation(predicted,n)),
                  'parameters':result.x.tolist()})
checks={'series_rms_deg':float(np.sqrt(np.mean(angles**2))),
        'max_leave_one_exposure_out_error_deg':max(r['heldout_error_deg'] for r in folds),
        'condition_number':float(sv[0]/sv[-1]),'bias_not_on_bound':bool(np.max(np.abs(bias))<.029)}
accepted=checks['series_rms_deg']<.1 and checks['max_leave_one_exposure_out_error_deg']<.15 and checks['condition_number']<1000 and checks['bias_not_on_bound']
report={'parameters':full.x.tolist(),'checks':checks,'folds':folds,'internal_checks_passed':bool(accepted),
        'gps_used_for_fit':False,'controls_used_for_fit':False,'deployed':False,'predictions':[]}
for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
    state=json.loads((root/'navigation_runs'/ident/'status.json').read_text());plate=state['result']['plate']
    a=np.array(state['metadata']['apple_acceleration_vector'])[[1,0,2]]
    prediction=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],rotation@unit_rows(a-bias),
                                 orientation_source='apple_documented_nominal_axes')
    report['predictions'].append({'id':ident,'prediction':prediction})
(root/'capture_series/joint_sensor_predictions.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('Joint fit',checks,'accepted',bool(accepted),'bias',bias,flush=True)
print('Frozen predictions',[(r['id'],r['prediction']['latitude'],r['prediction']['longitude']) for r in report['predictions']],flush=True)
