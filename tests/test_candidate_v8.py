import json
from pathlib import Path

import pytest

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.skipif(not (ROOT/'annotations_v8_reviewed/index.json').exists(),
                   reason='local training annotations are not part of the repository')
def test_v8_changes_only_training_and_never_uses_forrest_labels():
    base=ROOT/'annotations_v6_reviewed';new=ROOT/'annotations_v8_reviewed'
    index=json.loads((new/'index.json').read_text(encoding='utf-8'))
    assert json.loads((base/'index.json').read_text(encoding='utf-8'))==index
    changed=[]
    for r in index:
        old=(base/r['annotation']).read_bytes();blob=(new/r['annotation']).read_bytes()
        if old!=blob:
            assert r['split']=='train' and r['location_id']=='DFN_041_Hughes'
            changed.append(r)
    assert len(changed)==2


@pytest.mark.skipif(not (ROOT/'annotations_v8_reviewed/index.json').exists(),
                   reason='local training annotations are not part of the repository')
def test_v8_added_stars_are_evidence_filtered_and_background_does_not_overlap():
    root=ROOT/'annotations_v8_reviewed'
    added=regions=0
    for r in json.loads((root/'index.json').read_text(encoding='utf-8')):
        a=json.loads((root/r['annotation']).read_text(encoding='utf-8'))
        review=a.get('v8_additional_review')
        if not review:continue
        added+=review['added_stars'];regions+=len(review['added_background'])
        for s in a['stars']:
            if 'catalogue_residual_px' in s:
                assert s['snr_green']>=10 and s['catalogue_residual_px']<=.5
            for l,t,rr,b in review['added_background']:
                assert not (l-2<=s['x']<rr+2 and t-2<=s['y']<b+2)
    assert added==1184 and regions==13


def test_focused_training_selects_tiles_without_changing_normal_dataset():
    from zenith.dataset import training_box_allowed
    assert training_box_allowed({},(0,0,512,512))
    a={'training_tile_regions':[[100,100,107,107]]}
    assert training_box_allowed(a,(0,0,512,512))
    assert not training_box_allowed(a,(512,512,1024,1024))
    assert not training_box_allowed({'training_tile_regions':[]},(0,0,512,512))


def test_peak_retention_has_no_negative_or_distant_unknown_supervision():
    import torch
    from zenith.model import known_star_peak_retention_loss
    teacher=torch.full((1,1,16,16),-3.);teacher[0,0,7,9]=2.
    student=torch.full_like(teacher,-3.,requires_grad=True)
    target=torch.zeros_like(teacher);target[0,0,7,7]=1
    mask=(target>0).float()
    loss=known_star_peak_retention_loss(student,teacher,target,mask);loss.backward()
    assert loss>0 and (student.grad<=0).all()
    assert not student.grad[0,0,:4].any() and not student.grad[0,0,11:].any()
    empty=known_star_peak_retention_loss(student,teacher,target*0,mask*0)
    assert empty.item()==0
