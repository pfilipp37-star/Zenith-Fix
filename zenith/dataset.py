import json,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
import torch
from torch.utils.data import Dataset
from functools import lru_cache
from .tiles import boxes
from .image_io import read_rgb


def training_box_allowed(annotation,box):
    regions=annotation.get('training_tile_regions')
    if regions is None:return True
    x,y,x2,y2=box
    return any(max(x,l)<min(x2,r) and max(y,t)<min(y2,b) for l,t,r,b in regions)

def supervision(annotation,box,centered=False,center_sigma=1.2):
    x,y,x2,y2=box;h=y2-y;w=x2-x
    target=np.zeros((h,w),np.float32);mask=np.zeros((h,w),np.float32)
    # Background rectangles must be explicitly visually checked, not inferred from missing stars.
    for r in annotation.get('reviewed_background',[]):
        a,b,c,d=r;aa=max(x,a);bb=max(y,b);cc=min(x2,c);dd=min(y2,d)
        if cc>aa and dd>bb:mask[bb-y:dd-y,aa-x:cc-x]=1
    for s in annotation.get('stars',[]):
        sx,sy=s['x']-x,s['y']-y;r=annotation.get('positive_radius_px',2)
        a=max(0,int(sx-r-1));b=max(0,int(sy-r-1));c=min(w,int(sx+r+2));d=min(h,int(sy+r+2))
        if c<=a or d<=b:continue
        yy,xx=np.mgrid[b:d,a:c];inside=(xx-sx)**2+(yy-sy)**2<=r*r
        values=np.exp(-((xx-sx)**2+(yy-sy)**2)/(2*center_sigma**2)) if centered else np.ones_like(xx,dtype=np.float32)
        region=target[b:d,a:c]
        region[inside]=np.maximum(region[inside],values[inside]);mask[b:d,a:c][inside]=1
    for shape in annotation.get('ignore_rectangles',[]):
        a,b,c,d=shape;aa=max(x,a);bb=max(y,b);cc=min(x2,c);dd=min(y2,d)
        if cc>aa and dd>bb:mask[bb-y:dd-y,aa-x:cc-x]=0
    return target,mask

class SparseTiles(Dataset):
    def __init__(self,index,split='train',size=512,overlap=128,augment=False,centered=False,center_sigma=1.2,return_anchor_mask=False,photometric=True):
        self.root=Path(index).resolve().parent
        entries=json.loads(Path(index).read_text(encoding='utf-8'));self.tiles=[];self.images=0;positive_keys=set()
        for entry in entries:
            if entry['split']!=split:continue
            ann=json.loads((self.root/entry['annotation']).read_text(encoding='utf-8'))
            if not ann.get('training_authorized',False):continue
            previous=len(self.tiles)
            for box in boxes(ann['width'],ann['height'],size,overlap):
                if split=='train' and not training_box_allowed(ann,box):continue
                # Unlabeled tiles are still covered by the inference grid; they carry no training loss.
                target,mask=supervision(ann,box)
                if mask.any():
                    self.tiles.append((entry,ann,box))
                    if target.any():positive_keys.add((entry['annotation'],box))
            if len(self.tiles)>previous:self.images+=1
        if not self.tiles:raise ValueError(f'No explicitly supervised tiles for {split}')
        self.size=size
        self.augment=augment
        self.photometric=photometric
        self.centered=centered
        self.center_sigma=center_sigma
        self.return_anchor_mask=return_anchor_mask
        # Repeat only genuinely inspected background tiles to avoid all-positive mini-batches.
        # This does not add new labels or count them as independent images.
        anchors=[tile for tile in self.tiles if any(
            max(tile[2][0],r[0])<min(tile[2][2],r[2]) and max(tile[2][1],r[1])<min(tile[2][3],r[3])
            for r in tile[1].get('reviewed_background',[]))]
        if split=='train' and anchors:
            self.tiles=[v for i,tile in enumerate(self.tiles) for v in (tile,anchors[i%len(anchors)])]
        self.positive_indices=[i for i,(entry,ann,box) in enumerate(self.tiles) if (entry['annotation'],box) in positive_keys]
        self.hard_negative_indices=[i for i,(entry,ann,box) in enumerate(self.tiles) if any(
            max(box[0],r[0])<min(box[2],r[2]) and max(box[1],r[1])<min(box[3],r[3])
            for r in ann.get('hard_negative_replay_regions',[]))]
        self.fragile_positive_indices=[i for i,(entry,ann,box) in enumerate(self.tiles) if any(
            max(box[0],r[0])<min(box[2],r[2]) and max(box[1],r[1])<min(box[3],r[3])
            for r in ann.get('fragile_star_replay_regions',[]))]
        positive_set=set(self.positive_indices)
        self.negative_indices=[i for i in range(len(self.tiles)) if i not in positive_set]
        self.positive_groups={};self.negative_groups={}
        for indices,groups in [(self.positive_indices,self.positive_groups),(self.negative_indices,self.negative_groups)]:
            for i in indices:
                entry,ann,box=self.tiles[i]
                groups.setdefault(entry['location_id'],[]).append(i)
    # 49 native RGB training frames are ~1.8 GiB; fits comfortably in 32 GiB.
    # A three-frame cache thrashes when using a genuinely shuffled sampler.
    @lru_cache(maxsize=64)
    def image(self,path):
        return read_rgb(path)
    def __len__(self):return len(self.tiles)
    def __getitem__(self,i):
        entry,ann,box=self.tiles[i]
        im=self.image(str((self.root/entry['image']).resolve()));a=np.asarray(im.crop(box)).copy()
        t,m=supervision(ann,box,centered=self.centered,center_sigma=self.center_sigma);h,w=t.shape
        has_peak_reference='reference_star_peaks' in ann
        reference=(supervision({'stars':ann.get('reference_star_peaks',[]),'positive_radius_px':3,
            'ignore_rectangles':ann.get('ignore_rectangles',[])},box)[1] if has_peak_reference else np.zeros_like(m))
        if h<self.size or w<self.size:
            a=np.pad(a,((0,self.size-h),(0,self.size-w),(0,0)),mode='edge');t=np.pad(t,((0,self.size-h),(0,self.size-w)));m=np.pad(m,((0,self.size-h),(0,self.size-w)))
            reference=np.pad(reference,((0,self.size-h),(0,self.size-w)))
        x=torch.from_numpy(a).permute(2,0,1).float()/255
        if self.augment and self.photometric:
            # Photometric transforms of real pixels only; no artificial stars/noise.
            if torch.rand(())<.5:x=x.mean(0,keepdim=True).expand(3,-1,-1).clone()
            gain=torch.exp(torch.empty(()).uniform_(-.7,1.4));x=(x*gain).clamp(0,1)
        t=torch.from_numpy(t)[None];m=torch.from_numpy(m)[None];reference=torch.from_numpy(reference)[None]
        if self.augment and self.centered:
            k=int(torch.randint(4,()).item())
            x,t,m,reference=[torch.rot90(v,k,(-2,-1)) for v in (x,t,m,reference)]
            if torch.rand(())<.5:x,t,m,reference=[v.flip(-1) for v in (x,t,m,reference)]
        if self.return_anchor_mask:
            preservation=m.clone() if ann.get('preserve_reference_response',True) else torch.zeros_like(m)
            if ann.get('preserve_reference_stars_only'):preservation=m*(t>0)
            if has_peak_reference:preservation=reference*(1-((m>0)&(t==0)).float())
            return x,t,m,preservation
        return x,t,m
