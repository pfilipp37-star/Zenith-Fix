"""Local-only annotation editor. Original files are read-only; edits go to JSON sidecars."""
import argparse,hashlib,io,json
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from zenith.image_io import read_rgb
ROOT=Path(__file__).resolve().parent
class Handler(BaseHTTPRequestHandler):
 def send(self,data,kind='application/json',code=200):
  self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
 def do_GET(self):
  u=urlparse(self.path);q=parse_qs(u.query)
  if u.path=='/':return self.send((ROOT/'review.html').read_bytes(),'text/html; charset=utf-8')
  index=json.loads((ROOT/'annotations/index.json').read_text(encoding='utf-8'))
  if u.path=='/index':return self.send(json.dumps(index).encode())
  try:
   n=int(q['n'][0]);row=index[n];ann=(ROOT/'annotations'/row['annotation']).resolve()
   if not ann.is_relative_to((ROOT/'annotations').resolve()):raise ValueError('Unsafe annotation path')
   if u.path=='/annotation':return self.send(ann.read_bytes())
   if u.path=='/image':
    p=(ROOT/'annotations'/row['image']).resolve()
    if not p.is_relative_to((ROOT/'data').resolve()):raise ValueError('Unsafe image path')
    with read_rgb(p) as im:buf=io.BytesIO();im.save(buf,format='PNG');return self.send(buf.getvalue(),'image/png')
  except Exception as e:return self.send(json.dumps({'error':str(e)}).encode(),code=400)
  self.send(b'{}',code=404)
 def do_POST(self):
  try:
   if urlparse(self.path).path!='/annotation':raise ValueError('Unsupported endpoint')
   n=int(parse_qs(urlparse(self.path).query)['n'][0]);size=int(self.headers.get('Content-Length',0))
   if not 0<size<8*1024**2:raise ValueError('Invalid annotation size')
   new=json.loads(self.rfile.read(size));index=json.loads((ROOT/'annotations/index.json').read_text());p=(ROOT/'annotations'/index[n]['annotation']).resolve()
   if not p.is_relative_to((ROOT/'annotations').resolve()):raise ValueError('Unsafe path')
   old=json.loads(p.read_text(encoding='utf-8'))
   if new['image_sha256']!=old['image_sha256']:raise ValueError('Image checksum changed')
   for s in new.get('stars',[]):
    if not 0<=s['x']<old['width'] or not 0<=s['y']<old['height']:raise ValueError('Point out of image bounds')
   backup=p.with_suffix('.before_review.json')
   if not backup.exists():backup.write_bytes(p.read_bytes())
   p.write_text(json.dumps(new,ensure_ascii=False,indent=2),encoding='utf-8');self.send(b'{"saved":true}')
  except Exception as e:self.send(json.dumps({'error':str(e)}).encode(),code=400)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8765);a=p.parse_args();print(f'Open http://127.0.0.1:{a.port}; Ctrl+C to stop');ThreadingHTTPServer(('127.0.0.1',a.port),Handler).serve_forever()
