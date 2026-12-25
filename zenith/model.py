import torch
from torch import nn
from torch.nn import functional as F

class Block(nn.Sequential):
    def __init__(self,a,b):
        super().__init__(nn.Conv2d(a,b,3,padding=1),nn.GroupNorm(4,b),nn.SiLU(),
                         nn.Conv2d(b,b,3,padding=1),nn.GroupNorm(4,b),nn.SiLU())

class StarNet(nn.Module):
    """Randomly initialized compact U-Net; no external weights or image normalization fit."""
    def __init__(self):
        super().__init__();self.a=Block(3,16);self.b=Block(16,32);self.c=Block(32,64)
        self.d=Block(96,32);self.e=Block(48,16);self.head=nn.Conv2d(16,1,1)
        nn.init.constant_(self.head.bias,-3.)
    def forward(self,x):
        a=self.a(x);b=self.b(F.avg_pool2d(a,2));c=self.c(F.avg_pool2d(b,2))
        d=self.d(torch.cat([F.interpolate(c,size=b.shape[-2:],mode='bilinear',align_corners=False),b],1))
        e=self.e(torch.cat([F.interpolate(d,size=a.shape[-2:],mode='bilinear',align_corners=False),a],1))
        return self.head(e)

def masked_loss(logits,target,mask):
    """Only explicitly supervised pixels contribute; unknown pixels have zero gradient."""
    raw=F.binary_cross_entropy_with_logits(logits.float(),target.float(),reduction='none')
    weights=torch.where(target>.5,8.,1.)*mask
    return (raw*weights).sum()/weights.sum().clamp_min(1)

def balanced_hard_loss(logits,target,mask):
    """Class-balanced loss, mining ONLY explicitly labelled negative pixels."""
    raw=F.binary_cross_entropy_with_logits(logits.float(),target.float(),reduction='none')
    positive=(target>.5)&(mask>0);negative=(target<=.5)&(mask>0)
    terms=[]
    if positive.any():terms.append(raw[positive].mean())
    if negative.any():
        n=raw[negative];k=min(n.numel(),max(256,int(positive.sum())*3))
        terms.append(n.mean()+n.topk(k).values.mean())
    return sum(terms)/max(len(terms),1) if terms else logits.float().sum()*0

def centered_heatmap_loss(logits,target,mask):
    """Teach a unique centre using soft targets ONLY inside known star support.

    Unknown sky has mask=0. Soft tails of an annotated star are not mined as
    background; only explicitly reviewed target==0 pixels are negatives.
    """
    raw=F.binary_cross_entropy_with_logits(logits.float(),target.float(),reduction='none')
    positive=(target>0)&(mask>0);negative=(target==0)&(mask>0);terms=[]
    if positive.any():
        weights=1+4*target[positive]
        terms.append((raw[positive]*weights).sum()/weights.sum())
    if negative.any():
        n=raw[negative];k=min(n.numel(),max(256,int(positive.sum())*3))
        terms.append(n.mean()+n.topk(k).values.mean())
    return sum(terms)/max(len(terms),1) if terms else logits.sum()*0

def anchor_consistency_loss(logits,anchor_logits,target,mask):
    """Preserve own accepted model on explicitly supervised training pixels only."""
    error=(logits.float()-anchor_logits.detach().float()).square()
    terms=[]
    for selected in [(target>0)&(mask>0),(target==0)&(mask>0)]:
        if selected.any():terms.append(error[selected].mean())
    return sum(terms)/max(len(terms),1) if terms else logits.float().sum()*0

def known_positive_retention_loss(logits,anchor_logits,target,mask):
    """One-sided retention of confident, labelled TRAIN centres on any camera.

    A teacher cannot label unknown sky or preserve a false negative here.
    The student remains free to increase a star's response and to fix background.
    """
    reference=anchor_logits.detach().float()
    selected=(target>=.75)&(mask>0)&(reference>0)
    error=F.relu(reference-logits.float()).square()
    return error[selected].mean() if selected.any() else logits.float().sum()*0


def known_star_peak_retention_loss(logits,anchor_logits,target,mask):
    """Retain a local detection peak near a labelled TRAIN star, never a negative.

    Supervision at a subpixel centre alone can miss the teacher's slightly offset
    maximum. Only small neighbourhoods of known star centres can receive a gradient.
    """
    centres=(target>=.75)&(mask>0)
    student=F.max_pool2d(logits.float(),5,stride=1,padding=2)
    reference=F.max_pool2d(anchor_logits.detach().float(),5,stride=1,padding=2)
    selected=centres&(reference>0)
    error=F.relu(reference+.2-student).square()
    return error[selected].mean() if selected.any() else logits.float().sum()*0


def reference_star_floor_loss(logits,anchor_logits,star_mask):
    """Protect weak accepted star responses; known negative regions are excluded.

    Hard mining avoids diluting a rare near-threshold star among bright sources.
    The mask is only a response-reference region around matched TRAIN stars.
    """
    reference=anchor_logits.detach().float();selected=(star_mask>0)&(reference>0)
    lower=torch.maximum(reference-.1,torch.full_like(reference,.35))
    error=F.relu(lower-logits.float()).square()
    if not selected.any():return logits.float().sum()*0
    values=error[selected];return values.topk(min(64,values.numel())).values.mean()
