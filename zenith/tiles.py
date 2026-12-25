import numpy as np
def starts(length,size,overlap):
    if not 0<=overlap<size:raise ValueError('Require 0 <= overlap < tile size')
    if length<=size:return [0]
    a=list(range(0,length-size+1,size-overlap))
    if a[-1]!=length-size:a.append(length-size)
    return a
def boxes(width,height,size=512,overlap=128):
    for y in starts(height,size,overlap):
        for x in starts(width,size,overlap):yield x,y,min(width,x+size),min(height,y+size)
def blend_window(h,w):
    # Nonzero edges preserve border/corner pixels even for images smaller than a tile.
    return np.outer(np.maximum(np.hanning(h),.05),np.maximum(np.hanning(w),.05)).astype('float32')
