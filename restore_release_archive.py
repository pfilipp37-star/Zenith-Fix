"""Rebuild the complete demo ZIP from GitHub-sized parts and verify SHA-256."""
import hashlib
from pathlib import Path

def restore():
    root=Path(__file__).resolve().parent/'release'
    target=root/'ZenithFix_Demo.zip'
    expected=(root/'ZenithFix_Demo.zip.sha256').read_text().split()[0]
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()==expected:return target
    parts=sorted(root.glob('ZenithFix_Demo.zip.part*'))
    if not parts:raise FileNotFoundError('Demo archive parts are missing')
    digest=hashlib.sha256();temporary=root/'ZenithFix_Demo.zip.partial'
    try:
        with temporary.open('wb') as out:
            for part in parts:
                data=part.read_bytes();digest.update(data);out.write(data)
        if digest.hexdigest()!=expected:raise ValueError('Demo archive checksum mismatch')
        temporary.replace(target)
    finally:temporary.unlink(missing_ok=True)
    return target

if __name__=='__main__':print(restore())
