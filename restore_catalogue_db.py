"""Reassemble the unmodified tetra3 database distributed in GitHub-sized parts."""
import hashlib
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TARGET=ROOT/'dependencies/tetra3/tetra3/data/default_database.npz'

def restore():
    if TARGET.exists():return
    parts=sorted(TARGET.parent.glob('default_database.npz.part*'))
    if not parts:raise FileNotFoundError('Missing tetra3 database parts')
    TARGET.parent.mkdir(parents=True,exist_ok=True)
    temporary=TARGET.with_suffix('.partial')
    digest=hashlib.sha256()
    with temporary.open('wb') as out:
        for part in parts:
            data=part.read_bytes();digest.update(data);out.write(data)
    expected=(TARGET.parent/'default_database.sha256').read_text().strip()
    if digest.hexdigest()!=expected:
        temporary.unlink();raise ValueError('Database checksum mismatch')
    temporary.replace(TARGET)

if __name__=='__main__':restore()
