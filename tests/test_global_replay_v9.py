import pytest
from pathlib import Path
from zenith.train import global_and_hard_order
ROOT=Path(__file__).resolve().parents[1]


def test_hard_replay_never_drops_global_tiles_and_resumes_exactly():
    order=global_and_hard_order(13,[2,7],2,123,0)
    assert set(order)==set(range(13))
    assert len(order)%2==0 and len(order)>13
    assert order.count(2)+order.count(7)>2
    assert global_and_hard_order(13,[2,7],2,123,0,8)==order[8:]
    assert global_and_hard_order(13,[2,7],2,123,1)!=order


def test_hard_replay_requires_real_reviewed_regions():
    with pytest.raises(ValueError):global_and_hard_order(13,[],2,123,0)


@pytest.mark.skipif(not (ROOT/'annotations_v9_shape/index.json').exists(),
                    reason='local v9 shape annotations are not part of the repository')
def test_shape_replay_has_only_train_reference_peaks_and_keeps_holdouts():
    import json
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    new=root/'annotations_v9_shape';base=root/'annotations_v9_replay'
    rows=json.loads((new/'index.json').read_text(encoding='utf-8'));total=0
    for r in rows:
        if r['split']!='train':
            assert (new/r['annotation']).read_bytes()==(base/r['annotation']).read_bytes()
        else:
            a=json.loads((new/r['annotation']).read_text(encoding='utf-8'))
            assert 'training_tile_regions' not in a
            assert a['hard_negative_replay_regions']
            total+=len(a['reference_star_peaks'])
    assert total==2773


def test_fragile_replay_pairs_hard_and_weak_without_dropping_global_data():
    order=global_and_hard_order(12,[1],2,10,0,fragile=[9])
    assert set(order)==set(range(12))
    assert order[4:6]==[1,9] and order[10:12]==[1,9]
    assert global_and_hard_order(12,[1],2,10,0,6,fragile=[9])==order[6:]


def test_weak_star_floor_ignores_noise_and_frozen_reference_gradients():
    import torch
    from zenith.model import reference_star_floor_loss
    p=torch.full((1,1,16,16),-.2,requires_grad=True)
    reference=torch.ones_like(p,requires_grad=True)*.01
    mask=torch.zeros_like(p);mask[0,0,4,4]=1
    reference_star_floor_loss(p,reference,mask).backward()
    assert p.grad[0,0,4,4]<0 and torch.count_nonzero(p.grad)==1
    assert reference_star_floor_loss(p,reference,mask*0).item()==0
