"""Retrospective saved-solution check, not a new blind recognition benchmark.

No detector is rerun. Reference coordinates are used only after the combined
prediction has been written. Quality declarations remain unverified.
"""
import argparse
import hashlib
import json
import numpy as np
from pathlib import Path
from benchmark_geolocation import distance_km
from zenith.session_fix import combine_session

ROOT=Path(__file__).resolve().parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ROOT/'release/session_fix')
    parser.add_argument('--source',type=Path,default=ROOT/'release/NEW_PHONE_CALIBRATION_RESULTS.json')
    args=parser.parse_args();target=args.output_dir;target.mkdir(parents=True,exist_ok=True)
    source=args.source
    data=json.loads(source.read_text(encoding='utf-8'))
    selected=[r for r in data['results'] if r.get('asset') in (25,26,30)]
    if len(selected)!=3:raise ValueError('Expected three saved real-photo solutions')
    profile=ROOT/'data/calibration/iphone17_source_series_experimental.json'
    digest=hashlib.sha256(profile.read_bytes()).hexdigest()
    matrix=json.loads(profile.read_text(encoding='utf-8'))['nominal_camera_to_calibrated_camera']
    if not np.array_equal(matrix,data['calibration']['nominal_camera_to_calibrated_camera']):
        raise ValueError('Saved correction and profile differ')
    correction_digest=hashlib.sha256(np.asarray(matrix,dtype=np.float64).tobytes()).hexdigest()
    if correction_digest!=data['frozen_correction_sha256']:raise ValueError('Saved correction changed')
    records=[]
    for r in selected:
        prediction=r['calibrated_prediction']
        # Older records called a raw float64 matrix digest a profile digest.
        if r.get('frozen_profile_sha256',correction_digest)!=correction_digest:raise ValueError('Calibration correction changed')
        records.append({**{k:prediction[k] for k in ('latitude','longitude','utc','gps_used')},
            'photo_sha256':r['sha256'],'physical_device_id':'published-iphone17-series-unverified',
            'camera_id':'rear-main','profile_sha256':digest,
            'quality':{'native_camera_axes_verified':False,'capture_window_consistent':False,
                       'independent_alignment_calibration':False}})
    inputs=target/'inputs_without_reference.json'
    inputs.write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
    clean=json.loads(inputs.read_text(encoding='utf-8'))
    try:
        combine_session(clean,stationary_site_confirmed=True)
    except ValueError as error:rejection=str(error)
    else:raise AssertionError('Strict mode must reject this unverified archival series')
    result=combine_session(clean,stationary_site_confirmed=True,allow_unverified=True)
    prediction_path=target/'diagnostic_prediction.json'
    prediction_path.write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    # External scoring starts here, after the prediction is on disk.
    references=json.loads(source.read_text(encoding='utf-8'))
    refs={r['asset']:r['evaluation_reference'] for r in references['results'] if r.get('asset') in (25,26,30)}
    frozen=json.loads(prediction_path.read_text(encoding='utf-8'))
    report={'kind':'retrospective_known_photo_regression_not_blind_test','detector_rerun':False,
        'strict_mode':'rejected','strict_rejection':rejection,
        'input_sha256':hashlib.sha256(inputs.read_bytes()).hexdigest(),
        'prediction_sha256':hashlib.sha256(prediction_path.read_bytes()).hexdigest(),
        'individual_errors_km':{str(r['asset']):distance_km(c['latitude'],c['longitude'],*refs[r['asset']])
                                for r,c in zip(selected,clean)},
        'combined_errors_vs_each_reference_km':{str(asset):distance_km(frozen['latitude'],frozen['longitude'],*ref)
                                               for asset,ref in refs.items()},
        'combined_position':[frozen['latitude'],frozen['longitude']],
        'limitations':['Already inspected images; not evidence of cross-phone improvement.',
            'Same stationary site and physical device are assumptions, not authenticated.',
            'No synchronized sensor windows or independently verified alignment.',
            'A good result on this triple cannot justify deploying it for unverified inputs.']}
    (target/'external_evaluation.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
