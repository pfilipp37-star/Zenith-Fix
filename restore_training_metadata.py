"""Restore bundled annotation JSONs and manifests with location fields removed."""
import hashlib,io,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
EXPECTED='262562976551460ce1d966a37f969b01e21ccb0c0b09c9027dfd929575e477bd'

def restore():
    parts=sorted((ROOT/'archives').glob('training_metadata.zip.part*'))
    data=b''.join(p.read_bytes() for p in parts)
    if hashlib.sha256(data).hexdigest()!=EXPECTED:raise ValueError('Metadata checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            target=(ROOT/info.filename).resolve()
            if not target.is_relative_to(ROOT):raise ValueError('Unsafe archive path')
            if target.exists():continue
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.read(info))

if __name__=='__main__':restore()
