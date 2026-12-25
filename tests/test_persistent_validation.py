import io
import json
import torch
import pytest
from zenith.train import request_validation


def test_validation_handshake_preserves_model_optimizer_and_rng():
    model=torch.nn.Linear(2,1)
    opt=torch.optim.AdamW(model.parameters(),lr=1e-5)
    model(torch.ones(1,2)).square().sum().backward();opt.step();opt.zero_grad()
    params=[p.detach().clone() for p in model.parameters()]
    optimizer_id=id(opt);rng=torch.get_rng_state().clone()
    for step in [400,800]:
        output=io.StringIO()
        reply=request_validation(step,0,step,False,
            io.StringIO(json.dumps({'step':step,'action':'continue','lr':1e-5})+'\n'),output)
        event=json.loads(output.getvalue())
        assert event['event']=='validation_ready' and event['step']==step
        assert reply['action']=='continue'
    assert optimizer_id==id(opt) and len(opt.state)==2
    assert all(torch.equal(p,q) for p,q in zip(model.parameters(),params))
    assert torch.equal(torch.get_rng_state(),rng)


def test_disconnected_or_wrong_controller_is_not_silently_accepted():
    with pytest.raises(RuntimeError,match='disconnected'):
        request_validation(400,0,400,False,io.StringIO(''),io.StringIO())
    with pytest.raises(ValueError):
        request_validation(400,0,400,False,io.StringIO('{"step":800,"action":"continue"}\n'),io.StringIO())
    with pytest.raises(ValueError):
        request_validation(400,0,400,False,io.StringIO('{"step":400,"action":"continue","lr":0}\n'),io.StringIO())


def test_epoch_end_can_stop_without_another_process():
    output=io.StringIO()
    reply=request_validation(8560,1,0,True,
        io.StringIO('{"step":8560,"action":"stop"}\n'),output)
    assert reply['action']=='stop'
    event=json.loads(output.getvalue())
    assert event['epoch_finished'] and event['epoch']==1 and event['next_batch']==0


def test_real_pipe_roundtrips_keep_one_worker_process():
    import subprocess
    import sys
    program="import os,json\nfrom zenith.train import request_validation\nprint(json.dumps({'pid':os.getpid()}),flush=True)\nfor step in [400,800]:\n request_validation(step,0,step,False)\n"
    worker=subprocess.Popen([sys.executable,'-X','utf8','-c',program],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    replies=''.join(json.dumps({'step':step,'action':'continue'})+'\n' for step in [400,800])
    try:
        output,error=worker.communicate(replies,timeout=20)
    except subprocess.TimeoutExpired:
        worker.kill();worker.communicate();raise
    assert worker.returncode==0,error
    records=[json.loads(line) for line in output.splitlines()]
    events=records[1:]
    assert [r['step'] for r in events]==[400,800]
    # Windows venv launchers can have a different PID from the actual interpreter.
    assert {r['trainer_pid'] for r in events}=={records[0]['pid']}
