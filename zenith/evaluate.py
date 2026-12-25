"""Partial-label evaluation: unknown predictions are ignored, never false positives."""
import argparse,json,time
from pathlib import Path
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial.distance import cdist
from scipy.spatial import cKDTree
from .infer import detect,load_model

def match_labelled_points(detections,ann,radius=3):
    truth=np.array([[s['x'],s['y']] for s in ann['stars']],float).reshape(-1,2)
    pred=np.array([[s['x'],s['y']] for s in detections],float).reshape(-1,2)
    pairs=[]
    if len(truth) and len(pred):
        near=sorted(set(i for group in cKDTree(pred).query_ball_point(truth,radius) for i in group))
        distances=cdist(truth,pred[near])
        # A large unmatched penalty prioritizes the number of valid one-to-one matches.
        cost=np.where(distances<=radius,distances,1e6)
        ti,pi=linear_sum_assignment(cost);pairs=[(int(t),int(near[p]),float(distances[t,p])) for t,p in zip(ti,pi) if distances[t,p]<=radius]
    return truth,pred,pairs

def point_metrics(detections,ann,radius=3):
    truth,pred,pairs=match_labelled_points(detections,ann,radius)
    used={p for t,p,d in pairs};fp=0;unknown=0
    for i,(x,y) in enumerate(pred):
        if i in used:continue
        ignored=any(a<=x<c and b<=y<d for a,b,c,d in ann.get('ignore_rectangles',[]))
        negative=any(a<=x<c and b<=y<d for a,b,c,d in ann.get('reviewed_background',[]))
        if negative and not ignored:fp+=1
        else:unknown+=1
    tp=len(pairs)
    return {'labelled_stars':len(truth),'matched_stars':tp,'missed_labelled_stars':len(truth)-tp,
      'recall_on_partial_labels':tp/len(truth) if len(truth) else None,'verified_background_false_positives':fp,
      'unreviewed_predictions_ignored':unknown,'full_image_precision':None,'AP':None,
      'median_localization_px':float(np.median([d for t,p,d in pairs])) if pairs else None,
      'label_quality':ann.get('label_quality','unknown'),'matching_radius_px':radius}

def main():
    p=argparse.ArgumentParser();p.add_argument('--index',default='annotations/index.json');p.add_argument('--split',default='test');p.add_argument('--weights',required=True);p.add_argument('--threshold',type=float,default=.5);p.add_argument('--output',default='reports/evaluation.json');p.add_argument('--allow-prototype',action='store_true');p.add_argument('--limit',type=int,default=0);p.add_argument('--tile',type=int,default=512);p.add_argument('--review-candidates',action='store_true');p.add_argument('--context',type=int,default=None);p.add_argument('--refine-coordinates',action='store_true',default=None);a=p.parse_args()
    root=Path(a.index).resolve().parent;index=json.loads(Path(a.index).read_text());entries=[e for e in index if e['split']==a.split]
    if a.limit:entries=entries[:a.limit]
    if not entries:raise ValueError('No eligible independent photos for requested split')
    m,ck=load_model(a.weights,allow_prototype=a.allow_prototype);rows=[]
    for e in entries:
        ann=json.loads((root/e['annotation']).read_text(encoding='utf-8'));start=time.perf_counter();r,h=detect(root/e['image'],m,threshold=a.threshold,size=a.tile,context=a.context,refine=a.refine_coordinates)
        metrics=point_metrics(r['stars'],ann);row=metrics|{'image':e['image'],'seconds':time.perf_counter()-start,'detections':len(r['stars']),'all_pixels_covered':r['all_pixels_covered'],'inference_context':r['inference_context'],'coordinates_refined':r['coordinates_refined']}
        if a.review_candidates:
            from .candidate_review import review_candidates
            row['candidate_review']=review_candidates(root/e['image'],r['stars'],ann,Path(a.output).with_name(Path(a.output).stem+'_candidates.csv.gz'))
        rows.append(row);print(json.dumps(row),flush=True)
    total=sum(x['labelled_stars'] for x in rows);tp=sum(x['matched_stars'] for x in rows)
    out={'split':a.split,'threshold':a.threshold,'checkpoint_status':ck['status'],'images':rows,'labelled_stars':total,'matched_stars':tp,'recall_on_partial_labels':tp/total if total else None,'full_image_precision':None,'geographic_accuracy_m':None,'limitations':'Partial catalogue labels and sparse reviewed backgrounds. Not full-image detector accuracy; no validated geographical ground truth.'}
    dest=Path(a.output);dest.parent.mkdir(exist_ok=True,parents=True);dest.write_text(json.dumps(out,indent=2),encoding='utf-8')
if __name__=='__main__':main()
