"""Evidence for every RAW candidate. No automatic negative labels from catalogue absence."""
import argparse,csv,gzip,hashlib,json
from collections import Counter
from pathlib import Path
import numpy as np
import torch
from scipy.spatial import cKDTree
from zenith.infer import detect,load_model
from zenith.evaluate import match_labelled_points
from zenith import candidate_review as review

ROOT=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser();p.add_argument('--annotation',required=True);p.add_argument('--calibration',required=True);p.add_argument('--weights',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    torch.set_num_threads(3)
    ann=json.loads(Path(a.annotation).read_text(encoding='utf-8'));image=ROOT/ann['image'];out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    assert hashlib.sha256(image.read_bytes()).hexdigest()==ann['image_sha256']
    review.CALIBRATION=Path(a.calibration);review.predicted_catalogue.cache_clear()
    cat,xy,total=review.predicted_catalogue(ann['capture_utc'],float(ann['exposure_s']))
    by_id={int(row[0]):pos for row,pos in zip(cat,xy)}
    errors=[float(np.linalg.norm(by_id[s['hip']]-[s['x'],s['y']])) for s in ann['stars'] if s.get('hip') in by_id]
    if len(errors)<30 or np.median(errors)>1 or np.percentile(errors,90)>2:
        raise ValueError('Calibration did not reproduce independent reference stars')
    model,ck=load_model(a.weights,allow_prototype=True)
    detections,heat=detect(image,model)
    del heat,model
    _,pred,pairs=match_labelled_points(detections['stars'],ann,3);known={i for _,i,_ in pairs}
    import rawpy
    with rawpy.imread(str(image)) as raw:
        rgb=raw.postprocess(gamma=(1,1),no_auto_bright=True,output_bps=16,use_camera_wb=False,user_wb=[1,1,1,1],
            demosaic_algorithm=rawpy.DemosaicAlgorithm.LINEAR,output_color=rawpy.ColorSpace.raw)
    green=rgb[...,1].astype(np.float32);del rgb
    tree=cKDTree(xy);groups=tree.query_ball_point(pred,1.)
    counts=Counter();unknown=Counter();records=[];supported=[];hips=Counter()
    for i,d in enumerate(detections['stars']):
        x,y=d['x'],d['y'];snr,width,shape=review.point_profile(green,x,y)
        ids=groups[i];hip=None;distance=None
        if i in known:status='existing_reference_star'
        elif any(l<=x<r and t<=y<b for l,t,r,b in ann.get('reviewed_background',[])):status='existing_reviewed_background_false_positive'
        elif len(ids)>1:status='ambiguous_catalogue_match'
        elif len(ids)==1 and shape:
            j=ids[0];hip=int(cat[j,0]);distance=float(np.linalg.norm(xy[j]-[x,y]));status='catalogue_and_profile_supported_silver_candidate';supported.append([x,y]);hips[hip]+=1
        elif shape:status='point_source_like_without_catalogue_confirmation'
        else:status='unconfirmed_profile_not_supported'
        row={'x':x,'y':y,'score':d['score'],'snr_green':snr,'width_proxy_px':width,'hip':hip,'catalogue_distance_px':distance,'status':status}
        records.append(row);counts[status]+=1
        if i not in known:unknown[status]+=1
    shift=[]
    if supported:
        for delta in [(30,0),(-30,0),(0,30),(0,-30)]:
            dist,_=cKDTree(xy+delta).query(np.asarray(supported));shift.append(int((dist<=1).sum()))
    # Save evidence and proposals; do not modify any active annotation or split.
    with gzip.open(out/'candidates.csv.gz','wt',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    summary={'image':str(image),'image_sha256':ann['image_sha256'],'weights':a.weights,
        'weights_sha256':hashlib.sha256(Path(a.weights).read_bytes()).hexdigest(),'split':ann['split'],
        'all_detections':len(records),'existing_matched':len(known),'original_unlabelled':len(records)-len(known),
        'counts':dict(counts),'unlabelled_counts':dict(unknown),'catalogue_records':total,
        'calibration_reference_median_px':float(np.median(errors)),'calibration_reference_p90_px':float(np.percentile(errors,90)),
        'shift_control_matches':shift,'unique_supported_hips':len(hips),'duplicate_hip_candidates':sum(v-1 for v in hips.values()),
        'human_verified_new_negatives':0,'labels_changed':False,'used_for_training':False,
        'limitations':'Catalogue/profile support is silver evidence, not exhaustive human truth. Profile rejection or catalogue absence does not prove noise. No test points become training labels.'}
    (out/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
