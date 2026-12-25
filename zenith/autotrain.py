"""Unattended, resumable CUDA training with validation and conservative early stopping.

No labels are invented. The test split is never used for model selection.
"""
import argparse
import copy
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
AUTO = ROOT / 'runs/auto'
STATUS = AUTO / 'status.json'
STOP = AUTO / 'STOP_REQUESTED'
FINISHED = {'completed', 'stopped_early'}


class AlreadyRunning(RuntimeError):
    pass


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.partial')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    # Windows readers / cloud sync / AV can briefly deny replacing an open file.
    for attempt in range(60):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if attempt == 59: raise
            time.sleep(.025)


@contextmanager
def single_instance(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        if handle.tell() == 0:
            handle.write(b'0')
            handle.flush()
        handle.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise AlreadyRunning('Training is already running. The window shows current progress.')
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def validation_score(result):
    count = result.get('labelled_stars', 0)
    if not count:
        raise ValueError('No star labels found in the validation set.')
    fp = sum(row['verified_background_false_positives'] for row in result['images'])
    if not 0 <= result['matched_stars'] <= count or fp < 0:
        raise ValueError('Invalid validation results.')
    # Unknown pixels/predictions are deliberately absent from this score.
    return (result['matched_stars'] - fp) / count


def validation_regressed(result, reference):
    fp=sum(r['verified_background_false_positives'] for r in result['images'])
    if result['matched_stars']<reference.get('matched',0) or fp>reference.get('background_fp',float('inf')):return True
    previous=reference.get('per_image',{})
    for row in result['images']:
        old=previous.get(row.get('image'))
        if old and (row['matched_stars']<old['matched'] or row['verified_background_false_positives']>old['background_fp']):return True
    return False


def update_selection(state, result, epoch, min_delta):
    score = validation_score(result)
    improved = state.get('best_score') is None or score > state['best_score'] + min_delta
    previous=state.get('best_validation')
    if improved and previous:
        improved=not validation_regressed(result,previous)
    if improved:
        state.update(best_score=score, best_epoch=epoch, bad_epochs=0)
    else:
        state['bad_epochs'] = state.get('bad_epochs', 0) + 1
    state['validation'] = {
        'epoch': epoch,
        'matched': result['matched_stars'],
        'labels': result['labelled_stars'],
        'recall': result['recall_on_partial_labels'],
        'background_fp': sum(r['verified_background_false_positives'] for r in result['images']),
        'unknown_candidates': sum(r['unreviewed_predictions_ignored'] for r in result['images']),
        'score': score,
        'full_image_precision': None,
        'geographic_accuracy_m': None,
    }
    if all('image' in row and 'matched_stars' in row for row in result['images']):
        state['validation']['per_image']={row['image']:{'matched':row['matched_stars'],'labels':row['labelled_stars'],
            'background_fp':row['verified_background_false_positives']} for row in result['images']}
    if improved:
        state['best_validation'] = dict(state['validation'])
    reviews=[row.get('candidate_review') for row in result['images'] if row.get('candidate_review')]
    if reviews:
        state['candidate_review']={
            'processed':sum(r.get('processed',0) for r in reviews),
            'original_unlabelled':sum(r.get('original_unlabelled_candidates',0) for r in reviews),
            'catalogue_psf_supported':sum(r.get('additional_positional_psf_supported',0) for r in reviews),
            'profile_unsupported':sum(r.get('unlabelled_counts',{}).get('no_point_source_profile_support',0) for r in reviews),
            'records':[r.get('records') for r in reviews if r.get('records')],
        }
    return improved


def record_validation(state, result, epoch, min_delta, epoch_finished):
    """Intermediate checks must not consume patience measured in full epochs."""
    previous_bad_epochs=state.get('bad_epochs',0)
    improved=update_selection(state,result,epoch,min_delta)
    state['bad_checks']=0 if improved else state.get('bad_checks',0)+1
    if not improved and not epoch_finished:
        state['bad_epochs']=previous_bad_epochs
    return improved


def restore_accepted_training(current, accepted, factor=.5, min_lr=1e-8):
    """Restore accepted parameters, keeping the CURRENT data cursor and RNG.

    Reducing LR and retaining the cursor avoids replaying the same rejected
    interval forever. The report of the rejected candidate is kept separately.
    """
    restored=dict(current)
    restored['model']=accepted['model']
    restored['optimizer']=copy.deepcopy(accepted['optimizer'])
    restored['scaler']=copy.deepcopy(accepted['scaler'])
    for group,old in zip(restored['optimizer']['param_groups'],current['optimizer']['param_groups']):
        group['lr']=max(min_lr,min(group['lr'],old['lr']*factor))
    restored['restored_model_from_step']=accepted['step']
    restored['rejected_update_at_step']=current['step']
    return restored


def schedule_candidate_lr(checkpoint, bad_epochs, epoch_finished):
    """Plateau scheduling is measured in complete epochs, never partial checks."""
    if not epoch_finished or bad_epochs<=0 or bad_epochs%2:
        return False
    for group in checkpoint['optimizer']['param_groups']:
        group['lr']=max(1e-7,group['lr']*.5)
    return True


def inspect_data(index):
    from .splits import verify
    from .train import training_fingerprint
    entries = read_json(index)
    if not isinstance(entries, list):
        raise ValueError('annotations/index.json was not found.')
    verify(entries)
    signature = hashlib.sha256()
    train_photos = train_points = val_photos = val_points = negative_pixels = 0
    for entry in entries:
        if entry['split'] not in {'train', 'validation'}:
            continue
        annotation_path = index.parent / entry['annotation']
        blob = annotation_path.read_bytes()
        signature.update(blob)
        annotation = json.loads(blob)
        image = (index.parent / entry['image']).resolve()
        if not image.is_file():
            raise ValueError(f'Original image missing: {image}')
        if entry['split'] == 'train':
            if annotation.get('training_authorized') and annotation.get('stars'):
                train_photos += 1
                train_points += len(annotation['stars'])
        else:
            val_photos += 1
            val_points += len(annotation.get('stars', []))
            negative_pixels += sum((c-a)*(d-b) for a,b,c,d in annotation.get('reviewed_background', []))
    if not train_photos or not val_photos or not val_points or not negative_pixels:
        raise ValueError('Approved training labels, independent validation and reviewed backgrounds are required.')
    fingerprint = training_fingerprint(index)
    signature.update(fingerprint.encode())
    return {
        'data_fingerprint': fingerprint,
        'dataset_signature': signature.hexdigest(),
        'training_photos': train_photos,
        'training_star_labels': train_points,
        'validation_photos': val_photos,
        'validation_star_labels': val_points,
        'validation_background_pixels': negative_pixels,
    }


def export_best(checkpoint, destination, validation, fallback_checkpoint=None):
    import torch
    c = torch.load(checkpoint, map_location='cpu', weights_only=True)
    keys = ['model', 'architecture', 'status', 'epoch', 'step', 'training_images', 'data_fingerprint', 'recipe', 'annotation_index', 'inference', 'fallback_model', 'fallback_source_sha256']
    bundle = {key: c[key] for key in keys if key in c}
    if fallback_checkpoint is not None:
        frozen=torch.load(fallback_checkpoint,map_location='cpu',weights_only=True)
        bundle.update(fallback_model=frozen['model'],inference={'raw_expert_only':True},
            fallback_source_sha256=hashlib.sha256(Path(fallback_checkpoint).read_bytes()).hexdigest())
    bundle.update(status='prototype', threshold=.5, validation=validation,
                  limitations='Sparse labels; full-image precision and geographical accuracy unestablished')
    destination.parent.mkdir(exist_ok=True, parents=True)
    temp = destination.with_suffix('.partial')
    torch.save(bundle, temp)
    os.replace(temp, destination)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--max-epochs', type=int, default=60)
    parser.add_argument('--patience', type=int, default=2)
    parser.add_argument('--min-delta', type=float, default=0.)
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--continue-training', action='store_true')
    parser.add_argument('--stop', action='store_true')
    parser.add_argument('--no-early-stop', action='store_true')
    parser.add_argument('--early-stop', action='store_false', dest='no_early_stop')
    parser.set_defaults(no_early_stop=True)
    parser.add_argument('--index', default='annotations_v6_reviewed/index.json')
    parser.add_argument('--lr', type=float, default=.00001)
    parser.add_argument('--init-weights', default='weights/star_detector_stable_v5.pt')
    parser.add_argument('--legacy-flat', action='store_true')
    parser.add_argument('--center-sigma', type=float, default=1.2)
    parser.add_argument('--validation-steps', type=int, default=400)
    parser.add_argument('--no-stability', action='store_true')
    parser.add_argument('--anchor-strength',type=float,default=.1)
    parser.add_argument('--rollback-on-validation',action='store_true',help='Legacy recovery; off for continuous candidate training')
    args = parser.parse_args(argv)
    if args.stop:
        AUTO.mkdir(parents=True, exist_ok=True)
        STOP.touch()
        print('Pause requested. The current step and weights will be saved.', flush=True)
        return
    if args.max_epochs < 1 or args.patience < 1 or args.min_delta < 0 or args.lr <= 0:
        raise ValueError('Invalid training parameters.')
    os.chdir(ROOT)
    AUTO.mkdir(parents=True, exist_ok=True)
    with single_instance(AUTO / 'controller.lock'):
        import torch
        index = (ROOT / args.index).resolve()
        data = inspect_data(index)
        anchor_path=(ROOT/args.init_weights).resolve()
        recipe = {'version':'multicam-v7-raw-expert','centered':not args.legacy_flat,'shuffle_tiles':not args.legacy_flat,
                  'center_sigma':args.center_sigma,'lr':args.lr,'validation_steps':args.validation_steps,
                  'stability':not args.no_stability,'anchor_strength':args.anchor_strength,
                  'anchor_sha256':hashlib.sha256(anchor_path.read_bytes()).hexdigest(),'domain_balanced':True,'anchor_old_only':True,'retain_known_positives':False,
                  'spatial_only':True,'rollback_on_validation':args.rollback_on_validation,'raw_expert_only':True}
        data['dataset_signature']=hashlib.sha256((data['dataset_signature']+json.dumps(recipe,sort_keys=True)).encode()).hexdigest()
        data['recipe']=recipe
        if not torch.cuda.is_available():
            raise RuntimeError('CUDA is unavailable. Check your .venv environment.')
        if shutil.disk_usage(ROOT).free < 2 * 1024**3:
            raise RuntimeError('At least 2 GiB free disk space is required.')
        data['gpu_name'] = torch.cuda.get_device_name(0)
        data['gpu_total_mib'] = torch.cuda.get_device_properties(0).total_memory / 1024**2
        if args.check_only:
            print(json.dumps(data, ensure_ascii=False, indent=2), flush=True)
            return
        state_file = AUTO / 'state.json'
        state = read_json(state_file, {})
        if state.get('dataset_signature') != data['dataset_signature']:
            session = AUTO / 'sessions' / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
            session.mkdir(parents=True)
            state = data | {
                'session': str(session), 'stage': 'preflight', 'message': 'Checking data and CUDA',
                'best_score': None, 'best_epoch': None, 'bad_epochs': 0,
                'last_validated_epoch': 0, 'last_validated_step': 0, 'elapsed_s': 0, 'retries': 0,
            }
        session = Path(state['session'])
        train_dir = session / 'training'
        train_dir.mkdir(parents=True, exist_ok=True)
        best_path = ROOT / 'weights/star_detector_auto.pt'
        if state.get('stage') in FINISHED and not args.continue_training:
            atomic_json(STATUS, state)
            print('Training has already completed. Best weights: ' + str(best_path), flush=True)
            return
        if args.continue_training:
            state['bad_epochs'] = 0
        STOP.unlink(missing_ok=True)
        state.update(max_epochs=args.max_epochs, patience=args.patience, early_stopping=not args.no_early_stop, controller_pid=os.getpid())
        offset = state.get('elapsed_s', 0)
        started = time.monotonic()

        def persist(stage=None, message=None, **extra):
            if stage is not None: state['stage'] = stage
            if message is not None: state['message'] = message
            state.update(extra)
            state['elapsed_s'] = offset + time.monotonic() - started
            state['updated_utc'] = datetime.now(timezone.utc).isoformat()
            state['free_disk_gib'] = shutil.disk_usage(ROOT).free / 1024**3
            atomic_json(state_file, state)
            try:
                atomic_json(STATUS, state)
            except PermissionError:
                # The durable checkpoint/state are authoritative; a display-file
                # sharing violation must not kill the trainer.
                print('Window status file is temporarily busy; training continues and the screen will refresh.', flush=True)

        def run_child(command, stage):
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            env = dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1')
            child = subprocess.Popen([sys.executable, '-u'] + command, cwd=ROOT, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                errors='replace', bufsize=1, creationflags=flags)
            persist(stage=stage, child_pid=child.pid)
            try:
                with (session / 'console.log').open('a', encoding='utf-8', buffering=1) as log:
                    for line in child.stdout:
                        log.write(line)
                        try: row = json.loads(line)
                        except ValueError:
                            print(line.rstrip(), flush=True)
                            continue
                        if row.get('event')=='validation_ready':
                            command_result=handle_validation(torch.load(train_dir/'last.pt',map_location='cpu',weights_only=True),row['epoch_finished'])
                            child.stdin.write(json.dumps(command_result)+'\n');child.stdin.flush()
                            persist(stage='training', child_pid=child.pid,trainer_pid=row['trainer_pid'],
                                persistent_worker=True,validation_resume_step=row['step'])
                        if 'loss' in row:
                            persist(stage='training', epoch=row['epoch'], batch=row['batch'],
                                batches=row['batches'], step=row['step'], loss=row['loss'],
                                peak_vram_mib=row['peak_vram_mb'], gpu=row.get('gpu'),
                                batch_seconds=row['batch_seconds'],effective_lr=row.get('effective_lr'),
                                preservation_loss=row.get('preservation_loss'),trainer_pid=row.get('trainer_pid'))
                            print(f"Epoch {row['epoch']}/{args.max_epochs}, "
                                  f"step {row['batch']}/{row['batches']}, loss={row['loss']:.6g}", flush=True)
                    code = child.wait()
            except BaseException:
                STOP.touch()
                try: child.wait(timeout=15)
                except subprocess.TimeoutExpired: child.terminate(); child.wait()
                raise
            finally:
                if child.stdout: child.stdout.close()
                if child.stdin: child.stdin.close()
            if code:
                raise RuntimeError(f'Stage {stage} exited with code {code}; see {session / "console.log"}')

        def evaluate(checkpoint, name):
            dest = session / (name + '.json')
            if Path(checkpoint).resolve()!=anchor_path:
                candidate=session/'candidate_for_validation.pt'
                export_best(checkpoint,candidate,{},fallback_checkpoint=anchor_path)
                checkpoint=candidate
            persist(stage='validation', message='Validating on independent captures; test data are not used')
            run_child(['-m', 'zenith.evaluate', '--index', str(index), '--split', 'validation',
                '--weights', str(checkpoint), '--allow-prototype', '--review-candidates', '--output', str(dest)], 'validation')
            return read_json(dest)

        def handle_validation(c, epoch_finished):
            completed=int(c.get("epoch",0))
            current_step=int(c.get("step",0))
            if shutil.disk_usage(ROOT).free<2*1024**3:
                STOP.touch()
                persist(stage='paused',message='Less than 2 GiB free disk space; checkpoint saved.')
                return {'step':current_step,'action':'stop'}
            result = evaluate(checkpoint, f'validation_epoch_{completed:03d}_step_{current_step:07d}')
            improved = record_validation(state, result, completed, args.min_delta, epoch_finished)
            if improved:
                state.update(best_origin='current_training', best_step=int(c.get('step', 0)))
                export_best(checkpoint, best_path, state['validation'],fallback_checkpoint=anchor_path)
                shutil.copyfile(best_path, session / 'best.pt')
                shutil.copyfile(checkpoint, session / 'best_checkpoint.pt')
            accepted_metrics=state.get('best_validation',{})
            regressed=validation_regressed(result,accepted_metrics)
            accepted_path=session/'accepted_checkpoint.pt'
            if not regressed:
                shutil.copyfile(checkpoint,accepted_path)
                state['accepted_validation']=dict(state['validation'])
                state['last_update_accepted']=True
            elif not args.no_stability and args.rollback_on_validation:
                if not accepted_path.exists():
                    initialization=train_dir/'initialization.pt'
                    if not initialization.exists():raise RuntimeError('No accepted optimizer checkpoint for safe recovery')
                    shutil.copyfile(initialization,accepted_path)
                    state['accepted_validation']=dict(state['best_validation'])
                accepted=torch.load(accepted_path,map_location='cpu',weights_only=True)
                restored=restore_accepted_training(c,accepted)
                shutil.copyfile(checkpoint,session/'last_rejected_checkpoint.pt')
                from .train import atomic_save
                atomic_save(restored,checkpoint)
                state['last_update_accepted']=False
                state['recovery_count']=state.get('recovery_count',0)+1
                state['effective_lr']=restored['optimizer']['param_groups'][0]['lr']
                print(f"Rejected degradation at step {current_step}; accepted weights restored, lr={state['effective_lr']:.3g}",flush=True)
            else:
                state['last_update_accepted']=False
                print(f"Candidate at step {current_step} does not replace best weights; candidate training continues without rollback.",flush=True)
            # Selection protects deployed weights; it must not reset the
            # learning trajectory every time a partial check fluctuates.
            if not improved and not args.rollback_on_validation and schedule_candidate_lr(c,state.get('bad_epochs',0),epoch_finished):
                from .train import atomic_save
                atomic_save(c,checkpoint)
                state['effective_lr']=c['optimizer']['param_groups'][0]['lr']
            state['last_validated_step'] = current_step
            if epoch_finished:state['last_validated_epoch'] = completed
            persist(message='Best weights updated' if improved else 'No confirmed validation improvement')
            print(f"Validated step {current_step} (completed epochs: {completed}): labelled-star recall {state['validation']['recall']:.2%}, "
                  f"false positives in reviewed background {state['validation']['background_fp']}", flush=True)
            stop = STOP.exists() or (not args.no_early_stop and state["bad_epochs"]>=args.patience) or (epoch_finished and completed>=args.max_epochs)
            action="reload" if regressed and args.rollback_on_validation and not args.no_stability else "continue"
            lr=state["effective_lr"] if action=="reload" else c["optimizer"]["param_groups"][0]["lr"]
            return {"step":current_step,"action":"stop" if stop else action,"lr":lr}

        try:
            persist(message='Preparing automatic training')
            print(f"Labeled training photos: {data['training_photos']}; "
                  f"star labels: {data['training_star_labels']}; GPU: {data['gpu_name']}", flush=True)
            checkpoint = train_dir / 'last.pt'
            if not checkpoint.exists():
                seed = ROOT / 'runs/fix_v7/last.pt'
                if seed.exists():
                    c = torch.load(seed, map_location='cpu', weights_only=True)
                    if c.get('data_fingerprint') == data['data_fingerprint'] and c.get('recipe',{}).get('centered') == (not args.legacy_flat) and c.get('recipe',{}).get('center_sigma') == args.center_sigma and c.get('recipe',{}).get('lr') == args.lr:
                        shutil.copyfile(seed, checkpoint)
                        initial_seed=seed.parent/'initialization.pt'
                        if initial_seed.exists():shutil.copyfile(initial_seed,train_dir/'initialization.pt')
            if state['best_score'] is None:
                baseline = (ROOT / args.init_weights).resolve()
                if baseline.exists():
                    c = torch.load(baseline, map_location='cpu', weights_only=True)
                    if c.get('model') is not None:
                        result = evaluate(baseline, 'validation_baseline')
                        update_selection(state, result, int(c.get('epoch', 0)), args.min_delta)
                        state.update(best_origin='initial_weights', best_step=int(c.get('step', 0)))
                        export_best(baseline, best_path, state['validation'])
                        shutil.copyfile(best_path, session / 'best.pt')
                        persist(message='Initial best model saved; starting epoch comparisons')
            while True:
                if STOP.exists():
                    persist(stage='paused', message='Paused. Open the training launcher again to resume.', child_pid=None)
                    return
                c = torch.load(checkpoint, map_location='cpu', weights_only=True) if checkpoint.exists() else {}
                completed = int(c.get('epoch', 0))
                current_step=int(c.get('step',0))
                epoch_finished=completed > state['last_validated_epoch'] and int(c.get('next_batch',0))==0
                last_step=state.get('last_validated_step',0)
                interval_finished=args.validation_steps>0 and current_step >= (last_step//args.validation_steps+1)*args.validation_steps
                if checkpoint.exists() and (epoch_finished or interval_finished):
                    handle_validation(c,epoch_finished)
                if not args.no_early_stop and state['bad_epochs'] >= args.patience:
                    persist(stage='stopped_early', message='Training stopped: no improvement. Best weights saved.', child_pid=None)
                    return
                if completed >= args.max_epochs and int(c.get('next_batch', 0)) == 0:
                    persist(stage='completed', message='Epoch budget exhausted. Best weights saved.', child_pid=None)
                    return
                if shutil.disk_usage(ROOT).free < 2 * 1024**3:
                    raise RuntimeError('Less than 2 GiB disk space remains; training paused.')
                command = ['-m', 'zenith.train', '--index', str(index), '--output', str(train_dir),
                    '--epochs', str(args.max_epochs), '--batch', '2', '--tile', '512',
                    '--lr', str(args.lr), '--augment', '--stop-file', str(STOP)]
                if checkpoint.exists(): command += ['--resume', str(checkpoint)]
                else: command += ['--init-weights', str((ROOT / args.init_weights).resolve())]
                if not args.legacy_flat:command += ['--centered','--center-sigma',str(args.center_sigma),'--shuffle-tiles']
                else:command+=['--balanced-loss']
                if not args.no_stability:command += ['--balanced-batches','--anchor-weights',str(anchor_path),'--anchor-strength',str(args.anchor_strength)]
                command+=['--domain-balanced','--anchor-old-only','--spatial-only']
                command += ['--persistent-validation',str(args.validation_steps)]
                message=(f'Training for up to {args.max_epochs} epochs; early stopping is off. Best weights are saved separately.'
                         if args.no_early_stop else 'Training with CUDA; early stopping considers only full epochs without improvement.')
                if state.get('last_update_accepted') is False and args.rollback_on_validation:
                    accepted_metrics=state.get('accepted_validation',{})
                    message+=f" Last candidate rejected; restored accepted model {accepted_metrics.get('matched','—')}/{accepted_metrics.get('labels','—')}, lr={state.get('effective_lr',args.lr):.3g}."
                elif state.get('last_update_accepted') is False:
                    message+=' Candidate training continues without rollback; best working weights remain protected.'
                persist(stage='training', message=message, epoch=completed+1)
                try:
                    run_child(command, 'training')
                    state['retries'] = 0
                except RuntimeError:
                    state['retries'] += 1
                    if state['retries'] > 2: raise
                    persist(stage='recovering', message='Recovering from the latest checkpoint after failure')
                    time.sleep(2)
        except KeyboardInterrupt:
            STOP.touch()
            persist(stage='paused', message='Training interrupted. Checkpoint saved; resuming is possible.', child_pid=None)
        except Exception as error:
            persist(stage='failed', message=str(error), child_pid=None)
            raise


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    try:
        main()
    except AlreadyRunning as error:
        print(str(error), flush=True)
