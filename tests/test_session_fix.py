"""Algebraic location tests only, not photographs or accuracy evaluation."""
import json
import subprocess
import sys
from pathlib import Path
import pytest
from zenith.session_fix import combine_session


def records():
    return [{'latitude':lat,'longitude':lon,'gps_used':False,'photo_sha256':f'{i+1:064x}',
             'utc':f'2026-12-27T18:0{i}:00Z','physical_device_id':'unit-1','camera_id':'rear-main',
             'profile_sha256':'a'*64,'quality':{'native_camera_axes_verified':True,
                'capture_window_consistent':True,'independent_alignment_calibration':True}}
            for i,(lat,lon) in enumerate([(40.,-74.),(40.001,-74.001),(40.1,-74.1)])]


def test_robust_centre_preserves_cluster_and_no_false_accuracy_radius():
    result=combine_session(records(),stationary_site_confirmed=True)
    assert 39.999<result['latitude']<40.002
    assert result['estimated_radius_m'] is None and result['gps_used'] is False


def test_antimeridian_is_not_averaged_to_greenwich():
    r=records()
    for row,lon in zip(r,[179.99,-179.99,180]):row.update(latitude=10.,longitude=lon)
    result=combine_session(r,stationary_site_confirmed=True)
    assert abs(result['longitude'])>179


@pytest.mark.parametrize('kind',['device','profile','duplicate','time','reference','gps','quality'])
def test_incompatible_inputs_are_rejected(kind):
    r=records()
    if kind=='device':r[1]['physical_device_id']='unit-2'
    if kind=='profile':r[1]['profile_sha256']='b'*64
    if kind=='duplicate':r[1]['photo_sha256']=r[0]['photo_sha256']
    if kind=='time':r[1]['utc']=r[0]['utc']
    if kind=='reference':r[1]['evaluation_reference']=[40,-74]
    if kind=='gps':r[1]['gps_used']=True
    if kind=='quality':r[1]['quality']={}
    with pytest.raises(ValueError):combine_session(r,stationary_site_confirmed=True)


def test_unverified_mode_requires_explicit_opt_in_and_is_labelled():
    r=records();r[0]['quality']={}
    result=combine_session(r,stationary_site_confirmed=True,allow_unverified=True)
    assert result['status']=='diagnostic_unverified_inputs'
    with pytest.raises(ValueError):combine_session(r)


def test_rejected_session_never_overwrites_previous_result(tmp_path):
    manifest=tmp_path/'input.json';manifest.write_text(json.dumps(records()),encoding='utf-8')
    output=tmp_path/'result.json';output.write_text('previous accepted result',encoding='utf-8')
    run=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'combine_capture_session.py'),
                        str(manifest),'--output',str(output)],capture_output=True,text=True)
    assert run.returncode!=0
    assert output.read_text(encoding='utf-8')=='previous accepted result'


def test_session_time_span_and_gross_contradiction_are_rejected():
    r=records();r[-1]['utc']='2026-12-27T18:30:00Z'
    with pytest.raises(ValueError,match='15-minute'):combine_session(r,stationary_site_confirmed=True)
    r=records();r[-1]['latitude']=60
    with pytest.raises(ValueError,match='contradict'):combine_session(r,stationary_site_confirmed=True)


def test_order_independence_and_shared_bias_is_not_claimed_corrected():
    r=records()
    a=combine_session(r,stationary_site_confirmed=True)
    b=combine_session(list(reversed(r)),stationary_site_confirmed=True)
    assert a['latitude']==pytest.approx(b['latitude'],abs=1e-10)
    assert a['longitude']==pytest.approx(b['longitude'],abs=1e-10)
    for row in r:row.update(latitude=40.2,longitude=-74.3)
    shared=combine_session(r,stationary_site_confirmed=True)
    assert shared['latitude']==pytest.approx(40.2)
    assert shared['geographic_accuracy_m'] is None


@pytest.mark.parametrize('bad',[{},None,[None]])
def test_malformed_records_are_rejected_cleanly(bad):
    with pytest.raises(ValueError,match='list of capture records'):
        combine_session(bad,stationary_site_confirmed=True)
