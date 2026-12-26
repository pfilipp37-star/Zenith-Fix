"""Algebraic checks using real dependencies; no field accuracy claims."""
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from zenith.calibration import apple_metadata_up
from zenith.navigation import (combine_opposed_pointings, refraction_deg,
                               remove_refraction, solve_from_gravity, unit_rows)


def iphone(orientation,width,height,vector=(-.82,-.06,.575)):
    return dict(model='iPhone 16 Pro Max',apple_acceleration_vector=list(unit_rows(vector)),
                zenith_tilt_deg=55,exif_orientation=orientation,width=width,height=height)


def test_axis_mapping_converts_left_handed_sensor_axes():
    basis=np.column_stack([apple_metadata_up(iphone('1',4032,3024,v)) for v in np.eye(3)])
    assert np.linalg.det(basis)==pytest.approx(-1)


@pytest.mark.parametrize('orientation,size',[('1',(4032,3024)),('3',(4032,3024)),
                                             ('6',(3024,4032)),('8',(3024,4032))])
def test_every_image_rotation_is_a_proper_rotation_of_native(orientation,size):
    native=np.column_stack([apple_metadata_up(iphone('1',4032,3024,v)) for v in np.eye(3)])
    turned=np.column_stack([apple_metadata_up(iphone(orientation,*size,v)) for v in np.eye(3)])
    assert np.linalg.det(turned@native.T)==pytest.approx(1)


def test_rewritten_orientation_tag_is_not_trusted():
    assert apple_metadata_up(iphone('1',3024,4032)) is None
    assert apple_metadata_up(iphone('6',4032,3024)) is None


def test_refraction_matches_bennett_values():
    arcmin=lambda h:60*float(refraction_deg(h,1010,10))
    assert arcmin(0)==pytest.approx(34.5,abs=.3)
    assert arcmin(10)==pytest.approx(5.4,abs=.15)
    assert arcmin(45)*60==pytest.approx(59.4,abs=1.5)
    assert arcmin(90)==0


def test_refraction_removal_only_lowers_elevation():
    up=np.array([0,0,1.]);rays=unit_rows([[1,0,.3],[0,1,1],[-1,-1,4],[0,0,1]])
    airless=remove_refraction(rays,up)
    assert np.all(np.arcsin(airless@up)<=np.arcsin(rays@up)+1e-12)
    assert not np.allclose(airless,rays)
    assert np.allclose(remove_refraction(rays,up,0),rays)


@pytest.mark.parametrize('pressure,temp',[(float('nan'),10),(1200,10),(1010,-273),(1010,float('inf'))])
def test_invalid_atmosphere_is_rejected(pressure,temp):
    with pytest.raises(ValueError,match='atmosphere'):
        remove_refraction([[0,0,1]],[0,0,1],pressure,temp)


def test_solver_removes_the_bias_that_refraction_adds():
    from astropy.coordinates import SkyCoord,ITRS
    from astropy.time import Time
    from astropy import units as u
    from astropy.utils import iers
    iers.conf.auto_download=False
    utc='2026-12-25T18:00:00Z'
    ra=np.array([5,12,20,28,37,48,57.]);dec=np.array([15,23,11,26,8,19,32.])
    earth=unit_rows(SkyCoord(ra=ra*u.deg,dec=dec*u.deg,frame='icrs').transform_to(
        ITRS(obstime=Time(utc.replace('Z','')))).cartesian.xyz.value.T)
    centre=unit_rows(earth.mean(axis=0));side=unit_rows(np.cross(centre,[0,0,1]))
    normal=unit_rows(np.cos(np.deg2rad(55))*centre+np.sin(np.deg2rad(55))*side)
    camera=Rotation.from_euler('xyz',[31,-14,62],degrees=True).as_matrix()
    up=camera.T@normal;true=earth@camera;observed=true.copy()
    for _ in range(8):observed=unit_rows(observed+(true-remove_refraction(observed,up)))
    lat=np.rad2deg(np.arcsin(normal[2]));lon=np.rad2deg(np.arctan2(normal[1],normal[0]))
    def miss(**air):
        r=solve_from_gravity(observed,ra,dec,utc,up,orientation_source='surveyed_gravity',**air)
        return np.hypot(r['latitude']-lat,(r['longitude']-lon)*np.cos(np.deg2rad(lat)))*111.2
    assert miss()>1.
    assert miss(pressure_hpa=1010)<.05


def solution(turn_deg,body_error,normal):
    camera=Rotation.from_rotvec(np.deg2rad(turn_deg)*normal).as_matrix()@Rotation.from_euler(
        'xyz',[20,35,-10],degrees=True).as_matrix()
    return {'rotation_camera_to_itrs':camera.tolist(),
            'up_camera':unit_rows(camera.T@normal+body_error).tolist()}


def test_half_turn_cancels_body_fixed_error_in_ideal_geometry():
    normal=unit_rows([.2,-.7,.68]);error=np.array([.004,-.003,.002])
    first=solution(0,error,normal);second=solution(180,error,normal)
    single=unit_rows(np.asarray(first['rotation_camera_to_itrs'])@first['up_camera'])
    assert np.linalg.norm(single-normal)*6371>10
    result=combine_opposed_pointings(first,second)
    lat=np.rad2deg(np.arcsin(normal[2]));lon=np.rad2deg(np.arctan2(normal[1],normal[0]))
    assert np.hypot(result['latitude']-lat,(result['longitude']-lon)*np.cos(np.deg2rad(lat)))*111.2<.2
    assert result['estimated_radius_m'] is None


def test_invalid_pairs_are_rejected():
    normal=unit_rows([.2,-.7,.68]);error=np.zeros(3)
    with pytest.raises(ValueError,match='half a turn'):
        combine_opposed_pointings(solution(0,error,normal),solution(40,error,normal))
    other=solution(180,error,normal);other['up_camera']=unit_rows(np.asarray(other['up_camera'])+[0,.2,0]).tolist()
    with pytest.raises(ValueError,match='same tilt'):
        combine_opposed_pointings(solution(0,error,normal),other)
    other=solution(180,error,normal);other['rotation_camera_to_itrs']=-np.eye(3)
    with pytest.raises(ValueError,match='proper camera rotation'):
        combine_opposed_pointings(solution(0,error,normal),other)


@pytest.mark.parametrize('pointings,unknowns,rank',[(1,8,2),(2,8,4),(2,5,4),(3,5,5),(4,8,8)])
def test_what_gravity_and_stars_can_determine(pointings,unknowns,rank):
    rng=np.random.default_rng(1)
    site=unit_rows([.2,-.7,.68]);t1=unit_rows(np.cross(site,[1,0,0]));t2=np.cross(site,t1)
    poses=[Rotation.random(random_state=rng).as_matrix() for _ in range(pointings)]
    def observed(x):
        x=np.r_[x,np.zeros(8-len(x))]
        normal=unit_rows(site+x[0]*t1+x[1]*t2);mount=Rotation.from_rotvec(x[2:5])
        return np.concatenate([unit_rows(mount.apply(p.T@normal+x[5:8])) for p in poses])
    jacobian=np.column_stack([(observed(e*1e-6)-observed(-e*1e-6))/2e-6 for e in np.eye(unknowns)])
    assert np.sum(np.linalg.svd(jacobian,compute_uv=False)>1e-6)==rank
