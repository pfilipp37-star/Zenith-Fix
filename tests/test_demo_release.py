import json

def test_status_save_retries_windows_file_lock(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='test';(tmp_path/ident).mkdir()
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    original=nav.os.replace;attempts=[]
    def replace(src,dest):
        attempts.append(1)
        if len(attempts)==1:raise PermissionError('temporary viewer lock')
        return original(src,dest)
    monkeypatch.setattr(nav.os,'replace',replace)
    monkeypatch.setattr(nav.time,'sleep',lambda delay:None)
    nav.store({'id':ident,'status':'done'})
    assert json.loads((tmp_path/ident/'status.json').read_text())['status']=='done'
    assert len(attempts)==2
    assert not list(tmp_path.rglob('*.partial'))

def test_only_available_originals_are_offered_as_demos(monkeypatch,tmp_path):
    import navigation_app as nav
    ident='f85278b9eee34b6792903bb54e306ec7'
    monkeypatch.setattr(nav,'RUNS',tmp_path)
    monkeypatch.setattr(nav,'jobs',{ident:{'id':ident}})
    c=nav.app.test_client()
    assert c.get('/api/demos').json==[]
    (tmp_path/ident).mkdir();(tmp_path/ident/'original.jpg').write_bytes(b'placeholder')
    rows=c.get('/api/demos').json
    assert len(rows)==1 and rows[0]['saved_result'] is True
