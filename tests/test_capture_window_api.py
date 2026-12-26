"""Exercise the actual HTTP validation boundary without launching detection."""
import copy
import pytest
from test_capture_window import record


@pytest.fixture
def endpoint(monkeypatch):
    import navigation_app as server
    state={'id':'window-test','photo_sha256':'test-photo','status':'done','result':{'preserved':True}}
    monkeypatch.setattr(server,'jobs',{'window-test':state})
    monkeypatch.setattr(server,'store',lambda job:None)
    submitted=[]
    monkeypatch.setattr(server.pool,'submit',lambda *args:submitted.append(args))
    return server.app.test_client(),state,submitted


def test_bad_sensor_window_cannot_erase_previous_result(endpoint):
    client,state,submitted=endpoint;r=record();r['gravity_samples']=r['gravity_samples'][9:]
    response=client.post('/api/solve',json={'id':'window-test','utc':r['utc'],'gravity_record':r})
    assert response.status_code==400
    assert 'bracket' in response.get_json()['error']
    assert state['result']=={'preserved':True} and not submitted


def test_valid_sensor_window_reaches_worker(endpoint):
    client,state,submitted=endpoint;r=record()
    response=client.post('/api/solve',json={'id':'window-test','utc':r['utc'],'gravity_record':r})
    assert response.status_code==200
    assert state['status']=='queued' and len(submitted)==1
    assert submitted[0][-1]['utc_reference']=='exposure_midpoint'
