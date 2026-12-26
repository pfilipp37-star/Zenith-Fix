"""Independent ground-truth evaluation; never used by the navigation solver.

CSV columns: image_id, predicted_latitude, predicted_longitude,
truth_latitude, truth_longitude, status.
Ground truth must come from an independently recorded location, not the
star solution, a training label, or a nearby station substituted for the photo.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import numpy as np


def distance_km(lat1, lon1, lat2, lon2):
    values = (lat1, lon1, lat2, lon2)
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError('Non-finite coordinate')
    if abs(lat1)>90 or abs(lat2)>90 or abs(lon1)>180 or abs(lon2)>180:
        raise ValueError('Coordinate out of range')
    p1,p2=map(math.radians,(lat1,lat2))
    dp=p2-p1
    dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 6371.0088*2*math.asin(min(1,math.sqrt(max(0,a))))


def evaluate(rows):
    errors=[]
    total=0
    failed=0
    for row in rows:
        total+=1
        if row.get('status')!='done':
            failed+=1
            continue
        try:
            values=[float(row[k]) for k in ('predicted_latitude','predicted_longitude','truth_latitude','truth_longitude')]
            errors.append(distance_km(*values))
        except (ValueError,TypeError,KeyError):
            failed+=1
    if not total:
        raise ValueError('No evaluation samples')
    return {'samples':total,'successful_solutions':len(errors),'failed_or_missing':failed,
            'success_rate':len(errors)/total,'median_error_km':float(np.median(errors)) if errors else None,
            'p90_error_km':float(np.percentile(errors,90)) if errors else None,
            'mean_error_km':float(np.mean(errors)) if errors else None,
            'max_error_km':max(errors) if errors else None,
            'method':'independent_ground_truth_haversine','gps_used_for_prediction':False,
            'warning':'Ground truth is for evaluation only; never supply it to the solver.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_file',type=Path)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    with args.csv_file.open(newline='',encoding='utf-8-sig') as file:
        result=evaluate(csv.DictReader(file))
    text=json.dumps(result,indent=2)
    if args.output:args.output.write_text(text+'\n',encoding='utf-8')
    print(text)


if __name__=='__main__':main()
