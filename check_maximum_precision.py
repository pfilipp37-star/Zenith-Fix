"""Freeze fixed-centre full-field predictions, then evaluate all experiments."""
import json,math,warnings
from pathlib import Path
import numpy as np
from PIL import Image
from astropy.coordinates import SkyCoord
from astropy.time import Time
from astropy import units as u
from zenith.navigation import solve_from_gravity,parse_utc,unit_rows
from zenith.calibration import apple_metadata_up
from zenith.star_catalog import load_catalogue

root=Path(__file__).resolve().parent
field=json.loads((root/'capture_series/full_field_psf_predictions.json').read_text())
joint=json.loads((root/'capture_series/joint_sensor_predictions.json').read_text())
catalog=load_catalogue();lookup={int(r[0]):r for r in catalog}
fixed=[]
for row in field:
    state=json.loads((root/'navigation_runs'/row['id']/'status.json').read_text());plate=state['result']['plate']
    selected=np.array([lookup[s['hip']] for s in row['native_stars']])
    stars=SkyCoord(ra=selected[:,1]*u.deg,dec=selected[:,2]*u.deg,pm_ra_cosdec=selected[:,4]*u.mas/u.yr,
                   pm_dec=selected[:,5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
    with warnings.catch_warnings():
        warnings.simplefilter('ignore');stars=stars.apply_space_motion(new_obstime=Time(parse_utc(plate['utc'])))
    xy=np.array([[s['x']+.5,s['y']+.5] for s in row['native_stars']]);f,cx,cy,k1,k2=row['fixed_parameters']
    uv=(xy-[cx,cy])/f;r2=np.sum(uv**2,axis=1);uv*=(1+k1*r2+k2*r2*r2)[:,None]
    prediction=solve_from_gravity(unit_rows(np.column_stack([uv,np.ones(len(uv))])),stars.ra.deg,stars.dec.deg,plate['utc'],
                                 apple_metadata_up(state['metadata']),orientation_source='apple_documented_nominal_axes')
    fixed.append({'id':row['id'],'prediction':prediction,'gps_used_for_fit':False})
(root/'capture_series/full_field_fixed_predictions.json').write_text(json.dumps(fixed,indent=2),encoding='utf-8')
def distance(a,b):
    x,y,z,t=map(math.radians,[*a,*b]);h=math.sin((x-z)/2)**2+math.cos(x)*math.cos(z)*math.sin((y-t)/2)**2
    return 12742*math.asin(math.sqrt(min(1,h)))
output=[]
for row in field:
    ident=row['id'];state=json.loads((root/'navigation_runs'/ident/'status.json').read_text())
    # Read the geographic reference only after every candidate has been saved.
    with Image.open(root/'navigation_runs'/ident/'original.jpg') as im:g=im.getexif().get_ifd(34853)
    degrees=lambda v:float(v[0])+float(v[1])/60+float(v[2])/3600
    reference=[degrees(g[2])*(-1 if g[1]=='S' else 1),degrees(g[4])*(-1 if g[3]=='W' else 1)]
    before=state['result'];free=row['prediction'];fixed_prediction=next(r['prediction'] for r in fixed if r['id']==ident)
    joint_prediction=next(r['prediction'] for r in joint['predictions'] if r['id']==ident)
    output.append({'id':ident,'reference':reference,'baseline_error_km':distance([before['latitude'],before['longitude']],reference),
                   'full_field_fixed_centre_error_km':distance([fixed_prediction['latitude'],fixed_prediction['longitude']],reference),
                   'full_field_free_centre_error_km':distance([free['latitude'],free['longitude']],reference),
                   'joint_sensor_error_km':distance([joint_prediction['latitude'],joint_prediction['longitude']],reference),
                   'full_field_free_centre_internal_checks_passed':row['internal_checks_passed'],
                   'full_field_psf_associations':row['star_count'],'gps_used_in_solver':False})
(root/'release/MAXIMUM_PRECISION_CHECK.json').write_text(json.dumps(output,indent=2),encoding='utf-8')
print(json.dumps(output,indent=2))
