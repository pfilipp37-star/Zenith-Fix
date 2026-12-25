"""Local Windows progress window for the unattended training controller."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk

ROOT = Path(__file__).resolve().parent
AUTO = ROOT / 'runs/auto'
STATUS = AUTO / 'status.json'
STOP = AUTO / 'STOP_REQUESTED'
ACTIVE = {'preflight', 'training', 'validation', 'recovering'}


def controller_alive(state):
    pid=state.get('controller_pid')
    if not pid:return False
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        kernel.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        kernel.OpenProcess.restype=wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=kernel.OpenProcess(0x1000,False,int(pid))
        if not handle:return ctypes.get_last_error()==5
        try:
            code=wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle,ctypes.byref(code))) and code.value==259
        finally:kernel.CloseHandle(handle)
    try:os.kill(int(pid),0);return True
    except ProcessLookupError:return False
    except PermissionError:return True


def load_status():
    try:
        return json.loads(STATUS.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def duration(seconds):
    seconds = max(0, int(seconds))
    return f'{seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d}'


class TrainingWindow:
    def __init__(self, root, autostart=True):
        self.root = root
        self.process = None
        self.log_handle = None
        self.losses = []
        self.last_step = None
        self.indeterminate = False
        self.closed = False
        self.root.title('Zenith Fix — Training and validation')
        self.root.geometry('1020x900+40+40')
        if os.name == 'nt':self.root.state('zoomed')
        self.root.minsize(800, 640)
        self.root.configure(bg='#eef2f7')
        style = ttk.Style(root)
        style.theme_use('clam')
        style.configure('TFrame', background='#eef2f7')
        style.configure('TLabel', background='#eef2f7', foreground='#1b283b', font=('Segoe UI', 11))
        style.configure('Title.TLabel', font=('Segoe UI', 20, 'bold'))
        style.configure('Value.TLabel', font=('Segoe UI', 17, 'bold'))
        style.configure('Muted.TLabel', foreground='#52637b', font=('Segoe UI', 10))
        style.configure('TButton', font=('Segoe UI', 11), padding=8)
        style.configure('Blue.Horizontal.TProgressbar', background='#2563eb', troughcolor='#d9e2ef', thickness=18)
        content = ttk.Frame(root, padding=22)
        content.pack(fill='both', expand=True)
        ttk.Label(content, text='Zenith Fix', style='Title.TLabel').pack(anchor='w')
        self.message = tk.StringVar(value='Preparing training…')
        ttk.Label(content, textvariable=self.message, wraplength=875).pack(anchor='w', pady=(8, 4))
        self.data_label = tk.StringVar(value='Checking data, CUDA and saved progress')
        ttk.Label(content, textvariable=self.data_label, style='Muted.TLabel').pack(anchor='w')
        self.saved_model = tk.StringVar(value='Saved best model: awaiting validation results')
        ttk.Label(content, textvariable=self.saved_model, style='Value.TLabel',wraplength=1200).pack(anchor='w',pady=(10,2))
        settings = {}
        try:settings = json.loads((AUTO / 'settings.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):pass
        controls = ttk.Frame(content)
        controls.pack(fill='x', pady=(10, 0))
        ttk.Label(controls, text='Maximum epochs:').pack(side='left')
        self.max_epochs = tk.IntVar(value=settings.get('max_epochs', 60))
        self.epochs_input = ttk.Spinbox(controls, from_=1, to=1000, width=6, textvariable=self.max_epochs)
        self.epochs_input.pack(side='left', padx=(6, 18))
        self.early_stop = tk.BooleanVar(value=settings.get('early_stopping', False))
        self.early_input = ttk.Checkbutton(controls, text='Stop after two full epochs without improvement', variable=self.early_stop)
        self.early_input.pack(side='left')
        self.progress = ttk.Progressbar(content, style='Blue.Horizontal.TProgressbar', maximum=100)
        self.progress.pack(fill='x', pady=(16, 5))
        self.progress_label = tk.StringVar(value='')
        ttk.Label(content, textvariable=self.progress_label, style='Muted.TLabel').pack(anchor='w')
        cards = ttk.Frame(content)
        cards.pack(fill='x', pady=14)
        self.values = {}
        for i, (key, title) in enumerate([
            ('epoch', 'Epoch'), ('loss', 'Loss'), ('step', 'Epoch steps'),
            ('gpu', 'GPU utilization'), ('vram', 'GPU memory'), ('elapsed', 'Elapsed time')]):
            cell = ttk.Frame(cards, padding=(0, 7, 18, 7))
            cell.grid(row=i//3, column=i%3, sticky='nsew')
            cards.columnconfigure(i%3, weight=1)
            ttk.Label(cell, text=title, style='Muted.TLabel').pack(anchor='w')
            value = tk.StringVar(value='—')
            self.values[key] = value
            ttk.Label(cell, textvariable=value, style='Value.TLabel').pack(anchor='w')
        ttk.Label(content, text='Loss: latest steps (logarithmic scale)', style='Muted.TLabel').pack(anchor='w')
        self.chart = tk.Canvas(content, height=135, bg='white', highlightthickness=1, highlightbackground='#d9e2ef')
        self.chart.pack(fill='x', pady=(6, 12))
        self.chart.bind('<Configure>', lambda _: self.draw_chart())
        self.validation = tk.StringVar(value='Validation will run after each epoch.')
        ttk.Label(content, textvariable=self.validation, wraplength=875).pack(anchor='w')
        self.review_text = tk.StringVar(value='Candidates will be checked against the catalogue and source profile.')
        ttk.Label(content, textvariable=self.review_text, wraplength=875, style='Muted.TLabel').pack(anchor='w',pady=(5,0))
        self.best = tk.StringVar(value='The best model weights will be saved automatically.')
        ttk.Label(content, textvariable=self.best, style='Muted.TLabel').pack(anchor='w', pady=(6, 12))
        buttons = ttk.Frame(content)
        buttons.pack(fill='x')
        self.start_button = ttk.Button(buttons, text='Start / resume', command=self.start)
        self.start_button.pack(side='left')
        self.pause_button = ttk.Button(buttons, text='Pause and save', command=self.pause)
        self.pause_button.pack(side='left', padx=8)
        ttk.Button(buttons, text='Open log', command=self.open_log).pack(side='left')
        ttk.Label(content,
            text='You can minimize this window. Closing pauses training and saves progress.\n'
                 'Labels are provisional; geographic accuracy is not established.',
            style='Muted.TLabel').pack(anchor='w', pady=(14, 0))
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.root.after(200, self.refresh)
        if autostart:
            self.root.after(400, self.start)

    def start(self):
        if self.process is not None and self.process.poll() is None:
            return
        AUTO.mkdir(parents=True, exist_ok=True)
        if self.log_handle:
            self.log_handle.close()
        self.log_handle = (AUTO / 'window.log').open('a', encoding='utf-8', buffering=1)
        flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        env = dict(os.environ, PYTHONUTF8='1', PYTHONUNBUFFERED='1')
        worker_python = str(Path(sys.executable).with_name('python.exe')) if os.name == 'nt' else sys.executable
        try:
            count = int(self.max_epochs.get())
            if not 1 <= count <= 1000:raise ValueError()
        except (ValueError, tk.TclError):
            self.message.set('Enter an epoch count from 1 to 1000.')
            return
        settings = {'max_epochs':count, 'early_stopping':bool(self.early_stop.get())}
        (AUTO / 'settings.json').write_text(json.dumps(settings), encoding='utf-8')
        command = [worker_python, '-u', '-m', 'zenith.autotrain', '--max-epochs', str(count)]
        current = load_status()
        if current.get('stage') in {'completed','stopped_early'}:
            command.append('--continue-training')
        command.append('--early-stop' if settings['early_stopping'] else '--no-early-stop')
        self.process = subprocess.Popen(command,
            cwd=ROOT, env=env, stdout=self.log_handle, stderr=subprocess.STDOUT, creationflags=flags)
        self.message.set('Checking data and saved training state…')
        self.start_button.configure(state='disabled')

    def pause(self):
        AUTO.mkdir(parents=True, exist_ok=True)
        STOP.touch()
        self.message.set('Saving the current training step and pausing…')

    def open_log(self):
        state=load_status()
        path=Path(state['session'])/'console.log' if state.get('session') else AUTO/'window.log'
        if path.exists() and os.name == 'nt':
            os.startfile(path)

    def draw_chart(self):
        chart = self.chart
        chart.delete('all')
        w, h = max(200, chart.winfo_width()), max(80, chart.winfo_height())
        if len(self.losses) < 2:
            chart.create_text(16, 20, anchor='w', text='The chart will appear after the first training steps', fill='#718096')
            return
        values = [math.log10(max(v, 1e-10)) for _, v in self.losses]
        low, high = min(values), max(values)
        if high-low < .1:
            low -= .05
            high += .05
        points = []
        for i, v in enumerate(values):
            points += [65 + i*(w-85)/(len(values)-1), 12+(high-v)*(h-35)/(high-low)]
        chart.create_line(65, 12, 65, h-23, fill='#d9e2ef')
        chart.create_line(*points, fill='#2563eb', width=2)
        chart.create_text(7, 13, anchor='w', text=f'{10**high:.1e}', fill='#52637b')
        chart.create_text(7, h-25, anchor='w', text=f'{10**low:.1e}', fill='#52637b')

    def refresh(self):
        if self.closed:
            return
        state = load_status()
        stage = state.get('stage')
        active = stage in ACTIVE and controller_alive(state)
        running = self.process is not None and self.process.poll() is None
        self.start_button.configure(state='disabled' if running or active else 'normal')
        self.pause_button.configure(state='normal' if running or active else 'disabled')
        if state:
            self.message.set(state.get('message', ''))
            if stage in ACTIVE and not active and not running:
                self.message.set('Training is not running. Showing the latest saved progress; you can resume.')
            self.data_label.set(f"Training: {state.get('training_photos', '—')} photos · "
                f"Star labels: {state.get('training_star_labels', '—')} · "
                f"Validation: {state.get('validation_photos', '—')} photos · {state.get('gpu_name', '')}")
            epoch = state.get('epoch', state.get('last_validated_epoch', 0))
            self.values['epoch'].set(f"{epoch} / {state.get('max_epochs', 60)} maximum")
            loss = state.get('loss')
            self.values['loss'].set(f'{loss:.6g}' if loss is not None else '—')
            batch, batches = state.get('batch', 0), state.get('batches', 0)
            self.values['step'].set(f'{batch:,} / {batches:,}' if batches else '—')
            self.values['elapsed'].set(duration(state.get('elapsed_s', 0)))
            gpu = state.get('gpu')
            if not active:
                self.values['gpu'].set('— (inactive)')
                self.values['vram'].set('—')
            if gpu and active:
                parts = [v.strip() for v in gpu.split(',')]
                if len(parts) >= 2:
                    self.values['gpu'].set(parts[0] + '%')
                    try:self.values['vram'].set(f'{float(parts[1])/1024:.2f} GiB')
                    except ValueError:pass
            is_waiting = stage in {'preflight', 'validation', 'recovering'}
            if is_waiting and not self.indeterminate:
                self.progress.configure(mode='indeterminate')
                self.progress.start(15)
                self.indeterminate = True
            elif not is_waiting:
                if self.indeterminate:
                    self.progress.stop()
                    self.indeterminate = False
                self.progress.configure(mode='determinate')
                self.progress['value'] = (100 if stage in {'completed','stopped_early'} else (100*batch/batches if batches else 0))
            if stage == 'training' and batches:
                eta = (batches-batch)*state.get('batch_seconds', 0)
                self.progress_label.set(f'{100*batch/batches:.1f}% of current epoch · approximately {duration(eta)} until the end of the epoch')
            elif stage == 'validation':
                self.progress_label.set('Validating on a separate capture')
            else:self.progress_label.set(state.get('message', ''))
            validation = state.get('validation')
            if validation:
                self.validation.set(f"Latest validation at step {state.get('last_validated_step','—')}: {validation['matched']} / {validation['labels']} labels "
                    f"({validation['recall']:.2%}); false positives in reviewed background: {validation['background_fp']}; "
                    f"candidates without a reference label: {validation['unknown_candidates']:,}.")
                if state.get('last_update_accepted') is False:
                    notice=(' Candidate rejected: restored accepted weights and reduced the learning rate.'
                        if state.get('recipe',{}).get('rollback_on_validation') else
                        ' Best weights retained separately; the candidate model continues without rollback.')
                    self.validation.set(self.validation.get()+notice)
            review=state.get('candidate_review')
            if review and review.get('processed'):
                self.review_text.set(f"Automatic review completed for all {review['processed']:,} detections. "
                    f"Among {review['original_unlabelled']:,} without a label: "
                    f"{review['catalogue_psf_supported']} supported by catalogue and star profile; "
                    f"{review['profile_unsupported']:,} failed the shape/signal check. This is not exhaustive human ground truth.")
            if state.get('best_epoch') is not None:
                origin = ('Initial weights before resuming' if state.get('best_origin') == 'initial_weights'
                          else f"Step {state.get('best_step','—')} of the current stage")
                result = state.get('best_validation', {})
                if result:
                    self.saved_model.set(f"SAVED MODEL: {result['matched']} / {result['labels']} stars · "
                        f"false positives in reviewed background: {result['background_fp']}")
                score = (f" · {result['matched']}/{result['labels']} stars, false positives in reviewed background: {result['background_fp']}"
                         if result else '')
                self.best.set(f"Best result: {origin}{score}. Weights: weights\\star_detector_auto.pt")
            step = state.get('step')
            if loss is not None and step != self.last_step:
                self.last_step = step
                self.losses.append((step, loss))
                self.losses = self.losses[-300:]
                self.draw_chart()
        if self.process is not None and self.process.poll() not in (None, 0) and not active:
            self.message.set('Training stopped because of an error. Open the log for details.')
            self.start_button.configure(state='normal')
        self.root.after(800, self.refresh)

    def close(self):
        state=load_status()
        if (state.get('stage') in ACTIVE and controller_alive(state)) or (self.process is not None and self.process.poll() is None):
            self.pause()
        self.closed = True
        self.root.destroy()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-check', action='store_true')
    args = parser.parse_args()
    root = tk.Tk()
    if args.self_check:
        root.withdraw()
        window = TrainingWindow(root, autostart=False)
        root.update()
        window.losses = [(1, .1), (2, .03), (3, .01)]
        window.draw_chart()
        assert window.chart.find_all()
        root.destroy()
        print('Training window widgets and loss chart: OK')
        return
    TrainingWindow(root)
    root.mainloop()


if __name__ == '__main__':
    main()
