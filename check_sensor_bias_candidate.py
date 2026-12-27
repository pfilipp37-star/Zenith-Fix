"""GPS-free regularized gravity-sphere experiment. Never promotes a profile.

Calibration selects regularization by held-out gravity magnitude only. External
locations are opened after predictions have been saved. Magnitude consistency
cannot verify camera alignment, so this is deliberately diagnostic.
"""
import json,hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from zenith.navigation import solve_from_gravity,unit_rows
from benchmark_geolocation import distance_km

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'release/sensor_bias_candidate';OUT.mkdir(parents=True,exist_ok=True)


def fit(raw,prior):
    raw=np.asarray(raw,float)
    if prior==0:return np.zeros(3),float(np.median(np.linalg.norm(raw,axis=1)))
    def residual(p):return np.r_[(np.linalg.norm(raw-p[:3],axis=1)-p[3])/.002,p[:3]/prior,(p[3]-1)/.01]
    result=least_squares(residual,[0,0,0,1],bounds=([-.03]*3+[.97],[.03]*3+[1.03]),max_nfev=1000)
    return result.x[:3],float(result.x[3])


def choose(raw):
    raw=np.asarray(raw,float);candidates=[]
    for prior in (0,.001,.003,.01):
        errors=[]
        for i in range(len(raw)):
            bias,radius=fit(np.delete(raw,i,axis=0),prior)
            errors.append(float(abs(np.linalg.norm(raw[i]-bias)-radius)))
        bias,radius=fit(raw,prior)
        candidates.append({'prior_std_g':prior,'bias_g':bias.tolist(),'radius_g':radius,'loo_norm_rms_g':float(np.sqrt(np.mean(np.square(errors))))})
    best=min(candidates,key=lambda x:x['loo_norm_rms_g'])
    return {'candidates':candidates,'selected':best,'reference_coordinates_used':False,'deployed':False}


def main():
    older=json.loads((ROOT/'capture_series/metadata.json').read_text(encoding='utf-8'))
    training16=[r for r in older if r['index'] not in ('04','12')]
    fit16=choose([r['apple_acceleration'] for r in training16])
    records=json.loads((ROOT/'release/NEW_PHONE_CALIBRATION_RESULTS.json').read_text(encoding='utf-8'))
    manifest=json.loads((ROOT/'capture_series/new_iphone17_search/manifest.json').read_text(encoding='utf-8'))
    training17=[r for r in manifest if int(Path(r['file']).stem.split('_')[1]) in records['training_assets']]
    fit17=choose([r['metadata']['apple_acceleration_vector'] for r in training17])
    (OUT/'frozen_fits.json').write_text(json.dumps({'iphone16':fit16,'iphone17':fit17},indent=2),encoding='utf-8')
    predictions=[]
    for ident in ('f85278b9eee34b6792903bb54e306ec7','834c3021f5cd4a61a442d47100b820f6'):
        job=json.loads((ROOT/'navigation_runs'/ident/'status.json').read_text(encoding='utf-8'))
        metadata=job['metadata'];plate=job['result']['plate']
        corrected=unit_rows((np.array(metadata['apple_acceleration_vector'])-fit16['selected']['bias_g'])[[1,0,2]])
        original=unit_rows(np.array(metadata['apple_acceleration_vector'])[[1,0,2]])
        row={'id':ident,'model':'iPhone 16 Pro Max','predictions':{}}
        for label,up in (('baseline',original),('candidate',corrected)):
            s=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],plate['utc'],up,
                                 orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
            row['predictions'][label]=[s['latitude'],s['longitude']]
        predictions.append(row)
    correction=np.asarray(records['calibration']['nominal_camera_to_calibrated_camera'])
    for asset in (25,26,30):
        row=next(r for r in records['results'] if r['asset']==asset)
        metadata=manifest[asset]['metadata'];plate=json.loads((ROOT/f'capture_series/new_iphone17_search/plate_{asset}.json').read_text(encoding='utf-8'))
        raw=np.array(metadata['apple_acceleration_vector']);bias=np.array(fit17['selected']['bias_g'])
        record={'asset':asset,'model':'iPhone 17 Pro','predictions':{}}
        for label,up in (('baseline',unit_rows(raw[[1,0,2]])),('candidate',unit_rows((raw-bias)[[1,0,2]]))):
            s=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],metadata['utc_from_exif'],correction@up,
                                 orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
            record['predictions'][label]=[s['latitude'],s['longitude']]
        predictions.append(record)
    path=OUT/'frozen_predictions.json';path.write_text(json.dumps(predictions,indent=2),encoding='utf-8')
    # Scoring only. Neither candidate selection nor predictions read these fields.
    controls=json.loads((ROOT/'release/ADAPTIVE_OPTICS_LIVE_CHECK.json').read_text(encoding='utf-8'))
    refs={r['baseline_id']:r['reference'] for r in controls};refs['834c3021f5cd4a61a442d47100b820f6']=refs['51e0d3e3c9914036a910dfab3fed4914']
    score=[]
    for row in json.loads(path.read_text(encoding='utf-8')):
        reference=refs[row['id']] if 'id' in row else next(r['evaluation_reference'] for r in records['results'] if r['asset']==row['asset'])
        score.append({k:v for k,v in row.items() if k!='predictions'}|{label+'_km':distance_km(*position,*reference) for label,position in row['predictions'].items()})
    report={'kind':'known_photo_calibration_regression_not_new_blind_test','scores':score,'fits':{'iphone16':fit16,'iphone17':fit17},
        'prediction_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'deployed':False,'gps_used_for_fit':False,
        'decision':'Do not deploy: gravity magnitude does not validate optical/IMU alignment or physical-device identity.',
        'missing_for_other_phones':'Independent capture-time vertical and verified sensor-to-photo calibration; ordinary Android EXIF does not supply a universal substitute.'}
    (OUT/'external_evaluation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'scores':score,'selected16':fit16['selected'],'selected17':fit17['selected'],'deployed':False},indent=2))


if __name__=='__main__':main()
