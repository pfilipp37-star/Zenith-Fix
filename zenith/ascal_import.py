"""Import existing ASCal catalogue matches with explicit provenance and hash checks.

No source images or existing annotations are edited. Paper matches remain silver
labels. Only source inliers with <=1 native-pixel held-out residual enter train.
"""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

from .splits import verify

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/ascal/analysis/ascal-oja-data'


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024**2), b''):h.update(b)
    return h.hexdigest()


def read_csv(path):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def gate(match, source_fit):
    if source_fit is None or source_fit.get('training_inlier') != 'True':
        return 'not_source_training_inlier'
    values = [float(match[k]) for k in ['x', 'y', 'KB+BC_5.5']]
    if not all(math.isfinite(v) for v in values):
        return 'nonfinite_coordinate_or_residual'
    if not 0 <= values[2] <= 1:
        return 'heldout_residual_over_1px'
    if math.hypot(values[0]-float(source_fit['x']),values[1]-float(source_fit['y'])) > .01:
        return 'source_coordinate_disagreement'
    return 'accepted_silver'


def main(argv=None):
    p=argparse.ArgumentParser()
    p.add_argument('--base',default='annotations_v2/index.json')
    p.add_argument('--output',default='annotations_v3')
    args=p.parse_args(argv)
    base=Path(args.base).resolve();out=Path(args.output).resolve()
    out.mkdir(parents=True,exist_ok=True)
    report=ROOT/'reports/ascal_import';report.mkdir(parents=True,exist_ok=True)
    expected_archives={line.split()[1]:line.split()[0] for line in (ROOT/'data/ascal/SHA256SUMS.txt').read_text().splitlines() if line.strip()}
    archive_hashes={}
    for name in ['analysis.zip','frames.zip']:
        actual=sha256(ROOT/'data/ascal'/name)
        if actual!=expected_archives[name]:raise ValueError('ASCal archive checksum mismatch: '+name)
        archive_hashes[name]={'sha256':actual,'matches_published_sha256':True}
    matches=read_csv(SOURCE/'results/clear_frame/heldout_predictions.csv')
    fits={(r['file'],r['hip']):r for r in read_csv(SOURCE/'results/clear_frame/full_matches.csv')}
    clear={r['file']:r for r in read_csv(SOURCE/'data/manifest_clear.csv')}
    if len(matches)!=4172 or set(r['file'] for r in matches)!=set(clear):
        raise ValueError('Unexpected ASCal clear-frame match set')
    index=json.loads(base.read_text(encoding='utf-8'));verify(index)
    by_name={Path(r['image']).name:r for r in index}
    rows_by_file={name:[r for r in matches if r['file']==name] for name in clear}
    # Compare IMAGE hashes to the original-user-ZIP inventory, not ZIP-container hashes.
    manifest=read_csv(ROOT/'manifest.csv')
    original_user_hashes={r['sha256'] for r in manifest if r.get('archive')=='ASI_20220620.zip'}
    frame_hashes={line.split()[1].lstrip('*'):line.split()[0] for line in (ROOT/'data/ascal/frames/ascal-oja-data/frames/SHA256SUMS').read_text().splitlines() if line.strip()}
    seen={};counts=Counter();audit=[];frames=[];new_index=[];before=after=0
    for entry in index:
        ann_path=base.parent/entry['annotation'];blob=ann_path.read_bytes()
        ann=json.loads(blob);name=Path(entry['image']).name
        image=(base.parent/entry['image']).resolve()
        digest=entry['sha256']
        if digest in seen:
            if seen[digest]!=entry['split']:raise ValueError('Image hash leaks across splits')
            counts['duplicate_image_skipped']+=1;continue
        seen[digest]=entry['split']
        if entry['split']=='train':before+=len(ann.get('stars',[]))
        if name in clear:
            if entry['split']!='train':raise ValueError('ASCal frames must remain in their existing train location group')
            actual=sha256(image)
            if actual!=digest or actual!=ann['image_sha256'] or actual!=clear[name]['sha256_image'] or actual!=frame_hashes[name]:
                raise ValueError('Frame SHA-256 mismatch: '+name)
            if actual in original_user_hashes:raise ValueError('ASCal frame duplicates a user ASI archive photo')
            existing={int(s['hip']):s for s in ann['stars']};added=0
            for m in rows_by_file[name]:
                status=gate(m,fits.get((name,m['hip'])))
                x,y=float(m['x']),float(m['y'])
                if status=='accepted_silver' and not (0<=x<ann['width'] and 0<=y<ann['height']):status='outside_image'
                if status=='accepted_silver' and any(a<=x<c and b<=y<d for a,b,c,d in ann.get('reviewed_background',[])):
                    status='conflict_with_reviewed_background'
                if status=='accepted_silver':
                    hip=int(m['hip'])
                    if hip in existing:
                        if math.hypot(x-existing[hip]['x'],y-existing[hip]['y']) > .01:
                            raise ValueError('Existing catalogue identity has conflicting coordinates')
                        status='already_labelled_same_star'
                    elif any(math.hypot(x-s['x'],y-s['y']) <= 1 for s in ann['stars']):
                        status='position_already_labelled'
                    else:
                        s={'x':x,'y':y,'hip':hip,
                            'provenance':'ASCal heldout_predictions.csv; source training_inlier=True; heldout KB+BC_5.5 <=1px; silver catalogue match',
                            'source_row_residual_px':float(m['KB+BC_5.5']),
                            'source':'https://doi.org/10.5281/zenodo.23764194'}
                        ann['stars'].append(s);existing[hip]=s;added+=1
                counts[status]+=1
                audit.append({'file':name,'hip':m['hip'],'x':x,'y':y,'heldout_residual_px':m['KB+BC_5.5'],'status':status,'image_sha256':actual})
            ann['additional_match_source']='ASCal results/clear_frame/heldout_predictions.csv; imported as SILVER, not human truth'
            ann['all_unreviewed_pixels_ignored']=True
            blob=(json.dumps(ann,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
            frames.append({'file':name,'sha256':actual,'matches_published_and_existing':True,'duplicate_in_original_ASI_zip':False,'new_star_labels':added})
        if entry['split']=='train':after+=len(ann.get('stars',[]))
        destination=out/entry['annotation'];destination.parent.mkdir(parents=True,exist_ok=True)
        if destination.exists() and destination.read_bytes()!=blob:
            raise ValueError('Refusing to overwrite an existing different annotation: '+str(destination))
        destination.write_bytes(blob)
        new_index.append(entry | {'image':__import__('os').path.relpath(image,out).replace('\\','/')})
    verify(new_index)
    (out/'index.json').write_text(json.dumps(new_index,indent=2),encoding='utf-8')
    with (report/'matches.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(audit[0]));w.writeheader();w.writerows(audit)
    summary={'source':'https://doi.org/10.5281/zenodo.23764194',
        'article':'https://arxiv.org/html/2609.15724v2#S2.T1',
        'archive_hashes':archive_hashes,'paper_matches':len(matches),
        'clear_frames':len(clear),'new_independent_photos':0,
        'training_positive_labels_before':before,'training_positive_labels_after':after,
        'new_positive_labels':after-before,'decisions':dict(counts),'frames':frames,
        'original_user_zip_unique_image_hashes_compared':len(original_user_hashes),
        'source_labels_quality':'silver catalogue associations, not manual exhaustive ground truth',
        'validation_and_test_annotations_byte_identical':all((out/r['annotation']).read_bytes()==(base.parent/r['annotation']).read_bytes() for r in index if r['split']!='train'),
        'new_negative_pixels':0,'unreviewed_pixels_are_negative':False,
        'base_index':str(base),'output_index':str(out/'index.json')}
    (report/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in summary.items() if k not in ['frames','archive_hashes']},ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
