"""Estimate camera/IMU angular alignment from a stationary-site sky series.

No reference latitude/longitude is accepted. The common local vertical is an
unknown shared by all observations. Requires diverse camera pointings.
"""
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from .navigation import unit_rows

def fit_alignment(attitudes_camera_to_itrs,up_camera_nominal):
    attitudes=np.asarray(attitudes_camera_to_itrs,float)
    up=unit_rows(up_camera_nominal)
    n=len(up)
    if attitudes.shape!=(n,3,3) or n<6:raise ValueError('At least six independent pointings at one fixed site are required')
    if not np.isfinite(attitudes).all() or not np.allclose(attitudes@attitudes.transpose(0,2,1),np.eye(3),atol=1e-5) or not np.allclose(np.linalg.det(attitudes),1,atol=1e-5):raise ValueError('Invalid camera attitudes')
    normal0=unit_rows(np.mean(np.einsum('nij,nj->ni',attitudes,up),axis=0))
    seed=np.eye(3)[np.argmin(np.abs(normal0))]
    u=unit_rows(np.cross(normal0,seed));v=np.cross(normal0,u)
    def unpack(x):return Rotation.from_rotvec(x[:3]).as_matrix(),unit_rows(normal0+x[3]*u+x[4]*v)
    def residual(x):
        correction,normal=unpack(x)
        mapped=np.einsum('nij,nj->ni',attitudes,up@correction.T)
        return (mapped-normal).ravel()
    result=least_squares(residual,np.zeros(5),bounds=([-np.deg2rad(5)]*3+[-.3,-.3],[np.deg2rad(5)]*3+[.3,.3]),loss='soft_l1',f_scale=np.deg2rad(.05),max_nfev=1000)
    singular=np.linalg.svd(result.jac,compute_uv=False)
    if singular[-1]<1e-3 or singular[0]/singular[-1]>1000:raise ValueError('Camera pointings do not constrain alignment; add different roll and tilt angles')
    if np.any(np.abs(result.x[:3])>np.deg2rad(4.9)):raise ValueError('Alignment reached its bounds; inspect sensor conventions')
    correction,normal=unpack(result.x)
    mapped=unit_rows(np.einsum('nij,nj->ni',attitudes,up@correction.T))
    angles=np.rad2deg(np.arctan2(np.linalg.norm(np.cross(mapped,normal),axis=1),mapped@normal))
    return {'nominal_camera_to_calibrated_camera':correction.tolist(),'series_residual_rms_deg':float(np.sqrt(np.mean(angles**2))),
            'pointings':n,'condition_number':float(singular[0]/singular[-1]),'gps_used':False,
            'status':'requires_independent_capture_validation','assumptions':['One fixed location','One camera and unchanged image processing','Synchronized capture-time gravity and UTC'],
            'geographic_accuracy_m':None}
