import torch
from zenith.model import anchor_consistency_loss
from zenith.train import balanced_training_order
from zenith.autotrain import restore_accepted_training


def test_balanced_epoch_covers_both_pools_and_resumes_exactly():
    positive=[0,2,4];negative=[1,3,5,7,9]
    order=balanced_training_order(positive,negative,2,42,0)
    assert set(order)==set(positive+negative)
    assert all(order[i] in positive and order[i+1] in negative for i in range(0,len(order),2))
    assert balanced_training_order(positive,negative,2,42,0,4)==order[4:]
    assert order!=balanced_training_order(positive,negative,2,42,1)


def test_anchor_preservation_never_supervises_unknown_pixels():
    p=torch.ones(1,1,6,6,requires_grad=True);anchor=torch.zeros_like(p,requires_grad=True)
    target=torch.zeros_like(p);target.data[0,0,1,1]=.8
    mask=torch.zeros_like(p);mask.data[0,0,1:3,1:3]=1
    anchor_consistency_loss(p,anchor,target,mask).backward()
    assert torch.all(p.grad[mask==0]==0)
    assert torch.all(p.grad[mask>0]>0) and anchor.grad is None


def test_recovery_keeps_current_data_position_and_lowers_actual_lr():
    accepted={'model':{'w':torch.tensor(1.)},'optimizer':{'param_groups':[{'lr':1e-6}],'state':{}},'scaler':{'scale':32},'step':400}
    current={'model':{'w':torch.tensor(2.)},'optimizer':{'param_groups':[{'lr':5e-7}],'state':{}},'scaler':{'scale':16},'step':1600,'epoch':0,'next_batch':1600,'rng_cpu':torch.tensor([7])}
    r=restore_accepted_training(current,accepted)
    assert r['model']['w'].item()==1 and r['optimizer']['param_groups'][0]['lr']==2.5e-7
    assert r['step']==1600 and r['next_batch']==1600 and torch.equal(r['rng_cpu'],current['rng_cpu'])
    assert accepted['optimizer']['param_groups'][0]['lr']==1e-6
    assert r['restored_model_from_step']==400


def test_camera_balancing_covers_each_camera_and_each_sample():
    from zenith.train import domain_balanced_order
    pp={'old':[0,2,4,6],'new':[8]};nn={'old':[1,3,5],'new':[7]}
    order=domain_balanced_order(pp,nn,2,42,0)
    assert set(order)=={0,1,2,3,4,5,6,7,8}
    assert len(order[::2])==8 and sum(v==8 for v in order[::2])==4
    assert domain_balanced_order(pp,nn,2,42,0,6)==order[6:]


def test_old_camera_cannot_regress_behind_new_camera_gain():
    from zenith.autotrain import validation_regressed
    reference={'matched':1500,'background_fp':0,'per_image':{'old':{'matched':650,'background_fp':0},'new':{'matched':850,'background_fp':0}}}
    candidate={'matched_stars':1549,'images':[{'image':'old','matched_stars':649,'verified_background_false_positives':0},{'image':'new','matched_stars':900,'verified_background_false_positives':0}]}
    assert validation_regressed(candidate,reference)
    candidate['images'][0]['matched_stars']=650;candidate['matched_stars']=1550
    assert not validation_regressed(candidate,reference)


def test_positive_retention_does_not_invent_negatives_or_freeze_improvement():
    from zenith.model import known_positive_retention_loss
    p=torch.zeros(1,1,6,6,requires_grad=True);reference=torch.ones_like(p)*3
    y=torch.zeros_like(p);y.data[0,0,1,1]=.9;m=torch.ones_like(p)
    known_positive_retention_loss(p,reference,y,m).backward()
    assert p.grad[0,0,1,1]<0 and torch.count_nonzero(p.grad)==1
    improved=torch.full_like(p,4,requires_grad=True)
    loss=known_positive_retention_loss(improved,reference,y,m);loss.backward()
    assert loss.item()==0 and torch.count_nonzero(improved.grad)==0
    assert known_positive_retention_loss(p.half(),reference.half(),y,torch.zeros_like(m)).item()==0


def test_candidate_lr_ignores_partial_checks_and_preserves_optimizer():
    from zenith.autotrain import schedule_candidate_lr
    c={'model':{'w':torch.tensor(7.)},'optimizer':{'param_groups':[{'lr':1e-5}],'state':{'momentum':3}}}
    for _ in range(185):
        assert not schedule_candidate_lr(c,2,False)
    assert c['optimizer']['param_groups'][0]['lr']==1e-5
    assert not schedule_candidate_lr(c,1,True)
    assert schedule_candidate_lr(c,2,True)
    assert c['optimizer']['param_groups'][0]['lr']==5e-6
    assert c['model']['w'].item()==7 and c['optimizer']['state']['momentum']==3
