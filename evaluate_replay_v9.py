"""Strict train/validation identity regression gates; test is never loaded."""
import argparse,gzip,json
from pathlib import Path
import torch
from zenith.autotrain import export_best
from zenith.infer import load_model,detect
from zenith.evaluate import point_metrics,match_labelled_points

ROOT=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',required=True);p.add_argument('--name',required=True);a=p.parse_args()
    torch.set_num_threads(3);out=ROOT/'reports/loss_diagnosis_v9';weights=ROOT/'weights'/('star_detector_v9_'+a.name+'.pt')
    export_best(ROOT/a.checkpoint,weights,{},fallback_checkpoint=ROOT/'weights/star_detector_stable_v5.pt')
    model,_=load_model(weights,allow_prototype=True);reference,_=load_model(ROOT/'weights/star_detector_hardnegative_v8_candidate.pt',allow_prototype=True)
    index=ROOT/'annotations_v9_shape/index.json';rows=json.loads(index.read_text());result={'train':[],'validation':[],'lost':[],'gained':[]}
    for split in ['train','validation']:
        for e in rows:
            if e['split']!=split:continue
            ann=json.loads((index.parent/e['annotation']).read_text());image=index.parent/e['image']
            source=out/(Path(e['annotation']).stem+'_baseline_detections.json.gz') if split=='train' else out/('reference_validation_'+Path(e['annotation']).stem+'.json.gz')
            if source.exists():
                with gzip.open(source,'rt',encoding='utf-8') as f:baseline=json.load(f)
            else:
                baseline,heat=detect(image,reference);del heat
                with gzip.open(source,'wt',encoding='utf-8') as f:json.dump(baseline,f)
            predictions,heat=detect(image,model);del heat
            metrics=point_metrics(predictions['stars'],ann);metrics['image']=e['image'];result[split].append(metrics)
            _,_,pb=match_labelled_points(baseline['stars'],ann,3);_,_,pa=match_labelled_points(predictions['stars'],ann,3)
            before={i for i,_,_ in pb};after={i for i,_,_ in pa}
            for label,indices in [('lost',before-after),('gained',after-before)]:
                for i in sorted(indices):result[label].append({'split':split,'image':e['image'],'truth_index':i,'hip':ann['stars'][i].get('hip')})
            with gzip.open(out/(a.name+'_'+Path(e['annotation']).stem+'_detections.json.gz'),'wt',encoding='utf-8') as f:json.dump(predictions,f)
            print(json.dumps({'split':split,**metrics}),flush=True)
    result['all_old_train_stars_retained']=not any(q['split']=='train' for q in result['lost'])
    result['all_old_validation_stars_retained']=not any(q['split']=='validation' for q in result['lost'])
    result['train_fp']=sum(q['verified_background_false_positives'] for q in result['train'])
    result['validation_fp']=sum(q['verified_background_false_positives'] for q in result['validation'])
    result['acceptance_gate']=result['all_old_train_stars_retained'] and result['all_old_validation_stars_retained'] and result['train_fp']<14 and result['validation_fp']==0
    result['test_used']=False;result['weights']=str(weights);result['checkpoint']=a.checkpoint
    (out/(a.name+'_evaluation.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['train','validation','lost','gained']},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
