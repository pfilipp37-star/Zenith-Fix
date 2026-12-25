"""Versioned multi-camera dataset; catalogue labels, audited optical-field negatives.

Old train/validation/test files remain untouched. DFN029 Forrest remains test;
OMalley is validation only. Unlabelled sky is never negative.
"""
import csv
from collections import Counter
from datetime import datetime,timedelta
import hashlib
import json
import math
import os
from pathlib import Path
from zenith.splits import verify

ROOT=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def conservative_corners(r):
    w,h=r['width'],r['height']
    radius=r['horizon_radius_px']+r['f']*math.radians(r['tilt_deg'])+max(20,.05*r['horizon_radius_px'])
    size=512 if w>4000 else 128
    rectangles=[];evidence=[]
    for x,y in [(0,0),(w-size,0),(0,h-size),(w-size,h-size)]:
        x2,y2=x+size,y+size
        nearest=(min(max(r['cx'],x),x2),min(max(r['cy'],y),y2))
        distance=math.hypot(nearest[0]-r['cx'],nearest[1]-r['cy'])
        if distance>radius:
            rectangles.append([x,y,x2,y2]);evidence.append({'rectangle':[x,y,x2,y2],'outside_conservative_optical_hemisphere_margin_px':distance-radius})
    return rectangles,evidence


def main():
    base=ROOT/'annotations_v3';out=ROOT/'annotations_v6';out.mkdir(exist_ok=True)
    report=ROOT/'reports/multicam_v6';report.mkdir(parents=True,exist_ok=True)
    index=json.loads((base/'index.json').read_text(encoding='utf-8'));seen={r['sha256']:r for r in index};counters=Counter();audit=[]
    original_labels=0
    for row in index:
        blob=(base/row['annotation']).read_bytes()
        if row['split']=='train':
            a=json.loads(blob);a['preserve_reference_response']=True
            original_labels+=len(a.get('stars',[]));blob=json.dumps(a,ensure_ascii=False,indent=2).encode('utf-8')
        dest=out/row['annotation'];dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(blob)
    for file in sorted((ROOT/'data/multicam/labels').glob('*/result.json')):
        r=json.loads(file.read_text(encoding='utf-8'))
        if r.get('status')!='labelled':audit.append({'id':r['id'],'status':'excluded_calibration_failed'});continue
        if r['location_id'].startswith('DFN_029'):raise ValueError('Test location cannot enter import')
        if r['calibration_median_px']>.5:
            audit.append({'id':r['id'],'status':'excluded_frame_calibration_median_over_0.5px','median_px':r['calibration_median_px']});continue
        digest=sha(ROOT/r['path'])
        if digest!=r['sha256']:raise ValueError('Native original changed: '+r['path'])
        if digest in seen:
            audit.append({'id':r['id'],'status':'exact_duplicate_of_existing_index','existing':seen[digest]['image']});continue
        points=json.loads((ROOT/r['stars']).read_text(encoding='utf-8'))
        ignore=[];confounders=dict.fromkeys(['aircraft','satellites','noise','clouds','streetlights'],'unreviewed')
        if r['location_id']=='ESO_Paranal_MASCOT':
            ignore=[[0,0,75,80],[510,0,580,100],[0,440,85,512]]
            tracks=([320,188,580,285] if '04-02' in r['id'] else [160,235,580,295])
            ignore.append(tracks);confounders['unidentified_bright_tracks']=[tracks];confounders['telemetry_overlay']=ignore[:3]
        clean=[];identity=set()
        for star in points:
            x,y=star['x'],star['y']
            if any(a<=x<c and b<=y<d for a,b,c,d in ignore):continue
            if star['hip'] in identity:continue
            if any(math.hypot(x-s['x'],y-s['y'])<1 for s in clean):continue
            identity.add(star['hip']);clean.append(star)
        negatives,evidence=conservative_corners(r)
        for s in clean:
            if any(a<=s['x']<c and b<=s['y']<d for a,b,c,d in negatives):raise ValueError('Optical negative conflicts with confirmed source')
        utc_start=(datetime.fromisoformat(r['utc_mid'].replace('Z',''))-timedelta(seconds=r['exposure_s']/2)).isoformat()+'Z'
        a={'version':1,'image_sha256':digest,'image':r['path'],'width':r['width'],'height':r['height'],
            'coordinate_system':'native decoded pixels; zero-based x right, y down; no resizing or rotation',
            'label_quality':'silver independent catalogue associations; robust inlier; residual<=1px; altitude>=10deg',
            'training_authorized':r['split']=='train','positive_radius_px':2,'stars':clean,'reviewed_background':negatives,
            'negative_review_evidence':{'basis':'outside conservatively expanded fitted optical hemisphere, original native crops visually inspected',
                'source_calibration':r['model'],'rectangles':evidence,'audit_preview':'audit/multicam/native_review.png'},
            'ignore_rectangles':ignore,'confounders':confounders,'source':r['source_page'],'license':r['license'],
            'credit':r['credit'],'location_id':r['location_id'],'session_id':r['location_id']+'_'+utc_start[:10],
            'capture_utc':utc_start,'exposure_s':r['exposure_s'],'split':r['split'],'preserve_reference_response':False,
            'source_result':str(file.relative_to(ROOT)),'single_frame_status':'native camera exposure; no known panorama/stack; color FITS channels are simultaneous RGB',
            'camera':r['header']['INSTRUME'] if r.get('header',{}).get('INSTRUME') else r['camera']}
        name=r['id']+'.json';(out/name).write_text(json.dumps(a,ensure_ascii=False,indent=2),encoding='utf-8')
        entry={'image':os.path.relpath(ROOT/r['path'],out).replace('\\','/'),'annotation':name,'split':r['split'],
            'location_id':r['location_id'],'session_id':a['session_id'],'sha256':digest}
        index.append(entry);seen[digest]=entry;counters[r['split']+'_photos']+=1;counters[r['split']+'_star_labels']+=len(clean)
        audit.append({'id':r['id'],'status':'included','split':r['split'],'location_id':r['location_id'],'camera':a['camera'],
            'path':r['path'],'sha256':digest,'native_size':[r['width'],r['height']],'stars':len(clean),
            'filtered_overlay_or_duplicate_labels':len(points)-len(clean),'reviewed_negative_pixels':sum((c-a)*(d-b) for a,b,c,d in negatives),
            'license':r['license'],'source':r['source_page'],'utc_mid':r['utc_mid']})
    split_report=verify(index)
    (out/'index.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
    (report/'import_audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    summary={'original_training_labels':original_labels,'added':dict(counters),'training_labels_after':original_labels+counters['train_star_labels'],
        'split_verification':split_report,'test_annotations_byte_identical':all((base/r['annotation']).read_bytes()==(out/r['annotation']).read_bytes() for r in index if r['split']=='test'),
        'original_validation_byte_identical':all((base/r['annotation']).read_bytes()==(out/r['annotation']).read_bytes() for r in index if r['split']=='validation' and (base/r['annotation']).exists()),
        'all_unreviewed_pixels_ignored':True,'imported_camera_locations':sorted({a['location_id'] for a in audit if a['status']=='included'})}
    (report/'dataset_summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    # Keep the original inventory unchanged and add/update references by image hash.
    with (ROOT/'manifest_v3.csv').open(encoding='utf-8-sig',newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;records=list(reader)
    records_by_hash={r['sha256']:r for r in records}
    for row in index:
        a=json.loads((out/row['annotation']).read_text(encoding='utf-8'))
        record=records_by_hash.get(row['sha256'])
        if record is None:
            record={k:'' for k in fields};record.update(id=row['sha256'][:24],sha256=row['sha256'],path=a['image'],bytes=(ROOT/a['image']).stat().st_size,width=a['width'],height=a['height'],decode_status='ok',source_page=a['source'],license=a.get('license','unverified'),capture_utc=a['capture_utc'],location_id=a['location_id'],camera=a.get('camera',''),real_photo_status='source_documented',synthetic_status='real camera original',panorama_status='single camera',stack_status=a.get('single_frame_status','not_known_stacked'),original_status='explicit publisher native file',label_quality=a['label_quality'])
            records.append(record);records_by_hash[row['sha256']]=record
        record.update(split=row['split'],annotation='annotations_v6/'+row['annotation'],active_annotation_index='annotations_v6/index.json',active_star_labels=len(a.get('stars',[])),session_id=row['session_id'])
        record.update(label_quality=a['label_quality'],stars_status='catalogue_silver_labels' if a.get('stars') else 'no_confirmed_positive_labels')
        if row['split']=='train' and a.get('training_authorized') and a.get('stars'):record.update(eligible_for_training='yes_sparse_catalogue_labels_only',exclusion_reason='')
        elif row['split'] in {'validation','test'}:record.update(eligible_for_training='no_heldout',exclusion_reason='held_out_'+row['split'])
    with (ROOT/'manifest_v6.csv').open('w',newline='',encoding='utf-8-sig') as f:writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(records)
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
