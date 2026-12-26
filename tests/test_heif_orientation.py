"""Functional decoder simulation; this is not a real-camera HEIC evaluation."""
import sys,types
import pytest
from PIL import Image

pytest.importorskip('torch')


def test_applied_heif_rotation_overrides_rewritten_tag(monkeypatch,tmp_path):
    from zenith import plate
    fake=types.ModuleType('pillow_heif');fake.register_heif_opener=lambda:None
    monkeypatch.setitem(sys.modules,'pillow_heif',fake)
    source=tmp_path/'portrait.png';exif=Image.Exif();exif[274]=1
    Image.new('RGB',(30,40)).save(source,exif=exif)
    original=Image.open
    def opened(path,*args,**kwargs):
        image=original(path,*args,**kwargs);image.info['original_orientation']=6
        return image
    monkeypatch.setattr(plate.Image,'open',opened)
    assert plate.normalise_photo(source,tmp_path/'working.png')['exif_orientation']=='6'
