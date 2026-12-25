"""Per-reference failure analysis; never writes active annotations or weights."""
import json,gzip,math
from pathlib import Path
from collections import Counter
import numpy as np
import torch
from scipy.spatial import cKDTree
from zenith.infer import load_model,detect
from zenith.evaluate import match_labelled_points
from zenith.tiles import boxes
from zenith.dataset import training_box_allowed

ROOT=Path(__file__).resolve().parent


def main():
    torch.set_num_threads(3);index=ROOT/'annotations_v8_focus/index.json';rows=json.loads(index.read_text())
    before,_=load_model(ROOT/'weights/star_detector_hardnegative_v8_candidate.pt',allow_prototype=True)
    after,_=load_model(ROOT/'weights/star_detector_hardnegative_v8_focus_candidate.pt',allow_prototype=True)
    lost=[];gained=[];counts=Counter()
    out=ROOT/'reports/loss_diagnosis_v9';out.mkdir(parents=True,exist_ok=True)
    for row in rows:
        if row['split']!='train':continue
        ann=json.loads((index.parent/row['annotation']).read_text());image=index.parent/row['image']
        a,h0=detect(image,before);b,h1=detect(image,after)
        _,_,pa=match_labelled_points(a['stars'],ann,3);_,_,pb=match_labelled_points(b['stars'],ann,3)
        ma={t:p for t,p,_ in pa};mb={t:p for t,p,_ in pb};tree=cKDTree([[d['x'],d['y']] for d in b['stars']])
        replay_boxes=[q for q in boxes(ann['width'],ann['height'],512,128) if training_box_allowed(ann,q)]
        with gzip.open(out/(Path(row['annotation']).stem+'_baseline_detections.json.gz'),'wt',encoding='utf-8') as f:json.dump(a,f)
        with gzip.open(out/(Path(row['annotation']).stem+'_focus_detections.json.gz'),'wt',encoding='utf-8') as f:json.dump(b,f)
        for i in sorted(set(ma)-set(mb)):
            s=ann['stars'][i];x,y=s['x'],s['y'];ox,oy=int(round(x)),int(round(y));yy,xx=np.mgrid[max(0,oy-4):oy+5,max(0,ox-4):ox+5]
            local=h1[max(0,oy-4):oy+5,max(0,ox-4):ox+5];selected=(xx-x)**2+(yy-y)**2<=9
            peak=float(local[selected].max());dist,j=tree.query([x,y]);old=a['stars'][ma[i]]
            covered=any(l<=x<r and t<=y<bot for l,t,r,bot in replay_boxes)
            reason='confidence_below_threshold' if peak<.5 else 'peak_shift_or_nonmaximum_suppression'
            result={'image':row['image'],'truth_index':i,'hip':s.get('hip'),'x':x,'y':y,'baseline_peak':old,
                'after_best_score_within_3px':peak,'after_score_at_old_peak':float(h1[old['y'],old['x']]),
                'nearest_after_distance_px':float(dist),'nearest_after':b['stars'][int(j)],'inside_replayed_tile':covered,'reason':reason}
            lost.append(result);counts[reason]+=1;counts['inside_replayed_tile' if covered else 'outside_replayed_tiles']+=1
        for i in sorted(set(mb)-set(ma)):gained.append({'image':row['image'],'truth_index':i,'hip':ann['stars'][i].get('hip')})
        del h0,h1
    result={'lost':lost,'gained':gained,'lost_count':len(lost),'gained_count':len(gained),'net_loss':len(lost)-len(gained),'counts':dict(counts),
        'comparison':'initial additional v8 vs aggressive focused v8; same labels, native pixels, threshold 0.5, matching radius 3px'}
    (out/'diagnosis.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k not in ['lost','gained']},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
