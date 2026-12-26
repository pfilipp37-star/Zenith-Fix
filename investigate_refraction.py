"""GPS-free atmosphere sensitivity experiment, not an automatic correction.

Weather is deliberately an explicit scenario, not inferred from reference GPS.
Only saved star correspondences, capture UTC and sensor up enter this fit.
"""
import json
from pathlib import Path
import erfa
import numpy as np
from astropy.coordinates import SkyCoord, ITRS
from astropy.time import Time
from astropy import units as u
from astropy.utils import iers
from zenith.navigation import unit_rows, proper_rotation, solve_from_gravity
from zenith.calibration import apple_metadata_up

iers.conf.auto_download = False
root = Path(__file__).resolve().parent
outputs = []
for ident in ['f85278b9eee34b6792903bb54e306ec7', '51e0d3e3c9914036a910dfab3fed4914']:
    state = json.loads((root/'navigation_runs'/ident/'status.json').read_text())
    plate = state['result']['plate']
    rays = unit_rows(plate['camera_rays'])
    up = np.array(apple_metadata_up(state['metadata']))
    baseline = solve_from_gravity(rays, plate['ra_deg'], plate['dec_deg'], plate['utc'], up,
                                 orientation_source='apple_documented_nominal_axes')
    stars = SkyCoord(ra=np.array(plate['ra_deg'])*u.deg, dec=np.array(plate['dec_deg'])*u.deg)
    earth = unit_rows(stars.transform_to(ITRS(obstime=Time(plate['utc']))).cartesian.xyz.value.T)
    scenarios = []
    for pressure, temperature in [(800., 20.), (1013.25, 10.), (1050., -10.)]:
        refa, refb = erfa.refco(pressure, temperature, .5, .55)
        normal = np.array(baseline['rotation_camera_to_itrs']) @ up
        for _ in range(5):
            cosz = earth @ normal
            sinz = np.sqrt(np.maximum(0., 1-cosz*cosz))
            observed_z = np.arccos(np.clip(cosz, -1, 1))
            # Solve observed zenith distance + R(observed) = true distance.
            true_z = observed_z.copy()
            for _ in range(4):
                tangent = np.tan(observed_z)
                observed_z = true_z - (refa*tangent + refb*tangent**3)
            bending = true_z-observed_z
            tangent_up = (normal-earth*cosz[:, None])/sinz[:, None]
            refracted = unit_rows(earth*np.cos(bending)[:, None]+tangent_up*np.sin(bending)[:, None])
            rotation, residuals = proper_rotation(rays, refracted)
            normal = unit_rows(rotation @ up)
        lat = float(np.rad2deg(np.arctan2(normal[2], np.hypot(*normal[:2]))))
        lon = float(np.rad2deg(np.arctan2(normal[1], normal[0])))
        old = unit_rows(np.array(baseline['rotation_camera_to_itrs']) @ up)
        shift = float(6371*np.arctan2(np.linalg.norm(np.cross(old, normal)), np.dot(old, normal)))
        scenarios.append({'pressure_hpa': pressure, 'temperature_c': temperature,
                          'latitude': lat, 'longitude': lon, 'position_shift_km': shift,
                          'fit_rms_arcsec': float(np.sqrt(np.mean(residuals**2))*3600)})
    outputs.append({'id': ident, 'baseline': baseline, 'scenarios': scenarios,
                    'gps_used_for_fit': False, 'weather_measured': False,
                    'deployed': False, 'model_source': 'https://github.com/liberfa/erfa/blob/master/src/refco.c'})
path = root/'capture_series/refraction_predictions.json'
path.write_text(json.dumps(outputs, indent=2), encoding='utf-8')
print(json.dumps([{'id': r['id'], 'scenarios': r['scenarios']} for r in outputs], indent=2))
