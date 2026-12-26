"""Launch/reuse the local app without touching the separate training controller."""
import subprocess,sys,time,json,webbrowser
from pathlib import Path
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
url='http://127.0.0.1:8765/'


def ready():
    try:
        with urlopen(url+'api/status',timeout=1) as r:return json.load(r).get('service')=='Zenith Fix — zenith mode'
    except Exception:return False


if not ready():
    python=str(Path(sys.executable).with_name('python.exe'))
    (ROOT/'audit').mkdir(exist_ok=True)
    log=(ROOT/'audit/navigation_server.log').open('a',encoding='utf-8')
    subprocess.Popen([python,'-X','utf8','-u',str(ROOT/'navigation_app.py')],cwd=ROOT,
        stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    for _ in range(40):
        if ready():break
        time.sleep(.5)
if ready():webbrowser.open(url)
else:
    import ctypes
    ctypes.windll.user32.MessageBoxW(0,'Zenith Fix could not start. See audit/navigation_server.log.','Zenith Fix',16)
