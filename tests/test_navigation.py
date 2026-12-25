import numpy as np
import pytest
from zenith.navigation import solve_from_gravity,proper_rotation


def test_gravity_navigation_math_without_heading_or_location_prior():
    # Numerical geometry verification only; not a synthetic photo or real-data metric.
    from astropy.coordinates import SkyCoord,ITRS
    from astropy.time import Time
    from astropy import units as u
    from astropy.utils import iers
    iers.conf.auto_download=False
    ra=np.array([5,12,20,28,37,48,57.]);dec=np.array([15,23,11,26,8,19,32.])
    stars=SkyCoord(ra=ra*u.deg,dec=dec*u.deg,frame='icrs')
    earth=stars.transform_to(ITRS(obstime=Time('2026-12-25T18:00:00Z'))).cartesian.xyz.value.T
    earth/=np.linalg.norm(earth,axis=1)[:,None]
    from scipy.spatial.transform import Rotation
    rotation=Rotation.from_euler('xyz',[31,-14,62],degrees=True).as_matrix()
    rays=earth@rotation
    lat,lon=48.2,16.3
    normal=np.array([np.cos(np.deg2rad(lat))*np.cos(np.deg2rad(lon)),np.cos(np.deg2rad(lat))*np.sin(np.deg2rad(lon)),np.sin(np.deg2rad(lat))])
    up=rotation.T@normal
    result=solve_from_gravity(rays,ra,dec,'2026-12-25T18:00:00Z',up,orientation_source='surveyed_gravity')
    assert abs(result['latitude']-lat)<1e-6 and abs(result['longitude']-lon)<1e-6
    assert result['gps_used'] is False and result['estimated_radius_m'] is None
    assert result['geographic_accuracy_m'] is None


def test_location_derived_attitude_cannot_be_used_as_independent_gravity():
    with pytest.raises(ValueError,match='independent'):
        solve_from_gravity([],[],[],'2026-12-25T18:00:00Z',[0,0,1],orientation_source='known_site_astrometric_fit')


def test_nearly_collinear_stars_are_rejected():
    with pytest.raises(ValueError):proper_rotation(np.tile([0,0,1.],(6,1)),np.tile([0,0,1.],(6,1)))


def test_client_has_no_location_permission_or_gps_reader():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    client=(root/'web_navigation/app.js').read_text(encoding='utf-8')
    assert 'navigator.geolocation' not in client and 'getCurrentPosition' not in client
    from navigation_app import app
    c=app.test_client()
    assert c.post('/api/solve',json={'latitude':1,'longitude':2}).status_code==400
    assert c.get('/api/status').json['gps_enabled'] is False
    assert c.post('/api/evaluate',json={'latitude':1,'longitude':2}).status_code==404


def test_archival_allsky_cannot_produce_a_phone_location(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='archive-test';(tmp_path/ident).mkdir()
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    (tmp_path/ident/'original.jpg').write_bytes(b'test placeholder; decoder mocked')
    monkeypatch.setattr(nav,'normalise_photo',lambda *a,**k:{})
    monkeypatch.setattr(nav,'jobs',{ident:{'id':ident,'photo_sha256':'test-only','metadata':{}}})
    monkeypatch.setattr(nav,'known_allsky',lambda digest:True)
    monkeypatch.setattr(nav,'solve_photo',lambda *a,**k:{'star_count':17,'constellations':[]})
    def forbidden(*a,**k):raise AssertionError('Archive must not be used as a levelled phone')
    monkeypatch.setattr(nav,'solve_from_gravity',forbidden)
    nav.run_solve(ident,'2026-08-09T01:00:56Z',True)
    assert nav.jobs[ident]['status']=='sky_only'
    assert nav.jobs[ident]['result']['location'] is None
    assert not (tmp_path/ident/'solution.json').exists()


def test_real_iphone_metadata_preserves_time_and_reads_tilt_without_gps(tmp_path):
    from pathlib import Path
    from zenith.plate import normalise_photo
    p=Path(__file__).resolve().parents[1]/'reports/navigation/phone_candidate/iphone16promax_20241102_224739.jpg'
    if not p.exists():pytest.skip('Real-phone local integration fixture unavailable')
    meta=normalise_photo(p,tmp_path/'working.png')
    assert meta['gps_read'] is False
    assert not {'latitude','longitude','gps_metadata'}.intersection(meta)
    assert 2.3<meta['zenith_tilt_deg']<2.4
    assert meta['utc_from_exif']=='2024-11-03T02:47:39.636000+00:00'
    assert meta['multi_frame'] is True
    from PIL import Image
    with Image.open(tmp_path/'working.png') as im:
        assert im.size==(4032,3024) and not im.getexif()


def test_unconfirmed_tilt_never_produces_location(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='unmeasured';(tmp_path/ident).mkdir()
    (tmp_path/ident/'original.jpg').write_bytes(b'placeholder')
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    monkeypatch.setattr(nav,'normalise_photo',lambda *a,**k:{})
    monkeypatch.setattr(nav,'jobs',{ident:{'id':ident,'photo_sha256':'test-only','metadata':{}}})
    monkeypatch.setattr(nav,'known_allsky',lambda digest:False)
    monkeypatch.setattr(nav,'solve_photo',lambda *a,**k:{'star_count':20,'constellations':[]})
    def forbidden(*a,**k):raise AssertionError('No measured orientation')
    monkeypatch.setattr(nav,'solve_from_gravity',forbidden)
    nav.run_solve(ident,'2024-11-04T04:26:09Z',False)
    assert nav.jobs[ident]['status']=='sky_only'
    assert nav.jobs[ident]['result']['location'] is None


def test_confirmed_levelled_phone_makes_unvalidated_point_without_claimed_accuracy(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='manually-levelled';(tmp_path/ident).mkdir()
    (tmp_path/ident/'original.jpg').write_bytes(b'placeholder')
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    monkeypatch.setattr(nav,'normalise_photo',lambda *a,**k:{})
    monkeypatch.setattr(nav,'jobs',{ident:{'id':ident,'photo_sha256':'test-only','metadata':{}}})
    monkeypatch.setattr(nav,'known_allsky',lambda digest:False)
    monkeypatch.setattr(nav,'solve_photo',lambda *a,**k:{
        'star_count':6,'constellations':['Orion'],
        'camera_rays':[[0,0,1]]*6,'ra_deg':[1,2,3,4,5,6],
        'dec_deg':[7,8,9,10,11,12]})
    def fake_solver(*args,**kwargs):
        assert kwargs['orientation_source']=='manual_level_checked'
        assert kwargs['orientation_error_deg'] is None
        assert kwargs['utc_error_s'] is None
        assert kwargs['camera_alignment_error_deg'] is None
        return {'latitude':50.,'longitude':10.,'angular_rms_deg':0.01,
                'estimated_radius_m':None,'geographic_accuracy_m':None,
                'orientation_source':kwargs['orientation_source']}
    monkeypatch.setattr(nav,'solve_from_gravity',fake_solver)
    nav.run_solve(ident,'2026-12-25T18:00:00Z',True)
    result=nav.jobs[ident]['result']
    assert nav.jobs[ident]['status']=='done'
    assert result['orientation_source'] == 'manual_level_checked'
    assert result['manual_level_confirmed'] is True
    assert result['location_confirmed'] is False
    assert result['estimated_radius_m'] is None
    assert result['assumed_angular_bound_deg'] is None
    with nav.app.test_client() as client:
        assert client.get('/api/job/'+ident).json['status']=='done'
        assert client.get('/api/report/'+ident).status_code==200


def test_measured_steep_tilt_rejects_manual_checkbox(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='steep';(tmp_path/ident).mkdir()
    (tmp_path/ident/'original.jpg').write_bytes(b'placeholder')
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    monkeypatch.setattr(nav,'normalise_photo',lambda *a,**k:{'zenith_tilt_deg':9.})
    monkeypatch.setattr(nav,'jobs',{ident:{'id':ident,'photo_sha256':'test-only','metadata':{}}})
    monkeypatch.setattr(nav,'known_allsky',lambda digest:False)
    monkeypatch.setattr(nav,'solve_photo',lambda *a,**k:{'star_count':6,'constellations':[]})
    def forbidden(*args,**kwargs):
        raise AssertionError('Measured steep tilt must not be overridden')
    monkeypatch.setattr(nav,'solve_from_gravity',forbidden)
    nav.run_solve(ident,'2026-12-25T18:00:00Z',True)
    assert nav.jobs[ident]['status']=='sky_only'
    assert nav.jobs[ident]['result']['location'] is None


def test_navigation_rejects_one_false_catalogue_match():
    from astropy.coordinates import SkyCoord,ITRS
    from astropy.time import Time
    from astropy import units as u
    from astropy.utils import iers
    iers.conf.auto_download=False
    ra=np.array([5,12,20,28,37,48,57,70,83,100.])
    dec=np.array([15,23,11,26,8,19,32,-5,40,-20.])
    earth=SkyCoord(ra=ra*u.deg,dec=dec*u.deg,frame='icrs').transform_to(
        ITRS(obstime=Time('2026-12-25T18:00:00Z'))).cartesian.xyz.value.T
    earth/=np.linalg.norm(earth,axis=1)[:,None]
    rays=earth.copy()
    rays[4]=np.array([0.,0.,1.])  # One incorrect star identification.
    result=solve_from_gravity(rays,ra,dec,'2026-12-25T18:00:00Z',
                              [0,0,1],orientation_source='surveyed_gravity')
    assert result['rejected_star_indices']==[4]
    assert result['star_count']==9
    assert result['input_star_count']==10
    assert result['angular_rms_deg']<1e-4


def test_navigation_does_not_hide_many_bad_matches():
    ra=np.linspace(0,100,10)
    dec=np.linspace(-30,30,10)
    rays=np.tile([0.,0.,1.],(10,1))
    with pytest.raises(ValueError):
        solve_from_gravity(rays,ra,dec,'2026-12-25T18:00:00Z',
                           [0,0,1],orientation_source='surveyed_gravity')
