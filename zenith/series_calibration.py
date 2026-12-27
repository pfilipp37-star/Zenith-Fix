"""Estimate camera/IMU angular alignment from a stationary-site sky series.

No reference latitude/longitude is accepted. The common local vertical is an
unknown shared by all observations. Requires diverse camera pointings.
"""
import math
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from .navigation import unit_rows

class CalibrationQualityError(ValueError):
    """The fit exists, but inconsistent observations make it unusable."""
    def __init__(self,message,diagnostics):
        super().__init__(message)
        self.diagnostics=diagnostics


def _correction_angle_deg(a,b):
    # Angle between two rotation matrices via the Frobenius inner product.
    cosine=(np.vdot(np.asarray(a,float),np.asarray(b,float))-1.0)/2.0
    return float(np.rad2deg(np.arccos(np.clip(cosine,-1.0,1.0))))


def fit_alignment_robust(attitudes_camera_to_itrs,up_camera_nominal,*,max_excluded_fraction=0.2,
                          loo_max_correction_shift_deg=.1,max_series_rms_deg=.1):
    """Robust series fit with automatic rejection and honest reporting.

    Order of attempts, most trusted first:
      1. the complete series;
      2. single-frame exclusions;
      3. pairs of exclusions — never more than max_excluded_fraction of the
         series, and never below six retained pointings.

    Every accepted fit must additionally survive leave-one-out refitting:
    removing any single retained frame may not shift the estimated sensor
    alignment by more than loo_max_correction_shift_deg. Thresholds are never
    relaxed to obtain a "calibration successful" label; a series that cannot
    pass is reported as rejected with its diagnostics.
    """
    attitudes=np.asarray(attitudes_camera_to_itrs,float)
    up=unit_rows(up_camera_nominal)
    n=len(up)
    if not np.isfinite(max_excluded_fraction) or not 0<=max_excluded_fraction<.5:
        raise ValueError('An exclusion budget below 50% of the series is required')
    if not np.isfinite(loo_max_correction_shift_deg) or loo_max_correction_shift_deg<=0:
        raise ValueError('A positive leave-one-out stability limit is required')
    cap=int(np.floor(max_excluded_fraction*n))
    from itertools import combinations
    candidate_sets=[()]
    for size in (1,2):
        if size<=cap:candidate_sets.extend(combinations(range(n),size))
    history=[];last_diagnostics=None
    for excluded in candidate_sets:
        keep=np.array([i for i in range(n) if i not in excluded],int)
        if len(keep)<6:break
        try:
            report=fit_alignment(attitudes[keep],up[keep],max_series_rms_deg=max_series_rms_deg)
        except (ValueError,CalibrationQualityError) as error:
            history.append({'excluded':list(excluded),'outcome':'rejected','reason':str(error)[:160]})
            if isinstance(error,CalibrationQualityError):last_diagnostics=error.diagnostics
            continue
        # Leave-one-out stability inside the retained series.
        shifts=[]
        for j in keep:
            sub=keep[keep!=j]
            if len(sub)<6:break
            try:loo=fit_alignment(attitudes[sub],up[sub],max_series_rms_deg=max_series_rms_deg)
            except (ValueError,CalibrationQualityError):
                shifts.append(math.inf);continue
            shifts.append(_correction_angle_deg(
                np.asarray(loo['nominal_camera_to_calibrated_camera']),
                np.asarray(report['nominal_camera_to_calibrated_camera'])))
        worst=max(shifts) if shifts else math.inf
        history.append({'excluded':list(excluded),'outcome':'fitted','loo_max_correction_shift_deg':None if not math.isfinite(worst) else worst})
        if not math.isfinite(worst) or worst>loo_max_correction_shift_deg:continue
        report.update(excluded_frames=[int(i) for i in excluded],excluded_count=len(excluded),
            exclusion_fraction=len(excluded)/n,exclusion_cap=cap,
            loo_max_correction_shift_deg=float(worst),loo_refits=len(shifts),
            status='accepted_full_series' if not excluded else 'accepted_with_exclusions',
            attempts_history=history,gps_used=False,
            stability_basis='leave_one_frame_out_refit',
            assumptions=report['assumptions']+['Excluded frames are reported, never hidden'])
        return report
    diagnostics=last_diagnostics or {'max_series_rms_deg':float(max_series_rms_deg),'pointings':n,'gps_used':False}
    diagnostics.update(status='rejected_robust_checks',exclusion_cap=cap,attempts_history=history,
        loo_max_correction_shift_deg=float(loo_max_correction_shift_deg))
    raise CalibrationQualityError(
        f'No subset within the exclusion budget ({cap} of {n} frames) produced a stable calibration; '
        'inspect mixed zoom, stabilization and sensor timing, or collect a more diverse series',
        diagnostics)


def fit_alignment(attitudes_camera_to_itrs,up_camera_nominal,*,max_series_rms_deg=.1):
    attitudes=np.asarray(attitudes_camera_to_itrs,float)
    up=unit_rows(up_camera_nominal)
    n=len(up)
    if not np.isfinite(max_series_rms_deg) or max_series_rms_deg<=0:
        raise ValueError('A positive finite calibration residual limit is required')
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
    report={'nominal_camera_to_calibrated_camera':correction.tolist(),'series_residual_rms_deg':float(np.sqrt(np.mean(angles**2))),
            'per_frame_residual_deg':angles.tolist(),'max_series_rms_deg':float(max_series_rms_deg),
            'pointings':n,'condition_number':float(singular[0]/singular[-1]),'gps_used':False,
            'status':'requires_independent_capture_validation','assumptions':['One fixed location','One camera and unchanged image processing','Synchronized capture-time gravity and UTC'],
            'geographic_accuracy_m':None}
    if report['series_residual_rms_deg']>max_series_rms_deg:
        report['status']='rejected_inconsistent_series'
        raise CalibrationQualityError(
            f"Calibration residual {report['series_residual_rms_deg']:.3f} degrees exceeds {max_series_rms_deg:.3f}; inspect mixed zoom, stabilization and sensor timing",
            report)
    return report


def fit_robust_alignment(attitudes_camera_to_itrs,up_camera_nominal,*,max_capture_error_deg=.15,
                         max_rejected_fraction=.25,max_series_rms_deg=.1):
    """Reject inconsistent calibration captures using stars/gravity, never GPS.

    Input attitudes must already have verified physical native-camera axes.
    Requires seven retained captures so every leave-one-capture-out fit still
    contains six independent pointings. No failed fold may be silently dropped.
    """
    attitudes=np.asarray(attitudes_camera_to_itrs,float);up=unit_rows(up_camera_nominal)
    if len(up)<7:raise ValueError('At least seven verified captures are required for held-out stability')
    if not np.isfinite(max_capture_error_deg) or max_capture_error_deg<=0:
        raise ValueError('Invalid capture consistency limit')
    if not 0<=max_rejected_fraction<=.25:raise ValueError('Rejecting more than one quarter is not supported')
    retained=list(range(len(up)));removed=[];limit=int(len(up)*max_rejected_fraction)
    for _ in range(limit+1):
        # A relaxed diagnostic fit identifies inconsistent training captures;
        # final and every held-out fit still use the strict RMS limit.
        diagnostic=fit_alignment(attitudes[retained],up[retained],max_series_rms_deg=5.)
        errors=np.asarray(diagnostic['per_frame_residual_deg'])
        worst=int(np.argmax(errors))
        if errors[worst]>max_capture_error_deg:
            if len(removed)>=limit or len(retained)<=7:
                raise CalibrationQualityError('Too many inconsistent calibration captures',diagnostic)
            removed.append({'input_index':retained.pop(worst),'residual_deg':float(errors[worst]),
                            'reason':'in_sample_capture_inconsistency'})
            continue
        result=fit_alignment(attitudes[retained],up[retained],max_series_rms_deg=max_series_rms_deg)
        folds=[]
        for omitted in retained:
            keep=[i for i in retained if i!=omitted]
            fit=fit_alignment(attitudes[keep],up[keep],max_series_rms_deg=max_series_rms_deg)
            correction=np.asarray(fit['nominal_camera_to_calibrated_camera'])
            mapped=np.einsum('nij,nj->ni',attitudes[keep],up[keep]@correction.T)
            centre=unit_rows(mapped.mean(axis=0));held=attitudes[omitted]@correction@up[omitted]
            error=float(np.rad2deg(np.arctan2(np.linalg.norm(np.cross(centre,held)),np.dot(centre,held))))
            folds.append({'input_index':omitted,'heldout_error_deg':error})
        worst_fold=max(folds,key=lambda x:x['heldout_error_deg'])
        if worst_fold['heldout_error_deg']>max_capture_error_deg:
            if len(removed)>=limit or len(retained)<=7:
                raise CalibrationQualityError('Calibration failed held-out capture stability',{'folds':folds,'rejected_captures':removed})
            retained.remove(worst_fold['input_index'])
            removed.append({**worst_fold,'reason':'leave_one_capture_out_inconsistency'})
            continue
        result.update(retained_input_indices=retained,rejected_captures=removed,
                      leave_one_capture_out=folds,reference_coordinates_used=False,
                      selection_kind='native_camera_axis_and_gravity_consistency_only')
        return result
    raise ValueError('Calibration consensus did not converge')
