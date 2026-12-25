"""Native-pixel diagnostic crops for explicit review; never training originals."""
import csv,gzip,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.spatial import cKDTree
from zenith import candidate_review as review

ROOT=Path(__file__).resolve().parent


def main():
    out=ROOT/'audit/candidate_v8';out.mkdir(parents=True,exist_ok=True);items=[]
    for j in [1,2]:
        folder=ROOT/f'reports/candidate_audit_v8/hughes_train_{j}';meta=json.loads((folder/'summary.json').read_text(encoding='utf-8'))
        name=Path(meta['image']).stem;annfile=ROOT/'annotations_v6_reviewed'/('041_Hughes_'+name+'.json');ann=json.loads(annfile.read_text(encoding='utf-8'))
        review.CALIBRATION=ROOT/ann['negative_review_evidence']['source_calibration'];review.predicted_catalogue.cache_clear()
        cat,xy,_=review.predicted_catalogue(ann['capture_utc'],ann['exposure_s']);tree=cKDTree(xy)
        positive=cKDTree([[s['x'],s['y']] for s in ann['stars']])
        with gzip.open(folder/'candidates.csv.gz','rt',encoding='utf-8') as f:rows=list(csv.DictReader(f))
        rows=[r for r in rows if r['status']=='unconfirmed_profile_not_supported' and float(r['snr_green'])<1.8]
        import rawpy
        with rawpy.imread(meta['image']) as raw:
            rgb=raw.postprocess(gamma=(1,1),no_auto_bright=True,output_bps=16,use_camera_wb=False,user_wb=[1,1,1,1],
                demosaic_algorithm=rawpy.DemosaicAlgorithm.LINEAR,output_color=rawpy.ColorSpace.raw)
        chosen=[]
        for r in sorted(rows,key=lambda x:-float(x['score'])):
            x,y=int(r['x']),int(r['y'])
            if not (1700<x<5700 and 700<y<4200):continue
            if tree.query([x,y])[0]<10 or positive.query([x,y])[0]<16:continue
            if any(l-4<=x<rr+4 and t-4<=y<b+4 for l,t,rr,b in ann['reviewed_background']):continue
            if any((x-q['x'])**2+(y-q['y'])**2<40**2 for q in chosen):continue
            patch=rgb[y-24:y+24,x-24:x+24].astype(float)
            lo,hi=np.percentile(patch,[5,99.5]);display=np.uint8(np.clip((patch-lo)/max(hi-lo,1),0,1)*255)
            chosen.append({'x':x,'y':y,'score':float(r['score']),'snr_green':float(r['snr_green']),
                'source_annotation':str(annfile.relative_to(ROOT)),'catalogue_margin_px':float(tree.query([x,y])[0]),
                'proposed_negative_rectangle':[x-1,y-1,x+2,y+2],'display':display})
            if len(chosen)==12:break
        for q in chosen:
            ident=len(items);display=q.pop('display');image=Image.fromarray(display).resize((96,96),Image.Resampling.NEAREST)
            draw=ImageDraw.Draw(image);draw.rectangle([45,45,51,51],outline='red',width=1)
            q['panel_id']=ident;items.append(q);image.save(out/f'panel_{ident:02d}.png')
    sheet=Image.new('RGB',(4*170,((len(items)+3)//4)*145),'#e8e8e8');d=ImageDraw.Draw(sheet)
    for i,q in enumerate(items):
        x,y=(i%4)*170,(i//4)*145;sheet.paste(Image.open(out/f'panel_{i:02d}.png'),(x+3,y+22))
        d.text((x+3,y+3),f"{i}: ({q['x']},{q['y']})",fill='black');d.text((x+3,y+121),f"SNRgreen={q['snr_green']:.2f}",fill='black')
    sheet.save(out/'native_noise_review.png');(out/'proposals.json').write_text(json.dumps(items,indent=2),encoding='utf-8');print('Panels:',len(items))


if __name__=='__main__':main()
