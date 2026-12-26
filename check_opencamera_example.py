import requests,zipfile,io,json,hashlib
from pathlib import Path
from PIL import Image
out=Path('android_metadata_research/opencamera_example');out.mkdir(exist_ok=True)
url='https://github.com/alicevision/meshroom/files/5219043/IMG_20200913_142816.zip'
r=requests.get(url,timeout=25);r.raise_for_status();(out/'original.zip').write_bytes(r.content)
with zipfile.ZipFile(io.BytesIO(r.content)) as z:
    for name in z.namelist():
        if not name.lower().endswith(('.jpg','.jpeg')):continue
        data=z.read(name);p=out/Path(name).name;p.write_bytes(data)
        with Image.open(p) as im:
            ex=im.getexif();extra=ex.get_ifd(34665)
            comment=extra.get(37510)
            if isinstance(comment,bytes):comment=comment.decode('ascii',errors='replace')
            result={'source':url,'sha256':hashlib.sha256(data).hexdigest(),'size':im.size,'make':ex.get(271),'model':ex.get(272),'software':ex.get(305),'orientation':ex.get(274),'user_comment':comment,'gps_read':False}
        print(json.dumps(result,ensure_ascii=False),flush=True)
        (out/'inspection.json').write_text(json.dumps(result,indent=2),encoding='utf8')
