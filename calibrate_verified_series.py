"""Build a GPS-free same-device profile, preserving the old file on rejection.

Only accepted full-native optical plates enter the alignment fit. All original
and normalized-pixel hashes are checked. Geographic references are never read.
"""
import argparse,json,hashlib,os,tempfile
from pathlib import Path
import numpy as np
from zenith.navigation import solve_from_gravity,unit_rows
from zenith.plate import normalise_photo
from zenith.series_calibration import fit_robust_alignment


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--series-dir',type=Path,required=True)
    p.add_argument('--training-assets',type=int,nargs='+',required=True)
    p.add_argument('--device-id',required=True,help='Physical device/capture-series label, not a model-wide identity')
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();rows=json.loads(a.manifest.read_text(encoding='utf-8'));records=[];excluded=[]
    report={'gps_used_for_fit':False,'deployed':False,'device_id':a.device_id,'training_assets':a.training_assets}
    try:
        camera=None
        for index in a.training_assets:
            row=next(x for x in rows if Path(x['file']).stem==f'asset_{index}')
            original=a.series_dir/f'asset_{index}.jpg'
            if hashlib.sha256(original.read_bytes()).hexdigest()!=row['sha256']:raise ValueError('Original hash mismatch')
            plate=json.loads((a.series_dir/f'plate_{index}.json').read_text(encoding='utf-8'))
            if (plate.get('full_field_refinement',{}).get('status')!='accepted'
                or plate.get('projection_model')!='full_native_radial_polynomial' or plate.get('virtual_crop_camera')):
                excluded.append({'asset':index,'reason':'Unverified physical native-camera axes'});continue
            with tempfile.TemporaryDirectory() as folder:
                work=Path(folder)/'working.png';m=normalise_photo(original,work)
                if hashlib.sha256(work.read_bytes()).hexdigest()!=plate['photo_sha256']:raise ValueError('Plate pixels do not match original')
            signature=(m['model'],round(m['focal_mm'],3),m['focal_35mm'],m['exif_orientation'])
            if signature[2:]!=(24.,'1') or m['width']<=m['height']:raise ValueError('Unsupported native camera convention')
            if camera is None:camera=signature
            if camera!=signature:raise ValueError('Mixed camera, zoom or rotation in calibration')
            up=unit_rows(np.asarray(m['apple_acceleration_vector'])[[1,0,2]])
            s=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],m['utc_from_exif'],up,
                orientation_source='apple_documented_nominal_axes',pressure_hpa=1010)
            records.append({'asset':index,'sha256':row['sha256'],'up':up,'attitude':s['rotation_camera_to_itrs']})
        fit=fit_robust_alignment([x['attitude'] for x in records],[x['up'] for x in records])
        profile={'schema_version':1,'kind':'experimental_same_series_alignment','model':camera[0],
            'focal_35mm':24,'exif_orientation':'1','device_id':a.device_id,
            'nominal_camera_to_calibrated_camera':fit['nominal_camera_to_calibrated_camera'],
            'gps_used_for_fit':False,'production_approved':False,'quality':fit,
            'training_sha256':[records[i]['sha256'] for i in fit['retained_input_indices']],
            'scope':'Same physical device and camera only; requires separate capture validation'}
        a.output.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=a.output.parent,delete=False) as file:
            json.dump(profile,file,indent=2);temporary=file.name
        os.replace(temporary,a.output)
        report.update(status='internal_checks_passed_external_validation_required',quality=fit)
    except (ValueError,KeyError,StopIteration) as error:
        report.update(status='rejected_existing_profile_preserved',reason=str(error),
                      diagnostics=getattr(error,'diagnostics',None))
    report['excluded']=excluded
    target=a.output.with_suffix('.diagnostics.json');target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    return 0 if report['status'].startswith('internal_checks_passed') else 2


if __name__=='__main__':raise SystemExit(main())
