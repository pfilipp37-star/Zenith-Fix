import torch
from zenith.model import balanced_hard_loss

def test_hard_negative_loss_masks_unknown_pixels():
    logits=torch.zeros(1,1,16,16,requires_grad=True)
    target=torch.zeros_like(logits);mask=torch.zeros_like(logits)
    target[0,0,1,1]=1;mask[0,0,1,1]=1;mask[0,0,4:8,4:8]=1
    balanced_hard_loss(logits,target,mask).backward()
    assert torch.all(logits.grad[mask==0]==0)
    assert logits.grad[0,0,1,1]<0
    assert torch.all(logits.grad[0,0,4:8,4:8]>0)

def test_negative_class_cannot_be_diluted_by_more_positive_pixels():
    target=torch.ones(1,1,16,16);mask=torch.ones_like(target)
    target[0,0,0,0]=0
    logits=torch.full_like(target,8,requires_grad=True)
    loss=balanced_hard_loss(logits,target,mask);loss.backward()
    assert loss>7 and logits.grad[0,0,0,0]>.9
