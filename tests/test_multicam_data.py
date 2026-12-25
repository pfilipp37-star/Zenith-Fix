import json
from pathlib import Path
from zenith.splits import verify


def test_multicam_roles_and_unknown_masks_preserve_heldout_locations():
    root=Path(__file__).resolve().parents[1]
    folder=root/'annotations_v6_reviewed'
    if not (folder/'index.json').exists():return
    index=json.loads((folder/'index.json').read_text(encoding='utf-8'))
    assert verify(index)['leakage_check']=='passed'
    trained=[r for r in index if r['split']=='train']
    assert all(r['location_id'] not in {'DFN_Forrest','DFN_63_OMalley','Liverpool_LaPalma'} for r in trained)
    assert len({r['location_id'] for r in trained})==4
    for row in index:
        ann=json.loads((folder/row['annotation']).read_text(encoding='utf-8'))
        if row['split']!='train':
            prior=root/'annotations_v3'/row['annotation']
            if prior.exists():assert prior.read_bytes()==(folder/row['annotation']).read_bytes()
            assert not ann.get('training_authorized')
        for s in ann['stars']:
            assert 0<=s['x']<ann['width'] and 0<=s['y']<ann['height']
            assert not any(a<=s['x']<c and b<=s['y']<d for a,b,c,d in ann.get('reviewed_background',[]))
