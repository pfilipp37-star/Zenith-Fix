"""Generate catalogue-confirmed SILVER point labels on native observatory/RAW frames.

Location metadata is used for labelling recorded frames only, never by StarNet.
Forrest (DFN029) and the existing Liverpool validation are deliberately excluded.
"""
import argparse
import configparser
import csv
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path
import sys
import time
import numpy as np

ROOT=Path(__file__).resolve().parent
VENDOR=ROOT/'data/ascal/analysis/ascal-oja-data/software/ascal-1.0.0'
sys.path.insert(0,str(VENDOR))
from ascal import load_frame,calibrate,Site,CameraModel


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def jobs():
    result=[]
    for station,role,files in [
        ('041_Hughes','train',['041_2020-06-14_143028_E_DSC_0672.NEF','041_2020-06-19_200029_E_DSC_1331.NEF','041_2020-06-19_200459_E_DSC_1340.NEF']),
        ('63_OMalley','validation',['63_2020-06-19_190028_S_DSC_1223.NEF','63_2020-06-19_200458_S_DSC_1352.NEF'])]:
        cfg=ROOT/'data/multicam/dfn_metadata'/(station+'.cfg');c=configparser.ConfigParser();c.read(cfg)
        site=c['station']
        for name in files:
            result.append({'id':station+'_'+Path(name).stem,'path':'data/gallery/dfn/'+name,
                'location_id':'DFN_'+station,'split':role,'lat':float(site['lat']),'lon':float(site['lon']),
                'elev_m':float(site['altitude']),'camera':'Nikon D810 / Samyang 8mm F3.5',
                'source_page':'https://zenodo.org/records/5763497','license':'CC-BY-4.0',
                'credit':'Devillepoix et al., DFN / Curtin University, Madura Cave dataset',
                'station_metadata':str(cfg.relative_to(ROOT)),'station_metadata_sha256':sha(cfg)})
    path=ROOT/'data/multicam/sources.json'
    if path.exists():result += [r for r in json.loads(path.read_text(encoding='utf-8')) if r.get('status')=='original_downloaded_and_decoded']
    return result


def main():
    p=argparse.ArgumentParser();p.add_argument('--id',required=True);p.add_argument('--max-time',type=float,default=80);args=p.parse_args()
    job=next(j for j in jobs() if j['id']==args.id)
    if 'Forrest' in job['location_id'] or '029_' in job['location_id']:raise ValueError('Held-out test station cannot be relabelled for training')
    out=ROOT/'data/multicam/labels'/job['id'];out.mkdir(parents=True,exist_ok=True)
    if (out/'result.json').exists():
        existing=json.loads((out/'result.json').read_text(encoding='utf-8'))
        if existing.get('status')=='labelled' and existing.get('sha256')==sha(ROOT/job['path']):
            print(json.dumps(existing,ensure_ascii=True),flush=True);return
    start=time.perf_counter()
    try:
        image=ROOT/job['path'];explicit_time=None
        if job['location_id']=='MMT_MtHopkins':
            # MMT archive filenames/DATE-OBS use MST, despite ISO-like header
            # strings without a timezone. The paper's native-frame UTC confirms
            # 01:29:42.9192 MST == 08:29:42.9192 UTC. Do not edit the header.
            explicit_time=(datetime.fromisoformat(job['header']['DATE-OBS'])+timedelta(hours=7)).replace(tzinfo=timezone.utc)
            job['time_evidence']='MMT archive MST (UTC-7); cross-checked against ASCal systems.csv 2026-09-13T08:29:42.92'
        fr=load_frame(image,time=explicit_time,tiles='auto',keep_image=True,fwhm='auto')
        print(json.dumps({'id':job['id'],'stage':'detected','shape':fr.shape,'detections':len(fr.detections),'utc_mid':str(fr.utc),'exposure_s':fr.exposure_s,'disc':fr.disc}),flush=True)
        initial=None
        if job['location_id']=='ESO_Paranal_MASCOT':
            initial=CameraModel.load(ROOT/'data/ascal/allsky_systems/ascal-oja-data/allsky_systems/results/eso_mascot_20260912T0700/calibration.json')
        elif job['location_id']=='MMT_MtHopkins':
            candidate=CameraModel.load(ROOT/'data/ascal/allsky_systems/ascal-oja-data/allsky_systems/results/mmto_20260913T0829_fits/calibration.json')
            if (candidate.height,candidate.width)==fr.shape:initial=candidate
        elif job['location_id'].startswith('DFN_'):
            for previous in (ROOT/'data/multicam/labels').glob('*/result.json'):
                previous_result=json.loads(previous.read_text(encoding='utf-8'))
                if previous_result.get('status')=='labelled' and previous_result.get('location_id')==job['location_id']:
                    initial=CameraModel.load(ROOT/previous_result['model']);break
        site=Site(job['lat'],job['lon'],job['elev_m'])
        res=calibrate([fr],site,initial=initial,max_time=args.max_time,verbose=True)
        residual=res.residual_px
        accepted=res.inliers & (residual<=1.) & (res.pairs.alt>=10)
        if accepted.sum()<30:raise ValueError('Fewer than 30 high-confidence catalogue associations')
        stars=[]
        for i in np.flatnonzero(accepted):
            stars.append({'x':float(res.pairs.x[i]),'y':float(res.pairs.y[i]),'hip':int(res.pairs.hip[i]),
                'magnitude':float(res.pairs.mag[i]),'residual_px':float(residual[i]),
                'provenance':'local ASCal catalogue association; robust inlier; residual<=1px; altitude>=10deg; silver, not exhaustive human truth'})
        h,w=fr.shape
        if any(not (0<=s['x']<w and 0<=s['y']<h) for s in stars):raise ValueError('Non-native coordinate frame')
        (out/'stars.json').write_text(json.dumps(stars,indent=2),encoding='utf-8');res.model.save(out/'calibration.json')
        with (out/'all_pairs.csv').open('w',newline='',encoding='utf-8') as f:
            writer=csv.writer(f);writer.writerow(['hip','x','y','residual_px','inlier','accepted'])
            for i in range(len(res.pairs)):
                writer.writerow([int(res.pairs.hip[i]),float(res.pairs.x[i]),float(res.pairs.y[i]),float(residual[i]),int(res.inliers[i]),int(accepted[i])])
        result=job|{'status':'labelled','sha256':sha(image),'width':w,'height':h,'label_count':len(stars),
            'utc_mid':fr.utc.isoformat()+'Z','exposure_s':fr.exposure_s,'calibration_median_px':float(np.median(residual[res.inliers])),
            'original_resolution_preserved':True,'label_quality':'silver_catalogue_confirmed','seconds':time.perf_counter()-start,
            'model':str((out/'calibration.json').relative_to(ROOT)),'stars':str((out/'stars.json').relative_to(ROOT)),
            'sky_disc':list(fr.disc),'horizon_radius_px':float(res.model.horizon_radius),
            'tilt_deg':float(res.model.total_tilt),'f':float(res.model.f),'cx':float(res.model.cx),'cy':float(res.model.cy)}
    except Exception as e:
        result=job|{'status':'failed','error':type(e).__name__+': '+str(e),'seconds':time.perf_counter()-start}
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(result,ensure_ascii=True),flush=True)


if __name__=='__main__':main()
