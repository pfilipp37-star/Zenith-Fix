"""Coordinate-only tangent projection for off-axis catalogue hypotheses.

Original image pixels are never resampled or replaced. Coordinates return to
the native image before PSF measurement and full-field optical verification.
"""
import numpy as np
from .navigation import unit_rows


def tangent_centroids(yx,*,origin,size,image_size,focal_35mm):
    w,h=image_size;x0,y0=origin
    focal=float(focal_35mm)*np.hypot(w,h)/43.2666153
    axis=unit_rows([(x0+size/2-w/2)/focal,(y0+size/2-h/2)/focal,1])
    right=unit_rows(np.cross([0,1,0],axis));down=np.cross(axis,right)
    rotation=np.column_stack([right,down,axis]);virtual_focal=.9*focal
    xy=np.asarray(yx,float)[:,::-1]+[x0,y0]
    native=np.column_stack([(xy-[w/2,h/2])/focal,np.ones(len(xy))])
    virtual=native@rotation
    projected=virtual[:,:2]/virtual[:,2,None]*virtual_focal+size/2
    keep=np.all((projected>=.5)&(projected<size-.5),axis=1)&(virtual[:,2]>0)
    context={'rotation':rotation,'native_focal':focal,'virtual_focal':virtual_focal,
             'image_size':(w,h),'size':size}
    return projected[keep,::-1],context


def native_centroids(yx,context):
    xy=np.asarray(yx,float)[:,::-1];size=context['size'];w,h=context['image_size']
    virtual=np.column_stack([(xy-size/2)/context['virtual_focal'],np.ones(len(xy))])
    native=virtual@context['rotation'].T
    if np.any(native[:,2]<=0):raise ValueError('Projected stars are outside the native camera')
    return (native[:,:2]/native[:,2,None]*context['native_focal']+[w/2,h/2])[:,::-1]
