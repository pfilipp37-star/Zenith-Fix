import argparse,json,time
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter
import torch
from .model import StarNet
from .tiles import boxes,blend_window
from .image_io import read_rgb

RAW_SUFFIXES={'.nef','.arw','.cr2','.cr3','.dng','.orf','.raf'}


def model_for_image(model,image):
    if getattr(model,'inference_config',{}).get('raw_expert_only') and Path(image).suffix.lower() not in RAW_SUFFIXES:
        return model.fallback_model
    return model

def load_model(checkpoint,device='cuda',allow_prototype=False):
    ck=torch.load(checkpoint,map_location='cpu',weights_only=True)
    if ck.get('status')!='trained' and not allow_prototype:
        raise ValueError('Checkpoint is an experimental prototype; explicitly set allow_prototype=True')
    m=StarNet();m.load_state_dict(ck['model']);m.to(device).eval();m.inference_config=ck.get('inference',{})
    if m.inference_config.get('raw_expert_only'):
        if 'fallback_model' not in ck:raise ValueError('RAW expert bundle has no frozen standard-image branch')
        fallback=StarNet();fallback.load_state_dict(ck['fallback_model']);fallback.to(device).eval()
        fallback.inference_config={};m.fallback_model=fallback
    return m,ck

def refine_coordinates(gray,stars):
    """Image-only local flux centroids. No catalogue or annotated coordinates."""
    h,w=gray.shape;refined=[];grid={}
    for s in stars:
        sx,sy=int(round(s['x'])),int(round(s['y']))
        x0,y0=max(0,sx-4),max(0,sy-4);x1,y1=min(w,sx+5),min(h,sy+5)
        search=gray[y0:y1,x0:x1]
        py,px=np.unravel_index(np.argmax(search),search.shape);cx,cy=x0+px,y0+py
        a,b=max(0,cx-3),max(0,cy-3);c,d=min(w,cx+4),min(h,cy+4)
        patch=gray[b:d,a:c];yy,xx=np.mgrid[b:d,a:c]
        ring=gray[max(0,cy-7):min(h,cy+8),max(0,cx-7):min(w,cx+8)]
        background=float(np.median(ring))
        weights=np.maximum(patch-background,0)**2
        weights*=((xx-cx)**2+(yy-cy)**2<=6.25)
        mass=weights.sum()
        x=float((xx*weights).sum()/mass) if mass else float(sx)
        y=float((yy*weights).sum()/mass) if mass else float(sy)
        gx,gy=int(x)//4,int(y)//4
        nearby=[q for u in range(gx-1,gx+2) for v in range(gy-1,gy+2) for q in grid.get((u,v),[])]
        if all((x-q['x'])**2+(y-q['y'])**2>16 for q in nearby):
            q=s|{'x':x,'y':y};refined.append(q);grid.setdefault((gx,gy),[]).append(q)
    return refined

@torch.inference_mode()
def detect(image,model,device='cuda',size=512,overlap=128,threshold=.5,context=None,refine=None):
    if not 0<threshold<1:raise ValueError('threshold must be between zero and one')
    model=model_for_image(model,image)
    config=getattr(model,'inference_config',{})
    context=config.get('context',0) if context is None else context
    refine=config.get('refine_coordinates',False) if refine is None else refine
    if context<0:raise ValueError('context must be nonnegative')
    gray=None
    with read_rgb(image,raw_green=config.get('raw_green',False)) as im:
        w,h=im.size
        if context or refine:
            original=np.asarray(im)
            if context:padded=np.pad(original,((context,context),(context,context),(0,0)),mode='reflect')
            if refine:gray=original.astype(np.float32).mean(axis=2)
        total=np.zeros((h,w),np.float32);weight=np.zeros((h,w),np.float32)
        for x,y,x2,y2 in boxes(w,h,size,overlap):
            a=(padded[y:y2+2*context,x:x2+2*context].copy() if context else np.asarray(im.crop((x,y,x2,y2))).copy())
            t=torch.from_numpy(a).permute(2,0,1).unsqueeze(0).to(device,dtype=torch.float32)/255
            with torch.autocast(device_type=device,dtype=torch.float16,enabled=device=='cuda'):
                pred=model(t).float().sigmoid()[0,0].cpu().numpy()
            if context:pred=pred[context:context+y2-y,context:context+x2-x]
            win=blend_window(y2-y,x2-x);total[y:y2,x:x2]+=pred*win;weight[y:y2,x:x2]+=win
    if np.any(weight<=0):raise RuntimeError('Tiling left pixels uncovered')
    heat=total/weight
    yy,xx=np.where((heat==maximum_filter(heat,size=7)) & (heat>=threshold))
    if len(xx)>500000:raise RuntimeError('More than 500000 local maxima: prototype confidence map is degenerate; no trustworthy detection list returned')
    order=np.argsort(heat[yy,xx])[::-1];stars=[];grid={}
    for i in order:
        x,y=int(xx[i]),int(yy[i]);gx,gy=x//4,y//4
        nearby=[s for a in range(gx-1,gx+2) for b in range(gy-1,gy+2) for s in grid.get((a,b),[])]
        if all((x-s['x'])**2+(y-s['y'])**2>16 for s in nearby):
            s={'x':x,'y':y,'score':float(heat[y,x])};stars.append(s);grid.setdefault((gx,gy),[]).append(s)
    if refine:stars=refine_coordinates(gray,stars)
    return {'width':w,'height':h,'all_pixels_covered':True,'stars':stars,'inference_context':context,'coordinates_refined':refine},heat

def main():
    a=argparse.ArgumentParser();a.add_argument('image');a.add_argument('--weights',required=True);a.add_argument('--output',default='detections.json');a.add_argument('--threshold',type=float,default=.5);a.add_argument('--allow-prototype',action='store_true');a.add_argument('--device',default='cuda');a.add_argument('--tile',type=int,default=512);p=a.parse_args()
    m,c=load_model(p.weights,p.device,p.allow_prototype);start=time.time();r,h=detect(p.image,m,p.device,size=p.tile,threshold=p.threshold)
    r.update(checkpoint_status=c.get('status'),seconds=time.time()-start,coordinates='decoded pixel coordinates; Pillow EXIF rotation not applied; RAW orientation follows rawpy decoder defaults')
    Path(p.output).write_text(json.dumps(r,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in r.items() if k!='stars'}));print('detections',len(r['stars']))
if __name__=='__main__':main()
