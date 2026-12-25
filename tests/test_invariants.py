import numpy as np
import pytest
from zenith.tiles import boxes
from zenith.splits import verify

@pytest.mark.parametrize('w,h,size,overlap',[(37,29,64,16),(1025,769,256,64),(4056,3040,512,128)])
def test_tiling_covers_every_pixel(w,h,size,overlap):
    mask=np.zeros((h,w),np.uint8)
    for x,y,x2,y2 in boxes(w,h,size,overlap):mask[y:y2,x:x2]=1
    assert mask.all()

def test_reject_cross_split_duplicate_and_location():
    index=[{'image':'a','split':'train','location_id':'A','session_id':'night1','sha256':'same'},
           {'image':'b','split':'test','location_id':'B','session_id':'night2','sha256':'same'}]
    with pytest.raises(ValueError,match='Leakage'):verify(index)
    index[1]['sha256']='different';index[1]['location_id']='A'
    with pytest.raises(ValueError,match='Leakage'):verify(index)

def test_unknown_pixels_have_zero_loss_gradient():
    import torch
    from zenith.model import masked_loss
    p=torch.zeros(1,1,8,8,requires_grad=True);y=torch.zeros_like(p);y.data[0,0,1,1]=1;m=torch.zeros_like(p);m.data[0,0,1:3,1:3]=1
    masked_loss(p,y,m).backward();assert torch.all(p.grad[m==0]==0);assert p.grad[0,0,1,1]<0

def test_partial_evaluation_ignores_unknown():
    from zenith.evaluate import point_metrics
    ann={'stars':[{'x':10,'y':20}],'reviewed_background':[[0,0,5,5]]}
    r=point_metrics([{'x':11,'y':20},{'x':40,'y':50},{'x':2,'y':2}],ann)
    assert r['matched_stars']==1 and r['verified_background_false_positives']==1 and r['unreviewed_predictions_ignored']==1
    assert r['full_image_precision'] is None

def test_missing_independent_orientation_rejected():
    from zenith.astronomy import solve_geography
    with pytest.raises(ValueError,match='Independent orientation'):solve_geography([],[],[],'2026-01-01T00:00:00Z',np.eye(3))
