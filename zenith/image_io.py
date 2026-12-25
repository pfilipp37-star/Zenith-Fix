"""Decode complete originals at native dimensions. Never applies EXIF rotation or resizes."""
from pathlib import Path
import numpy as np
from PIL import Image

def scientific_scale(a):
    a=np.nan_to_num(np.asarray(a,dtype=np.float32));lo,hi=np.percentile(a,[1,99.9])
    return (np.clip((a-lo)/max(float(hi-lo),1e-6),0,1)*255).astype('uint8')

def read_rgb(path,raw_green=False):
    p=Path(path);name=p.name.lower()
    if name.endswith(('.fit','.fits','.fit.gz','.fits.gz')):
        from astropy.io import fits
        with fits.open(p) as h:a=np.asarray(next(x.data for x in h if x.data is not None),dtype=np.float32)
        if a.ndim==3:a=a.mean(axis=0) if a.shape[0] in (3,4) else a.mean(axis=-1)
        return Image.fromarray(scientific_scale(a)).convert('RGB')
    if p.suffix.lower() in ('.nef','.arw','.cr2','.cr3','.dng','.orf','.raf'):
        import rawpy
        with rawpy.imread(str(p)) as raw:
            a=raw.postprocess(gamma=(1,1),no_auto_bright=True,output_bps=16,use_camera_wb=False,user_wb=[1,1,1,1],
                demosaic_algorithm=rawpy.DemosaicAlgorithm.LINEAR,output_color=rawpy.ColorSpace.raw)
        if raw_green:return Image.fromarray(scientific_scale(a[...,1])).convert('RGB')
        return Image.fromarray(scientific_scale(a))
    with Image.open(p) as im:return im.convert('RGB')
