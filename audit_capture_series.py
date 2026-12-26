"""Inspect manufacturer acceleration only; deliberately no GPS access."""
import struct,json
from pathlib import Path
from PIL import Image
from zenith.navigation import unit_rows
from zenith.plate import normalise_photo
root=Path('C:/Codex/zenith-fix/reports/navigation/phone_candidates_2')
out=Path('capture_series');out.mkdir(exist_ok=True)
rows=[]
for p in sorted(root.glob('*.jpg')):
    with Image.open(p) as im:
        ex=im.getexif()
        if ex.get(272)!='iPhone 16 Pro Max':continue
        extra=ex.get_ifd(34665);note=extra.get(37500,b'')
        if note[:14]!=b'Apple iOS\x00\x00\x01MM':continue
        for i in range(struct.unpack_from('>H',note,14)[0]):
            tag,kind,n,offset=struct.unpack_from('>HHII',note,16+12*i)
            if tag!=8 or kind!=10 or n!=3:continue
            pairs=[struct.unpack_from('>ii',note,offset+8*j) for j in range(3)]
            a=[v/d for v,d in pairs]
            rows.append({'file':str(p),'index':p.stem,'orientation':ex.get(274),'focal35':float(extra.get(41989,0)),'apple_acceleration':a,'utc_local':str(extra.get(36867)),'offset':str(extra.get(36881))})
            break
(out/'metadata.json').write_text(json.dumps(rows,indent=2))
print(json.dumps(rows,indent=2))
