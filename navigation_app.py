"""Local, GPS-free zenith-photo prototype. No location permissions or GPS EXIF reader."""
import argparse,hashlib,json,math,socket,threading,traceback,uuid,shutil,time,os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from flask import Flask,request,jsonify,send_file,send_from_directory
from PIL import Image
from zenith.plate import normalise_photo,solve_photo,PlateSolveError
from zenith.navigation import solve_from_gravity,parse_utc,axis_consistency_check
from zenith.calibration import calibrated_vertical,apple_metadata_up
from zenith.uncertainty import error_budget
from zenith import provenance

ROOT=Path(__file__).resolve().parent
WEB=ROOT/'web_navigation';RUNS=ROOT/'navigation_runs';RUNS.mkdir(exist_ok=True)
app=Flask(__name__,static_folder=None);app.config['MAX_CONTENT_LENGTH']=100*1024**2
pool=ThreadPoolExecutor(max_workers=1);jobs={};lock=threading.Lock()


def known_allsky(digest):
    # File provenance only. No site coordinates, fitted tilt or catalogue pairs.
    manifest=ROOT/'data/ascal/frames/ascal-oja-data/frames/SHA256SUMS'
    return manifest.exists() and digest in {line.split()[0].lower() for line in manifest.read_text().splitlines() if line.strip()}


for status_path in RUNS.glob('*/status.json'):
    try:
        recovered=json.loads(status_path.read_text(encoding='utf-8'))
        if recovered['id']!=status_path.parent.name:continue
        if recovered.get('status') in {'queued','working'}:
            recovered.update(status='retry',message='The application restarted. The photo was saved; you can run the analysis again.')
        jobs[recovered['id']]=recovered
    except (ValueError,KeyError,OSError):pass


def store(job):
    target=RUNS/job['id']/'status.json'
    temporary=target.with_name('status.'+uuid.uuid4().hex+'.partial')
    temporary.write_text(json.dumps(job,ensure_ascii=False,indent=2),encoding='utf-8')
    try:
        for attempt in range(6):
            try:os.replace(temporary,target);return
            except PermissionError:
                if attempt==5:raise
                time.sleep(.025*(attempt+1))
    finally:temporary.unlink(missing_ok=True)


def failure_advice(error):
    """Concrete next actions for a rejected recognition, from the attempt log."""
    attempts=getattr(error,'attempts',[]) or []
    sources=max([a.get('photometric_sources') or 0 for a in attempts],default=0)
    advice=[]
    if sources<6:
        advice.append('Include a larger patch of open sky; the photo gave too few star candidates.')
    else:
        advice.append('Check the capture time (UTC) — a wrong time moves every star.')
        advice.append('Try the main rear camera at 1x zoom; clip-on or zoom lenses need their own recognition settings.')
    advice.append('Keep the phone still on a stable surface during the shot.')
    advice.append('Avoid heavy clouds, glare and foreground objects covering the sky.')
    return advice


def write_manifest(job,*,phase,status,plate=None,solution=None,reference_position=None,failure_reason=None,calibration=None):
    try:
        manifest=provenance.build_manifest(photo_sha256=job['photo_sha256'],utc=job.get('utc'),
            weights_path=plate.get('weights_path') if plate else None,phase=phase,status=status,
            orientation_source=(solution or {}).get('orientation_source') or (job.get('metadata') or {}).get('vertical_evidence_kind'),
            calibration=calibration,plate=plate,solution=solution,reference_position=reference_position,
            failure_reason=failure_reason,photo_file=next((RUNS/job['id']).glob('original.*'),None).name if (RUNS/job['id']).exists() else None)
        provenance.write_run_manifest(RUNS/job['id'],manifest)
    except Exception:
        (RUNS/job['id']/'manifest_error.log').write_text(traceback.format_exc(),encoding='utf-8')


def run_solve(ident,utc,confirmed,gravity_record=None):
    job=jobs[ident];folder=RUNS/ident
    try:
        job.update(status='working',message='Detecting stars and matching the catalogue');store(job)
        original=next(folder.glob('original.*'))
        job['metadata'].update(normalise_photo(original,folder/'working.png'))
        def progress(message):job.update(message=message);store(job)
        plate=solve_photo(folder/'working.png',utc,focal_35mm=job['metadata'].get('focal_35mm'),progress=progress)
        # Optical refinement depends on verified sky geometry, not a phone model.
        # It never supplies missing camera orientation; failed checks preserve the seed.
        if not known_allsky(job['photo_sha256']):
            try:
                from zenith.full_field import refine_plate
                plate=refine_plate(folder/'working.png',plate,progress=progress)
            except Exception:
                (folder/'full_field_refinement_error.log').write_text(traceback.format_exc(),encoding='utf-8')
                plate['full_field_refinement']={'status':'not_accepted','reason':'Refinement failed; verified seed preserved','gps_used':False}
        (folder/'sky_solution.json').write_text(json.dumps(plate,ensure_ascii=False,indent=2),encoding='utf-8')
        if known_allsky(job['photo_sha256']):
            job.update(status='sky_only',stage='sky_identified_direction_insufficient',
                message='Stars identified. This archival all-sky image has no independently measured phone orientation. No Earth location is calculated.',
                result={'plate':plate,'star_count':plate['star_count'],'gps_used':False,'location':None,'stage':'sky_identified_direction_insufficient'})
            store(job);write_manifest(job,phase='geolocation',status='sky_only',plate=plate,
                failure_reason='Archival all-sky image without measured phone orientation');return
        tilt=job['metadata'].get('zenith_tilt_deg')
        measured_level=(isinstance(tilt,(int,float)) and math.isfinite(tilt) and 0<=tilt<=5) or apple_metadata_up(job['metadata']) is not None
        # The user may independently check a level surface and place the phone
        # screen-down, rear camera facing the zenith. Never override a measured
        # tilt >5 degrees with a checkbox.
        manually_levelled=(confirmed is True and tilt is None)
        calibrated=None
        if gravity_record is not None:
            calibrated=calibrated_vertical(gravity_record,job['photo_sha256'],utc)
        if not (calibrated or measured_level or manually_levelled):
            job.pop('result',None)
            reason=('Measured tilt is too large for camera-up navigation. '
                    'Level the phone and take a new photo.'
                    if tilt is not None else
                    'Stars identified, but camera-up orientation is not confirmed. '
                    'Check the level surface and confirm the camera direction.')
            job.update(status='sky_only',stage='sky_identified_direction_insufficient',message=reason,
                result={'plate':plate,'star_count':plate['star_count'],'gps_used':False,'location':None,'stage':'sky_identified_direction_insufficient',
                        'advice':['Place the phone on a checked level surface, screen-down, rear camera facing straight up.',
                                  'Record accelerometer gravity during the exposure and attach the capture-evidence JSON.']})
            store(job);write_manifest(job,phase='geolocation',status='sky_only',plate=plate,
                failure_reason='No independent camera-up orientation evidence');return
        job.update(message='Calculating a preliminary position from the stars and capture time');store(job)
        up_camera=[0,0,1];calibration_summary=None
        if calibrated:
            if len(calibrated)==3:
                up_camera,(level_error,utc_error,alignment_error),quality=calibrated
                calibration_summary={'kind':'capture_evidence_samples','measured_orientation_error_deg':quality.get('measured_orientation_error_deg'),
                    'direction_spread_deg':quality.get('direction_spread_deg'),'samples_used':quality.get('samples_used'),
                    'stationarity_basis':quality.get('stationarity_basis')}
            else:
                up_camera,(level_error,utc_error,alignment_error)=calibrated
                calibration_summary={'kind':'single_vector_record'}
            source='accelerometer_capture'
            uncertainty='supplied_calibration_bounds_not_independently_verified'
            evidence='Capture-time sensor up vector transformed using supplied camera alignment calibration.'
        elif measured_level:
            source='approximate_zenith_bounded_by_accelerometer'
            level_error=max(1,float(tilt)+.5)
            utc_error=30
            alignment_error=1
            uncertainty='assumed_demo_bounds_not_measured'
            evidence='Approximate camera-up estimate using Apple acceleration tilt magnitude, not a fully calibrated gravity vector.'
            nominal_up=apple_metadata_up(job['metadata'])
            if nominal_up is not None:
                up_camera=nominal_up
                source='apple_documented_nominal_axes'
                level_error=.5
                uncertainty='nominal_axis_mapping_assumed_bounds_not_device_calibration'
                evidence='Apple native landscape camera axes and EXIF image rotation applied to MakerNote acceleration. Optical/IMU alignment and night-mode stabilization are not calibrated.'
        else:
            source='manual_level_checked'
            # Human confirmation gives an orientation assumption, NOT a measured
            # angular error bound. Do not invent a geographic accuracy radius.
            level_error=None
            utc_error=None
            alignment_error=None
            uncertainty='manual_level_uncertainty_not_measured'
            evidence='User checked a level surface and confirmed screen-down, rear camera facing the sky. No measured tilt or calibrated angular uncertainty.'
        # A claimed vertical must agree with the photographed star pattern.
        # The check stays entirely in the camera frame: the photographed
        # direction (mean matched-star ray) versus the mapped sensor vertical,
        # plus the recorded body tilt when one exists. Disagreement means the
        # axis transform is unconfirmed (no global compensation is allowed).
        expected_tilt=None
        if source in {'approximate_zenith_bounded_by_accelerometer','apple_documented_nominal_axes'} and isinstance(tilt,(int,float)):expected_tilt=float(tilt)
        axis_check=axis_consistency_check(up_camera,plate['camera_rays'],
            expected_tilt_deg=expected_tilt)
        if not axis_check['consistent']:
            job.update(status='sky_only',stage='sky_identified_direction_insufficient',
                message='Stars identified, but '+axis_check['reason'].lower()+' The identified sky is saved; no location is given.',
                result={'plate':plate,'star_count':plate['star_count'],'gps_used':False,'location':None,
                        'stage':'sky_identified_direction_insufficient','axis_check':axis_check,
                        'advice':['Retake the photo with the phone flat and stationary.',
                                  'Verify the photo orientation (portrait/landscape) and the sensor record belong to the same shot.',
                                  'Calibrate the sensor-to-camera axis mapping for this physical phone.']})
            store(job);write_manifest(job,phase='geolocation',status='sky_only',plate=plate,
                failure_reason='Axis transform unconfirmed: '+axis_check.get('reason',''),
                calibration=calibration_summary);return
        solution=solve_from_gravity(plate['camera_rays'],plate['ra_deg'],plate['dec_deg'],utc,up_camera,
            orientation_source=source,orientation_error_deg=level_error,utc_error_s=utc_error,
            camera_alignment_error_deg=alignment_error,uncertainty_source=uncertainty,pressure_hpa=1010.0,temperature_c=10.0)
        optics=plate.get('full_field_refinement') or {}
        if 'centre_model_axis_difference_deg' in optics:
            solution['optics_model_axis_spread_deg']=optics['centre_model_axis_difference_deg']
            solution['optics_model_spread_km']=111.2*optics['centre_model_axis_difference_deg']
            solution.setdefault('limitations',[]).append(
                'Lens-model disagreement is a sensitivity diagnostic, not a validated error bound.')
        solution.setdefault('limitations',[]).append(
            'Atmospheric correction assumes 1010 hPa and 10 C; weather was not measured.')
        angular_bound=(level_error+alignment_error+3*solution['angular_rms_deg']
                       if level_error is not None and alignment_error is not None else None)
        # Error budget from measured components only. Missing components are
        # listed; the radius is withheld unless everything required was measured.
        gravity_spread=None
        if calibrated and len(calibrated)==3:gravity_spread=calibrated[2].get('direction_spread_deg')
        solution['error_budget']=error_budget(latitude_deg=solution['latitude'],
            vertical_direction_deg=level_error,camera_alignment_deg=alignment_error,
            angular_rms_deg=solution['angular_rms_deg'],capture_time_s=utc_error,
            optics_axis_spread_deg=optics.get('centre_model_axis_difference_deg'),
            gravity_direction_spread_deg=gravity_spread)
        measured_budget=(solution['error_budget'].get('total_radius_m') is not None)
        solution['result_stage']='located_measured_uncertainty' if measured_budget else 'preliminary_location'
        solution['stage']=solution['result_stage']
        solution.update(photo_sha256=job['photo_sha256'],plate=plate,
            level_evidence=evidence,measured_body_tilt_deg=tilt,
            manual_level_confirmed=manually_levelled,
            orientation_error_bound_deg=level_error,
            camera_alignment_error_bound_deg=alignment_error,
            assumed_angular_bound_deg=angular_bound,location_confirmed=False)
        if gravity_record is not None:
            if 'gravity_samples' in gravity_record:
                from zenith.capture_window import assess_capture_window
                solution['capture_sensor_quality']=assess_capture_window(gravity_record)
            else:
                solution['capture_sensor_quality']={'status':'single_sample_attestation_not_exposure_window',
                    'geographic_accuracy_m':None}
        (folder/'solution.json').write_text(json.dumps(solution,ensure_ascii=False,indent=2),encoding='utf-8')
        solution['tilt_direction_corrected']=source=='apple_documented_nominal_axes' or calibrated is not None
        if source=='apple_documented_nominal_axes':
            solution['calibration_kind']='documented_nominal_axes_not_measured_device_calibration'
            solution['axis_mapping_sources']=['https://developer.apple.com/documentation/arkit/arcamera/transform','https://developer.apple.com/documentation/imageio/cgimagepropertyorientation','https://github.com/exiftool/exiftool/blob/master/lib/Image/ExifTool/Apple.pm']
            (folder/'solution.json').write_text(json.dumps(solution,ensure_ascii=False,indent=2),encoding='utf-8')
        if measured_level and not calibrated and source!='apple_documented_nominal_axes':
            solution['uncorrected_tilt_deg']=float(tilt)
            solution['tilt_displacement_scale_km']=6371*math.radians(float(tilt))
            solution['missing_calibration']='Capture-time sensor-to-image alignment, including image rotation and optical-axis alignment'
            solution['limitations'].append('Measured tilt has not been directionally corrected. Sensor-to-image alignment is missing.')
            (folder/'solution.json').write_text(json.dumps(solution,ensure_ascii=False,indent=2),encoding='utf-8')
        job.update(status='done',stage=solution['result_stage'],
            message=('Location with a measured uncertainty budget. Device calibration remains unverified.'
                     if measured_budget else
                     ('Nominal sensor-axis tilt correction applied. Device calibration remains unverified.'
                      if source=='apple_documented_nominal_axes' else 'Preliminary location estimate ready')),
            result=solution);store(job)
        write_manifest(job,phase='geolocation',status='done',plate=plate,solution=solution,calibration=calibration_summary)
    except Exception as error:
        (folder/'error.log').write_text(traceback.format_exc(),encoding='utf-8')
        if hasattr(error,'attempts'):
            (folder/'diagnostics.json').write_text(json.dumps(error.attempts,indent=2),encoding='utf-8')
        stage='stars_not_recognized' if isinstance(error,PlateSolveError) else 'processing_error'
        job.update(status='retry',stage=stage,message=str(error)[:1200],
            advice=failure_advice(error) if isinstance(error,PlateSolveError) else
                   ['Check that the file is an original HEIC, JPEG or PNG photo.',
                    'Confirm the capture time is set in UTC.'])
        store(job)
        write_manifest(job,phase='sky_identification',status='failed',
            failure_reason=str(error)[:500],
            plate={'attempts':getattr(error,'attempts',[]),'weights_path':None})


@app.get('/')
def home():return send_from_directory(WEB,'index.html')


@app.get('/assets/<path:name>')
def asset(name):return send_from_directory(WEB,name)


@app.get('/api/status')
def status():
    return jsonify({'service':'Zenith Fix — zenith mode','gps_enabled':False,'originals_kept':True,
        'confirmed_phone_geolocations':0,'mode':'experimental_zenith_with_manual_level_check'})


@app.get('/api/demos')
def demos():
    cases=[('f85278b9eee34b6792903bb54e306ec7','iPhone · near zenith'),('51e0d3e3c9914036a910dfab3fed4914','iPhone · tilted 55 degrees')]
    latest=ROOT/'data/navigation_demos.json'
    if latest.exists():
        try:
            records=json.loads(latest.read_text(encoding='utf-8'))
            if len(records)==2 and all(r['id'] in jobs and isinstance(r['title'],str) for r in records):
                cases=[(r['id'],r['title']) for r in records]
        except (ValueError,TypeError,KeyError):pass
    return jsonify([{'id':ident,'title':title,'saved_result':True} for ident,title in cases
                    if ident in jobs and any((RUNS/ident).glob('original.*'))])


@app.post('/api/photo')
def upload():
    if shutil.disk_usage(ROOT).free<2*1024**3:return jsonify(error='Not enough disk space to save the original photo'),507
    f=request.files.get('photo')
    if not f:return jsonify(error='Select an original photo'),400
    suffix=Path(f.filename or '').suffix.lower()
    if suffix not in {'.jpg','.jpeg','.png','.heic','.heif'}:return jsonify(error='Supported formats: HEIC, HEIF, JPEG and PNG'),400
    ident=uuid.uuid4().hex;folder=RUNS/ident;folder.mkdir()
    original=folder/('original'+suffix);f.save(original)
    try:
        metadata=normalise_photo(original,folder/'working.png')
        with Image.open(folder/'working.png') as im:
            im.thumbnail((1200,1200));im.info.clear();im.save(folder/'preview.jpg',quality=90)
        job={'id':ident,'status':'ready','metadata':metadata,'photo_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),
            'message':'Original photo saved','created_utc':datetime.now(timezone.utc).isoformat()}
        metadata['archival_allsky']=known_allsky(job['photo_sha256'])
        with lock:jobs[ident]=job
        store(job);return jsonify(job)
    except Exception:
        return jsonify(error='The photo could not be decoded. Select an original HEIC, JPEG or PNG image.'),400


@app.post('/api/solve')
def solve():
    data=request.get_json(silent=True) or {}
    if set(data)-{'id','utc','zenith_confirmed','gravity_record'}:return jsonify(error='Only photo ID, capture UTC, camera-up confirmation and optional gravity record are accepted'),400
    job=jobs.get(data.get('id'))
    if job is None:return jsonify(error='Upload a photo first'),404
    try:parse_utc(data.get('utc'))
    except Exception:return jsonify(error='An accurate capture timestamp in UTC is required'),400
    gravity_record=data.get('gravity_record')
    if gravity_record is not None:
        try:calibrated_vertical(gravity_record,job['photo_sha256'],data['utc'])
        except (ValueError,TypeError,KeyError,OverflowError) as error:return jsonify(error=str(error)),400
    with lock:
        if any(j['status'] in {'working','queued'} for j in jobs.values()):return jsonify(error='Another photo is being analyzed. Retry when that analysis is complete.'),409
        job.pop('result',None)
        job.update(status='queued',message='Photo queued for analysis',utc=data['utc']);store(job)
        pool.submit(run_solve,job['id'],data['utc'],data.get('zenith_confirmed') is True,gravity_record)
    return jsonify(id=job['id'],status=job['status'])


@app.get('/api/job/<ident>')
def job_status(ident):
    job=jobs.get(ident)
    if job is None:return jsonify(error='Photo not found'),404
    # Older saved estimates may have assumed a level camera without evidence.
    if job.get('status')=='done' and job.get('result',{}).get('orientation_source')=='levelled_zenith_attestation':
        plate=job['result'].get('plate')
        if plate:
            return jsonify({**job,'status':'sky_only','message':'Stars identified. An older estimate without measured orientation has been hidden.',
                'result':{'plate':plate,'star_count':plate['star_count'],'gps_used':False,'location':None}})
    return jsonify(job)


@app.get('/api/preview/<ident>')
def preview(ident):
    if ident not in jobs:return jsonify(error='Photo not found'),404
    return send_file(RUNS/ident/'preview.jpg')


@app.get('/api/report/<ident>')
def report(ident):
    if ident not in jobs or jobs[ident]['status'] not in {'done','sky_only'}:return jsonify(error='Analysis is not complete yet'),404
    if jobs[ident].get('result',{}).get('orientation_source')=='levelled_zenith_attestation':
        return jsonify(error='Older location estimate is not supported by a measured camera direction'),409
    name='sky_solution.json' if jobs[ident]['status']=='sky_only' else 'solution.json'
    return send_file(RUNS/ident/name,as_attachment=True,download_name='zenith-fix-result.json')


@app.get('/api/reference-sky')
def reference():
    p=ROOT/'reports/navigation/real_frame_sky_solution.json'
    if not p.exists():
        for ident in ['f85278b9eee34b6792903bb54e306ec7','51e0d3e3c9914036a910dfab3fed4914']:
            candidate=jobs.get(ident,{}).get('result',{}).get('plate')
            if candidate:
                return jsonify({'status':'sky_only_reference','star_count':candidate['star_count'],'constellations':candidate['constellations'],
                    'rmse_arcsec':candidate['plate_rmse_arcsec'],'gps_used':False,'location':None,'message':'Saved real iPhone reference. Catalogue star identification was checked locally.'})
        return jsonify(error='Upload a real photo to create a reference sky solution.'),404
    data=json.loads(p.read_text(encoding='utf-8'))
    return jsonify({'status':'sky_only_reference','star_count':data['star_count'],'constellations':data['constellations'],
        'rmse_arcsec':data['plate_rmse_arcsec'],'gps_used':False,'location':None,
        'message':'Real RAW reference: stars matched without GPS. Location was not calculated because this image has no independent vertical measurement.'})


@app.errorhandler(413)
def too_big(error):return jsonify(error='File exceeds 100 MB. Select a smaller original HEIC, JPEG or PNG photo.'),413


def main():
    p=argparse.ArgumentParser();p.add_argument('--host',default='0.0.0.0');p.add_argument('--port',type=int,default=8765);a=p.parse_args()
    app.run(host=a.host,port=a.port,threaded=True,debug=False,use_reloader=False)


if __name__=='__main__':main()
