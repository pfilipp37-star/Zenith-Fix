"""Versioned TRAIN-only evidence labels. Existing run/test files remain unchanged."""
import csv,gzip,hashlib,json,shutil
from pathlib import Path
from collections import Counter
import math
from zenith.splits import verify

ROOT=Path(__file__).resolve().parent


def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))


def main():
    base=ROOT/'annotations_v6_reviewed';out=ROOT/'annotations_v8_reviewed';out.mkdir(exist_ok=True)
    index=load(base/'index.json')
    for r in index:shutil.copyfile(base/r['annotation'],out/r['annotation'])
    proposals=load(ROOT/'audit/candidate_v8/proposals.json')
    # Inspected native-pixel RGB diagnostic crops; nearby sources/unclear panels excluded.
    approved={1,3,6,7,8,12,14,15,17,20,21,22,23}
    review={'approved_panel_ids':sorted(approved),'excluded_panel_ids':sorted(set(range(24))-approved),
        'negative_pixels_added':9*len(approved),'preview':'audit/candidate_v8/native_noise_review.png',
        'basis':'Assistant visually inspected native RGB crops; no discernible compact source in selected 3x3 centres; low native green SNR and >=10px catalogue margin. Preliminary reviewed background, not exhaustive photon-level truth.',
        'test_used':False}
    (ROOT/'audit/candidate_v8/visual_review.json').write_text(json.dumps(review,indent=2),encoding='utf-8')
    totals=Counter();details=[];changed=set()
    for j in [1,2]:
        folder=ROOT/f'reports/candidate_audit_v8/hughes_train_{j}';meta=load(folder/'summary.json')
        r=next(r for r in index if r['sha256']==meta['image_sha256']);assert r['split']=='train'
        ann=load(out/r['annotation']);original_hips={s.get('hip') for s in ann['stars']};seen=set(original_hips)
        with gzip.open(folder/'candidates.csv.gz','rt',encoding='utf-8') as f:rows=list(csv.DictReader(f))
        added=[]
        for q in rows:
            if q['status']!='catalogue_and_profile_supported_silver_candidate':continue
            if float(q['snr_green'])<10 or float(q['catalogue_distance_px'])>.5:continue
            hip=int(q['hip']);x,y=float(q['x']),float(q['y'])
            if hip in seen:continue
            if any(l-2<=x<rr+2 and t-2<=y<b+2 for l,t,rr,b in ann['reviewed_background']):continue
            if any(math.hypot(x-s['x'],y-s['y'])<3 for s in ann['stars']):continue
            star={'x':x,'y':y,'hip':hip,'snr_green':float(q['snr_green']),'catalogue_residual_px':float(q['catalogue_distance_px']),
                'provenance':'Detector-proposed, independently full-Hipparcos+native-RAW-profile supported; SNR>=10, separation<=0.5px; SILVER, not human truth'}
            ann['stars'].append(star);added.append(star);seen.add(hip)
        neg=[]
        for q in proposals:
            if q['panel_id'] not in approved or Path(q['source_annotation']).name!=r['annotation']:continue
            box=q['proposed_negative_rectangle'];l,t,rr,b=box
            assert not any(l-2<=s['x']<rr+2 and t-2<=s['y']<b+2 for s in ann['stars'])
            ann['reviewed_background'].append(box);neg.append(box)
        ann['v8_additional_review']={'positive_quality':'silver independently catalogue/profile supported','added_stars':len(added),'added_background':neg,'visual_review':'audit/candidate_v8/visual_review.json','test_not_used':True}
        (out/r['annotation']).write_text(json.dumps(ann,ensure_ascii=False,indent=2),encoding='utf-8')
        changed.add(r['sha256']);totals['positive_labels_added']+=len(added);totals['negative_regions_added']+=len(neg)
        details.append({'image':r['image'],'added_stars':len(added),'negative_regions':neg})
    (out/'index.json').write_text(json.dumps(index,indent=2),encoding='utf-8')
    subset=[r for r in index if r['sha256'] in changed or r['split'] in {'validation','test'}]
    (out/'hardnegative_index.json').write_text(json.dumps(subset,indent=2),encoding='utf-8')
    verify(index);verify(subset)
    for r in index:
        if r['split'] in {'validation','test'}:assert (base/r['annotation']).read_bytes()==(out/r['annotation']).read_bytes()
    with (ROOT/'manifest.csv').open(encoding='utf-8-sig',newline='') as f:reader=csv.DictReader(f);fields=reader.fieldnames;records=list(reader)
    by_hash={r['sha256']:r for r in records}
    for r in index:
        a=load(out/r['annotation']);by_hash[r['sha256']].update(annotation='annotations_v8_reviewed/'+r['annotation'],active_annotation_index='annotations_v8_reviewed/index.json',active_star_labels=len(a.get('stars',[])))
    with (ROOT/'manifest_v8.csv').open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(records)
    report={'totals':dict(totals),'details':details,'train_only_addition':True,'holdout_bytes_identical':True,
        'additional_training_index':'annotations_v8_reviewed/hardnegative_index.json','main_training_index_unchanged':True,
        'limitations':'Positive additions are automatic silver evidence. Reviewed negative centres are preliminary; unknown pixels remain ignored. No guarantee of loss-free star retention.'}
    (ROOT/'reports/candidate_audit_v8/dataset_update.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':main()
