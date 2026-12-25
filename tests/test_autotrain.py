import json
from zenith.autotrain import atomic_json, inspect_data, update_selection, validation_score


def result(tp=600, fp=8, unknown=100):
    return {'labelled_stars':650, 'matched_stars':tp,
        'recall_on_partial_labels':tp/650,
        'images':[{'verified_background_false_positives':fp,
                   'unreviewed_predictions_ignored':unknown}]}


def test_automatic_selection_penalizes_verified_fp_and_ignores_unknown():
    assert validation_score(result(unknown=100000)) == validation_score(result(unknown=0))
    state={'best_score':None, 'bad_epochs':0}
    assert update_selection(state, result(), 1, .002)
    best=state['best_score']
    assert not update_selection(state, result(tp=601, fp=20), 2, .002)
    assert state['best_epoch']==1 and state['bad_epochs']==1 and state['best_score']==best
    assert not update_selection(state, result(tp=599), 3, .002)
    assert state['bad_epochs']==2
    assert update_selection(state, result(tp=640, fp=3), 4, .002)
    assert state['bad_epochs']==0 and state['best_epoch']==4


def test_preflight_does_not_read_heldout_labels_or_image(tmp_path):
    # Metadata-only fixture: no synthetic photos and no actual training in this test.
    entries=[]
    for role, location in [('train','A'),('validation','B'),('test','C')]:
        entries.append({'split':role,'location_id':location,'session_id':location+'_night',
            'sha256':location,'image':role+'.bin','annotation':role+'.json'})
        if role=='test':continue
        (tmp_path/(role+'.bin')).write_bytes(b'metadata-test fixture; not a photograph')
        (tmp_path/(role+'.json')).write_text(json.dumps({
            'training_authorized':role=='train', 'stars':[{'x':1,'y':1}],
            'reviewed_background':[[10,10,20,20]] if role=='validation' else []}))
    index=tmp_path/'index.json';index.write_text(json.dumps(entries))
    first=inspect_data(index)
    assert first['training_photos']==1 and first['validation_star_labels']==1
    (tmp_path/'test.json').write_text('not valid JSON; must never be read for selection')
    assert inspect_data(index)['dataset_signature']==first['dataset_signature']


def test_status_save_retries_windows_file_sharing_error(tmp_path, monkeypatch):
    import os
    original=os.replace
    calls=[]
    def temporarily_locked(src,dst):
        calls.append(dst)
        if len(calls)<3:raise PermissionError(5,'temporary sharing violation')
        return original(src,dst)
    monkeypatch.setattr('zenith.autotrain.os.replace',temporarily_locked)
    monkeypatch.setattr('zenith.autotrain.time.sleep',lambda seconds:None)
    path=tmp_path/'status.json'
    atomic_json(path,{'stage':'training','step':12})
    assert len(calls)==3 and json.loads(path.read_text())['step']==12


def test_more_verified_false_positives_cannot_replace_the_best_model():
    state={'best_score':None,'bad_epochs':0}
    assert update_selection(state,result(tp=647,fp=1),0,0)
    assert not update_selection(state,result(tp=650,fp=3),1,0)
    assert state['best_validation']['matched']==647
    assert state['best_validation']['background_fp']==1


def test_early_stop_patience_counts_complete_epochs_not_partial_checks():
    from zenith.autotrain import record_validation
    state={'best_score':None,'bad_epochs':0}
    assert record_validation(state,result(tp=650,fp=0),0,0,False)
    for step in (800,1200,1600):
        assert not record_validation(state,result(tp=641,fp=0),0,0,False)
    assert state['bad_checks']==3 and state['bad_epochs']==0
    assert not record_validation(state,result(tp=641,fp=0),1,0,True)
    assert state['bad_epochs']==1
    assert not record_validation(state,result(tp=642,fp=0),1,0,False)
    assert state['bad_epochs']==1
    assert not record_validation(state,result(tp=642,fp=0),2,0,True)
    assert state['bad_epochs']==2
