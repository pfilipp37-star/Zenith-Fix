"""Restore credited public-source originals without resizing or GPS extraction.

Photo rights remain with their source; this script does not grant redistribution
or training rights. SHA-256 verifies the exact inspected published files.
"""
import json,hashlib
from pathlib import Path
import requests
from zenith.plate import normalise_photo

ROOT=Path(__file__).resolve().parent
folder=ROOT/'capture_series/new_iphone17_search'
folder.mkdir(parents=True,exist_ok=True)
rows=json.loads((ROOT/'release/NEW_PHONE_CALIBRATION_MANIFEST.json').read_text(encoding='utf-8'))
for row in rows:
    target=ROOT/row['file']
    if not target.exists():
        response=requests.get(row['source_asset'],timeout=60)
        response.raise_for_status()
        if hashlib.sha256(response.content).hexdigest()!=row['sha256']:
            raise ValueError('Published asset changed; do not silently substitute it')
        target.write_bytes(response.content)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=row['sha256']:
        raise ValueError('Existing original has a different SHA-256')
    index=target.stem.split('_')[-1]
    normalise_photo(target,folder/f'working_{index}.png')
    print(target.name,flush=True)
(folder/'manifest.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
