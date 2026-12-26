from pathlib import Path
from PIL import Image
from zenith.android_metadata import read_opencamera_angles

def test_real_huawei_user_comment():
    p=Path(__file__).resolve().parents[1]/'android_metadata_research/opencamera_example/IMG_20200913_142816.jpg'
    if not p.exists():
        import pytest
        pytest.skip('External original unavailable')
    with Image.open(p) as im:angles=read_opencamera_angles(im.getexif().get_ifd(34665)[37510])
    assert abs(angles['embedded_pitch_deg']+50.860384571572325)<1e-8
    assert abs(angles['embedded_roll_deg']+.8683256611851107)<1e-8
    assert 'yaw' not in str(angles).lower()
    assert angles['embedded_orientation_alignment_verified'] is False

def test_bad_or_missing_angles_are_not_zero():
    for v in [None,b'bad','Yaw:1,Pitch:nan,Roll:0','Yaw:1,Pitch:100,Roll:0','Yaw:1,Pitch:2']:
        assert read_opencamera_angles(v)=={}
