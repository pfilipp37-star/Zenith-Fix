"""Experimental GPS-free CLI; returns no coordinate unless required evidence is supplied."""
import argparse,json
from pathlib import Path
from .astronomy import solve_geography
def main():
 p=argparse.ArgumentParser();p.add_argument('observations',help='JSON: identified stars, camera rays, UTC, independently measured camera-to-ENU rotation');p.add_argument('--output',default='location.json');a=p.parse_args()
 d=json.loads(Path(a.observations).read_text(encoding='utf-8'))
 required=['stars','camera_rays','utc','rotation_camera_to_enu','orientation_independent']
 missing=[k for k in required if k not in d]
 if missing:raise ValueError('Missing required evidence: '+', '.join(missing))
 result=solve_geography([s['ra'] for s in d['stars']],[s['dec'] for s in d['stars']],d['camera_rays'],d['utc'],d['rotation_camera_to_enu'],orientation_independent=d['orientation_independent'],altitude_m=d.get('altitude_m',0),pressure_hpa=d.get('pressure_hpa',0))
 Path(a.output).write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
if __name__=='__main__':main()
