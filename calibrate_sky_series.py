"""Fit a GPS-free alignment from a capture series with diverse pointings."""
import argparse,json
from pathlib import Path
from zenith.series_calibration import fit_alignment

def main():
    p=argparse.ArgumentParser();p.add_argument('capture_series_json');p.add_argument('--output',default='sky_series_calibration.json');a=p.parse_args()
    rows=json.loads(Path(a.capture_series_json).read_text(encoding='utf8'))
    if not isinstance(rows,list):raise ValueError('Expected an array of independent capture records')
    if len({r['photo_sha256'] for r in rows})!=len(rows):raise ValueError('Duplicate frames cannot calibrate alignment')
    if len({r['fixed_site_session'] for r in rows})!=1:raise ValueError('All captures must come from one stationary site session')
    if len({r['camera_configuration'] for r in rows})!=1:raise ValueError('Mixed camera configurations cannot share an alignment')
    result=fit_alignment([r['rotation_camera_to_itrs'] for r in rows],[r['up_camera_nominal'] for r in rows])
    result['input_photo_sha256']=[r['photo_sha256'] for r in rows]
    Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf8')
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
