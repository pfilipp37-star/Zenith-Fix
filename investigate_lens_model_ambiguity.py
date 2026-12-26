"""Experimental lens-model sensitivity on two known photos, not production calibration.

Each model is evaluated on withheld stars. No reference coordinates are opened
until all predictions are saved. Low star residuals do not establish location
accuracy. Requires the original control photos and the real replay dependencies.
"""
import json,sys,tempfile
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
from scipy.optimize import least_squares
from replay_geometry_ablation import ROOT,PHOTOS,AIR,refine_and_capture,score_reference
from zenith.navigation import unit_rows,remove_refraction,solve_from_gravity
from zenith.calibration import apple_metadata_up
from benchmark_geolocation import distance_km

SIZE=np.array([4032,3024])
MODELS={'radial2_fixed_centre':(2,False,False),'radial2_free_centre':(2,False,True),
        'radial3_fixed_centre':(3,False,False),'radial3_free_centre':(3,False,True),
        'brown_fixed_centre':(3,True,False),'brown_free_centre':(3,True,True)}


def rays(xy,p,radial,tangential):
    f,cx,cy=p[:3];uv=(xy-[cx,cy])/f;r2=np.sum(uv**2,axis=1)
    out=uv*(1+sum(p[3+i]*r2**(i+1) for i in range(radial)))[:,None]
    if tangential:
        p1,p2=p[3+radial:5+radial];x,y=uv[:,0],uv[:,1]
        out+=np.column_stack([2*p1*x*y+p2*(r2+2*x*x),p1*(r2+2*y*y)+2*p2*x*y])
    return unit_rows(np.column_stack([out,np.ones(len(out))]))


def fit(xy,xyz,weights,up,start,model):
    radial,tangential,free=model;weight=weights/weights.mean()
    x0=np.r_[start[0],SIZE/2,start[3:5],np.zeros(radial-2),np.zeros(2 if tangential else 0)]
    if free:x0[1:3]=start[1:3]
    scale=np.r_[100,50,50,np.full(radial,.05),np.full(2 if tangential else 0,.005)]
    keep=np.ones(len(x0),bool);keep[1:3]=free;current=np.ones(len(xy),bool)
    def full(v):
        p=x0.copy();p[keep]=v;return p
    def corrected(p,index):
        return remove_refraction(rays(xy[index],p,radial,tangential),up,**AIR)
    def attitude(a):
        u,_,vt=np.linalg.svd(a.T@(xyz[current]*weight[current,None]))
        return vt.T@np.diag([1,1,np.linalg.det(vt.T@u.T)])@u.T
    def solve(mask):
        nonlocal current
        current=mask
        def residual(v):
            a=corrected(full(v),mask)
            return ((a@attitude(a).T-xyz[mask])*np.sqrt(weight[mask,None])).ravel()
        v=least_squares(residual,x0[keep],x_scale=scale[keep],loss='soft_l1',
                        f_scale=np.deg2rad(.008),max_nfev=2000).x
        p=full(v);return p,attitude(corrected(p,mask))
    return solve,corrected


def evaluate(xy,xyz,weights,up,start,model):
    solve,corrected=fit(xy,xyz,weights,up,start,model);errors=np.zeros(len(xy))
    for k in range(10):
        held=np.arange(len(xy))%10==k;p,rotation=solve(~held)
        errors[held]=np.linalg.norm(corrected(p,held)@rotation.T-xyz[held],axis=1)*206265
    p,rotation=solve(np.ones(len(xy),bool))
    return p,rotation,{'heldout_median_arcsec':float(np.median(errors)),
                       'heldout_p90_arcsec':float(np.percentile(errors,90))}


def main(target):
    target.mkdir(parents=True,exist_ok=True);out={}
    with tempfile.TemporaryDirectory() as folder:
        for name,ident in PHOTOS.items():
            state=json.loads((ROOT/'navigation_runs'/ident/'status.json').read_text(encoding='utf-8'))
            work=Path(folder)/(name+'.png')
            with Image.open(ROOT/'navigation_runs'/ident/'original.jpg') as im:
                if im.size!=tuple(SIZE):raise ValueError('This experiment is restricted to the two 4032x3024 controls')
                ImageOps.exif_transpose(im).convert('RGB').save(work)
            seed=state['result']['plate'];up=unit_rows(apple_metadata_up(state['metadata']))
            _,finals=refine_and_capture(work,seed);xy,xyz,weights,_,(start,_,_)=finals[True]
            ra=np.degrees(np.arctan2(xyz[:,1],xyz[:,0]))%360;dec=np.degrees(np.arcsin(xyz[:,2]));out[name]={}
            for label,model in MODELS.items():
                p,_,quality=evaluate(xy,xyz,weights,up,start,model)
                corrected=remove_refraction(rays(xy,p,*model[:2]),up,**AIR)
                result=solve_from_gravity(corrected,ra,dec,seed['utc'],up,
                                         orientation_source='apple_documented_nominal_axes')
                out[name][label]={**quality,'position':[result['latitude'],result['longitude']],
                                  'principal_point_offset_px':(p[1:3]-SIZE/2).tolist()}
    (target/'lens_models.json').write_text(json.dumps(out,indent=2),encoding='utf-8')
    reference=score_reference();table={}
    for name,models in out.items():
        points=[m['position'] for m in models.values()]
        table[name]={'models':{label:{**m,'error_km':distance_km(*m['position'],*reference[PHOTOS[name]])}
                               for label,m in models.items()},
            'largest_model_disagreement_km':max(distance_km(*a,*b) for a in points for b in points)}
    (target/'lens_model_external_scores.json').write_text(json.dumps(table,indent=2),encoding='utf-8')
    print(json.dumps(table,indent=2))


if __name__=='__main__':main(Path(sys.argv[1] if len(sys.argv)>1 else ROOT/'geometry_ablation'))
