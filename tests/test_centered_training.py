import numpy as np
import torch
from zenith.dataset import supervision
from zenith.model import centered_heatmap_loss


def test_soft_centres_preserve_the_unknown_mask():
    ann={'stars':[{'x':6.,'y':7.}], 'reviewed_background':[[0,0,2,2]]}
    flat,mask=supervision(ann,(0,0,16,16))
    soft,soft_mask=supervision(ann,(0,0,16,16),centered=True)
    assert np.array_equal(mask,soft_mask)
    assert soft[7,6]==1 and 0<soft[7,8]<soft[7,7]<1
    assert soft[7,9]==0 and soft_mask[7,9]==0
    logits=torch.zeros(1,1,16,16,requires_grad=True)
    target=torch.from_numpy(soft)[None,None];m=torch.from_numpy(mask)[None,None]
    centered_heatmap_loss(logits,target,m).backward()
    assert torch.all(logits.grad[m==0]==0)
    assert logits.grad[0,0,7,6]<0 and logits.grad[0,0,7,8]>0


def test_epoch_shuffle_resumes_without_consuming_augmentation_rng():
    from zenith.train import training_order
    before=torch.get_rng_state().clone()
    full=training_order(100,31,2)
    assert sorted(full)==list(range(100))
    assert training_order(100,31,2,24)==full[24:]
    assert training_order(100,31,3)!=full
    assert torch.equal(before,torch.get_rng_state())
