"""Vendor pinned Leaflet assets and verify the published SRI hashes."""
import requests,base64,hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent/'web_navigation/vendor/leaflet';root.mkdir(parents=True,exist_ok=True)
expected={'leaflet.js':'20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=','leaflet.css':'p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY='}
records=[]
for name in ['leaflet.js','leaflet.css','images/layers.png','images/layers-2x.png','images/marker-icon.png','images/marker-icon-2x.png','images/marker-shadow.png']:
    url='https://unpkg.com/leaflet@1.9.4/dist/'+name
    r=requests.get(url,timeout=20);r.raise_for_status();data=r.content
    if name in expected and base64.b64encode(hashlib.sha256(data).digest()).decode()!=expected[name]:raise ValueError('SRI mismatch '+name)
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    records.append({'file':name,'url':url,'sha256':hashlib.sha256(data).hexdigest()})
r=requests.get('https://unpkg.com/leaflet@1.9.4/LICENSE',timeout=20);r.raise_for_status();(root/'LICENSE').write_bytes(r.content)
(root/'PROVENANCE.json').write_text(json.dumps(records,indent=2))
print('Verified and saved',len(records),'assets')
