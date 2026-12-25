import argparse,json,os,random,subprocess,time,shutil,hashlib,sys
from pathlib import Path
import numpy as np
import torch
from torch.utils.data import DataLoader
from .model import StarNet,masked_loss,balanced_hard_loss,centered_heatmap_loss,anchor_consistency_loss,known_positive_retention_loss
from .dataset import SparseTiles
from .model import known_star_peak_retention_loss
from .model import reference_star_floor_loss

def atomic_save(obj,path):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.partial');torch.save(obj,tmp);os.replace(tmp,p)

def gpu_stats():
    try:
        r=subprocess.run(['nvidia-smi','--query-gpu=utilization.gpu,memory.used,temperature.gpu,power.draw','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5)
        return r.stdout.strip()
    except Exception:return 'unavailable'


def request_validation(step,epoch,next_batch,epoch_finished,input_stream=None,output_stream=None):
    """Pause at an optimizer boundary; controller evaluates the durable snapshot.

    EOF means the controller died: the caller keeps its saved checkpoint and exits.
    No tensors, sampler state, caches or RNG are recreated for a normal response.
    """
    inp=sys.stdin if input_stream is None else input_stream
    out=sys.stdout if output_stream is None else output_stream
    out.write(json.dumps({'event':'validation_ready','step':step,'epoch':epoch,
        'next_batch':next_batch,'epoch_finished':epoch_finished,'trainer_pid':os.getpid()})+'\n');out.flush()
    line=inp.readline()
    if not line:raise RuntimeError('Validation controller disconnected; checkpoint saved')
    response=json.loads(line)
    if response.get('step')!=step or response.get('action') not in {'continue','stop','reload'}:
        raise ValueError('Invalid validation-controller response')
    if 'lr' in response and (not np.isfinite(response['lr']) or response['lr']<=0):
        raise ValueError('Invalid learning rate from controller')
    return response

def training_fingerprint(index):
    index=Path(index).resolve();fingerprint=hashlib.sha256(index.read_bytes())
    for entry in json.loads(index.read_text(encoding='utf-8')):
        if entry['split']=='train':fingerprint.update((index.parent/entry['annotation']).read_bytes())
    return fingerprint.hexdigest()

def training_order(length,seed,epoch,start_index=0,shuffle=True):
    """Independent sampler RNG; resuming never reads skipped augmented crops."""
    generator=torch.Generator().manual_seed(seed+epoch)
    order=torch.randperm(length,generator=generator).tolist() if shuffle else list(range(length))
    return order[start_index:]


def global_and_hard_order(length,hard,batch,seed,epoch,start_index=0,fragile=()):
    """Keep every global tile, inserting one hard batch per two global batches."""
    if not hard:raise ValueError('No explicitly reviewed hard-negative replay tiles')
    generator=torch.Generator().manual_seed(seed+epoch+100000)
    order=training_order(length,seed,epoch,shuffle=True);out=[];queue=[];fragile_queue=[]
    for start in range(0,len(order),2*batch):
        chunk=order[start:start+2*batch];out.extend(chunk)
        while len(out)%batch:out.append(chunk[-1])
        while len(queue)<batch:
            queue.extend(hard[i] for i in torch.randperm(len(hard),generator=generator).tolist())
        if fragile:
            if batch!=2:raise ValueError('Fragile-star replay requires batch=2')
            if not fragile_queue:fragile_queue=[fragile[i] for i in torch.randperm(len(fragile),generator=generator).tolist()]
            out.extend([queue.pop(0),fragile_queue.pop(0)])
        else:out.extend(queue[:batch]);queue=queue[batch:]
    return out[start_index:]

def balanced_training_order(positive,negative,batch,seed,epoch,start_index=0):
    if batch<2 or not positive or not negative:raise ValueError('Balanced batches require >=2 tiles and both supervised classes')
    generator=torch.Generator().manual_seed(seed+epoch)
    np_=batch//2;nn=batch-np_
    batches=max((len(positive)+np_-1)//np_,(len(negative)+nn-1)//nn)
    def draw(pool,count):
        values=[]
        while len(values)<count:
            values.extend(pool[i] for i in torch.randperm(len(pool),generator=generator).tolist())
        return values[:count]
    pp=draw(positive,batches*np_);neg=draw(negative,batches*nn)
    order=[j for i in range(batches) for j in pp[i*np_:(i+1)*np_]+neg[i*nn:(i+1)*nn]]
    return order[start_index:]

def domain_balanced_order(positive_groups,negative_groups,batch,seed,epoch,start_index=0):
    """Equal camera-location exposure while covering both supervised pools."""
    if batch!=2:raise ValueError('Camera-balanced training currently requires batch=2')
    pg=[positive_groups[k] for k in sorted(positive_groups)];ng=[negative_groups[k] for k in sorted(negative_groups)]
    if not pg or not ng:raise ValueError('Both supervised classes required')
    n=max(max(map(len,pg))*len(pg),max(map(len,ng))*len(ng))
    generator=torch.Generator().manual_seed(seed+epoch)
    def draw(groups):
        queues=[[] for _ in groups];positions=[0]*len(groups);result=[]
        for i in range(n):
            j=i%len(groups)
            if positions[j]>=len(queues[j]):
                queues[j]=[groups[j][v] for v in torch.randperm(len(groups[j]),generator=generator).tolist()];positions[j]=0
            result.append(queues[j][positions[j]]);positions[j]+=1
        return result
    pp,nn=draw(pg),draw(ng)
    return [v for pair in zip(pp,nn) for v in pair][start_index:]

def main():
    p=argparse.ArgumentParser();p.add_argument('--index',default='annotations/index.json');p.add_argument('--output',default='runs/prototype');p.add_argument('--epochs',type=int,default=2);p.add_argument('--max-steps',type=int,default=0);p.add_argument('--batch',type=int,default=2);p.add_argument('--tile',type=int,default=512);p.add_argument('--workers',type=int,default=0);p.add_argument('--lr',type=float,default=.001);p.add_argument('--resume');p.add_argument('--seed',type=int,default=20261222);p.add_argument('--stop-file')
    p.add_argument('--balanced-loss',action='store_true');p.add_argument('--augment',action='store_true');p.add_argument('--init-weights');p.add_argument('--centered',action='store_true');p.add_argument('--center-sigma',type=float,default=1.2);p.add_argument('--shuffle-tiles',action='store_true');p.add_argument('--balanced-batches',action='store_true');p.add_argument('--anchor-weights');p.add_argument('--anchor-strength',type=float,default=1.);p.add_argument('--anchor-old-only',action='store_true');p.add_argument('--domain-balanced',action='store_true');p.add_argument('--retain-known-positives',action='store_true')
    p.add_argument('--spatial-only',action='store_true');p.add_argument('--persistent-validation',type=int,default=-1);p.add_argument('--retain-local-peaks',action='store_true');p.add_argument('--head-only',action='store_true');p.add_argument('--decoder-head-only',action='store_true');p.add_argument('--hard-negative-replay',action='store_true');p.add_argument('--reference-star-floor',action='store_true');a=p.parse_args()
    if a.center_sigma<=0:raise ValueError('center-sigma must be positive')
    if not torch.cuda.is_available():raise RuntimeError('CUDA required; refusing silent CPU fallback')
    if shutil.disk_usage('.').free<2*1024**3:raise RuntimeError('Less than 2 GiB free')
    torch.manual_seed(a.seed);np.random.seed(a.seed);random.seed(a.seed);torch.set_num_threads(6)
    torch.backends.cudnn.benchmark=True
    ds=SparseTiles(a.index,size=a.tile,augment=a.augment,centered=a.centered,center_sigma=a.center_sigma,return_anchor_mask=a.anchor_old_only,photometric=not a.spatial_only)
    batches=(len(ds)+a.batch-1)//a.batch
    if a.balanced_batches:batches=len(balanced_training_order(ds.positive_indices,ds.negative_indices,a.batch,a.seed,0))//a.batch
    if a.domain_balanced:batches=len(domain_balanced_order(ds.positive_groups,ds.negative_groups,a.batch,a.seed,0))//a.batch
    if a.hard_negative_replay:batches=len(global_and_hard_order(len(ds),ds.hard_negative_indices,a.batch,a.seed,0,fragile=ds.fragile_positive_indices))//a.batch
    recipe={'centered':a.centered,'shuffle_tiles':a.shuffle_tiles,'balanced_loss':a.balanced_loss,'augment':a.augment,'batch':a.batch,'tile':a.tile,'seed':a.seed,'lr':a.lr}
    if a.centered:recipe['center_sigma']=a.center_sigma
    if a.spatial_only:recipe['spatial_only']=True
    if a.retain_local_peaks:recipe['retain_local_peaks']=True
    if a.head_only:recipe['head_only']=True
    if a.decoder_head_only:recipe['decoder_head_only']=True
    if a.hard_negative_replay:recipe['hard_negative_replay']=True
    if a.reference_star_floor:recipe['reference_star_floor']=True
    if a.hard_negative_replay and ds.fragile_positive_indices:recipe['fragile_star_replay']=True
    if a.balanced_batches:recipe['balanced_batches']=True
    if a.domain_balanced:recipe['domain_balanced']=True
    if a.anchor_old_only:recipe['anchor_old_only']=True
    if a.retain_known_positives:recipe['retain_known_positives']=True
    if a.anchor_weights:
        recipe.update(anchor_sha256=hashlib.sha256(Path(a.anchor_weights).read_bytes()).hexdigest(),anchor_strength=a.anchor_strength)
    fingerprint=training_fingerprint(a.index)
    model=StarNet().cuda()
    if a.head_only:model.requires_grad_(False);model.head.requires_grad_(True)
    if a.decoder_head_only:model.requires_grad_(False);model.e.requires_grad_(True);model.head.requires_grad_(True)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=a.lr);scaler=torch.amp.GradScaler('cuda')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True);epoch=0;step=0;next_batch=0
    if a.init_weights:
        model.load_state_dict(torch.load(a.init_weights,map_location='cpu',weights_only=True)['model'])
    anchor=None
    if a.anchor_weights:
        anchor=StarNet().cuda();anchor.load_state_dict(torch.load(a.anchor_weights,map_location='cpu',weights_only=True)['model']);anchor.eval();anchor.requires_grad_(False)
    if a.resume:
        c=torch.load(a.resume,map_location='cpu',weights_only=True)
        if c.get('data_fingerprint')!=fingerprint:raise ValueError('Annotations/index changed; refusing inconsistent resume')
        if c.get('recipe') is not None and c['recipe']!=recipe:raise ValueError('Training recipe changed; use --init-weights for a fresh optimizer')
        if c.get('recipe') is None and (a.centered or a.shuffle_tiles):raise ValueError('Legacy checkpoint cannot resume with a changed target/sampler; use --init-weights')
        model.load_state_dict(c['model']);opt.load_state_dict(c['optimizer']);scaler.load_state_dict(c['scaler']);epoch=c['epoch'];step=c['step'];next_batch=c['next_batch'];torch.set_rng_state(c['rng_cpu']);torch.cuda.set_rng_state(c['rng_cuda'])
    config=vars(a)|{'torch':torch.__version__,'cuda_runtime':torch.version.cuda,'gpu':torch.cuda.get_device_name(),'images':ds.images,'tiles':len(ds),'parameters':sum(p.numel() for p in model.parameters()),'status':'prototype_sparse_catalog_labels','all_unreviewed_pixels_ignored':True,'data_fingerprint':fingerprint}
    config['trainable_parameters']=sum(p.numel() for p in model.parameters() if p.requires_grad)
    (out/'config.json').write_text(json.dumps(config,indent=2),encoding='utf-8');print(json.dumps(config),flush=True)
    def checkpoint(e,b):
        return {'model':model.state_dict(),'optimizer':opt.state_dict(),'scaler':scaler.state_dict(),'epoch':e,'step':step,'next_batch':b,'rng_cpu':torch.get_rng_state(),'rng_cuda':torch.cuda.get_rng_state(),'status':'prototype','training_images':ds.images,'annotation_index':str(Path(a.index).resolve()),'architecture':'StarNet-v1','data_fingerprint':fingerprint,'recipe':recipe}
    def validate(e,b,finished):
        atomic_save(checkpoint(e,b),out/'last.pt')
        response=request_validation(step,e,b,finished)
        if response['action']=='reload':
            restored=torch.load(out/'last.pt',map_location='cpu',weights_only=True)
            model.load_state_dict(restored['model']);opt.load_state_dict(restored['optimizer']);scaler.load_state_dict(restored['scaler'])
        if 'lr' in response:
            for group in opt.param_groups:group['lr']=response['lr']
        return response['action']=='stop'
    if not a.resume:atomic_save(checkpoint(0,0),out/'initialization.pt')
    start=time.perf_counter();model.train();torch.cuda.reset_peak_memory_stats();last_epoch=epoch
    try:
        with (out/'metrics.jsonl').open('a',encoding='utf-8',buffering=1) as log:
            for e in range(epoch,a.epochs):
                last_epoch=e
                first_batch=next_batch if e==epoch else 0
                generator=torch.Generator().manual_seed(a.seed+e)
                order=(balanced_training_order(ds.positive_indices,ds.negative_indices,a.batch,a.seed,e,first_batch*a.batch)
                       if a.balanced_batches else training_order(len(ds),a.seed,e,first_batch*a.batch,a.shuffle_tiles))
                if a.domain_balanced:order=domain_balanced_order(ds.positive_groups,ds.negative_groups,a.batch,a.seed,e,first_batch*a.batch)
                if a.hard_negative_replay:order=global_and_hard_order(len(ds),ds.hard_negative_indices,a.batch,a.seed,e,first_batch*a.batch,fragile=ds.fragile_positive_indices)
                # Resume directly at the remaining sample: skipped crops must not
                # consume augmentation RNG. Loader seeding uses a separate RNG.
                dl=DataLoader(ds,batch_size=a.batch,sampler=order,num_workers=a.workers,pin_memory=True,generator=generator)
                for local_bi,batch_data in enumerate(dl):
                    x,y,m=batch_data[:3];am=batch_data[3] if len(batch_data)>3 else m
                    bi=first_batch+local_bi
                    next_batch=bi
                    t=time.perf_counter();x=x.cuda(non_blocking=True);y=y.cuda(non_blocking=True);m=m.cuda(non_blocking=True)
                    am=am.cuda(non_blocking=True)
                    opt.zero_grad(set_to_none=True)
                    with torch.autocast('cuda',dtype=torch.float16):
                        anchor_logits=None
                        if anchor is not None and (a.retain_known_positives or a.retain_local_peaks or am.any()):
                            with torch.no_grad():anchor_logits=anchor(x)
                        pred=model(x);supervised_loss=(centered_heatmap_loss if a.centered else balanced_hard_loss if a.balanced_loss else masked_loss)(pred,y,m)
                        preservation=anchor_consistency_loss(pred,anchor_logits,y,am) if anchor_logits is not None else supervised_loss*0
                        if a.retain_known_positives and anchor_logits is not None:
                            preservation=preservation+known_positive_retention_loss(pred,anchor_logits,y,m)
                        if a.retain_local_peaks and anchor_logits is not None:
                            preservation=preservation+4*known_star_peak_retention_loss(pred,anchor_logits,y,m)
                        if a.reference_star_floor and anchor_logits is not None:
                            preservation=preservation+reference_star_floor_loss(pred,anchor_logits,am)
                        loss=supervised_loss+a.anchor_strength*preservation
                    if not torch.isfinite(loss):raise RuntimeError('Nonfinite loss')
                    scaler.scale(loss).backward();scaler.unscale_(opt);torch.nn.utils.clip_grad_norm_(model.parameters(),1.);scaler.step(opt);scaler.update();torch.cuda.synchronize();step+=1
                    next_batch=bi+1
                    row={'epoch':e+1,'batch':bi+1,'batches':batches,'step':step,'loss':float(loss.detach()),'supervised_pixels':int(m.sum()),'batch_seconds':time.perf_counter()-t,'elapsed_s':time.perf_counter()-start,'peak_vram_mb':torch.cuda.max_memory_allocated()/1024**2,'gpu':gpu_stats() if step%10==0 or step==1 else None}
                    row['trainer_pid']=os.getpid()
                    row.update(supervised_loss=float(supervised_loss.detach()),preservation_loss=float(preservation.detach()),effective_lr=opt.param_groups[0]['lr'])
                    row.update(positive_supervised_pixels=int(((y>0)&(m>0)).sum()),negative_supervised_pixels=int(((y==0)&(m>0)).sum()))
                    log.write(json.dumps(row)+'\n')
                    if step%10==0 or step==1:print(json.dumps(row),flush=True)
                    if step%25==0:atomic_save(checkpoint(e,bi+1),out/'last.pt')
                    if (a.max_steps and step>=a.max_steps) or (a.stop_file and Path(a.stop_file).exists()):
                        atomic_save(checkpoint(e,bi+1),out/'last.pt');return
                    if a.persistent_validation>0 and step%a.persistent_validation==0 and bi+1<batches:
                        if validate(e,bi+1,False):return
                next_batch=0;atomic_save(checkpoint(e+1,0),out/f'epoch_{e+1:03d}.pt');atomic_save(checkpoint(e+1,0),out/'last.pt')
                if a.persistent_validation>=0 and validate(e+1,0,True):return
    except BaseException:
        atomic_save(checkpoint(last_epoch,next_batch),out/'interrupted.pt');raise
    finally:
        (out/'runtime.json').write_text(json.dumps({'seconds':time.perf_counter()-start,'steps':step,'peak_vram_mb':torch.cuda.max_memory_allocated()/1024**2},indent=2))
if __name__=='__main__':main()
