"""Choose source-profile shape by withheld pixels, never by location error."""
import json,copy
from pathlib import Path
import numpy as np
from scipy.optimize import least_squares
from PIL import Image

root=Path(__file__).resolve().parent
rows=json.loads((root/'capture_series/full_field_psf_predictions.json').read_text())
for row in rows:
    with Image.open(root/'navigation_runs'/row['id']/'working.png') as im:gray=np.asarray(im).mean(axis=2)
    accepted=0;weights=[]
    for star in row['native_stars']:
        x,y=star['x'],star['y'];ix,iy=int(round(x)),int(round(y));radius=9
        patch=gray[iy-radius:iy+radius+1,ix-radius:ix+radius+1]
        yy,xx=np.mgrid[-radius:radius+1,-radius:radius+1]
        if patch.shape!=xx.shape:weights.append(1.);continue
        b=float(np.median(patch));amp=float(np.max(patch)-b)
        seed=[x-ix,y-iy,2,2,amp,b,0,0,0]
        train=(xx+2*yy)%5!=0
        def model(p):
            mx,my,sx,sy,height,background,bx,by,rho=p
            dx=(xx-mx)/sx;dy=(yy-my)/sy
            return background+bx*xx+by*yy+height*np.exp(-.5*(dx**2+dy**2-2*rho*dx*dy)/(1-rho*rho))
        def fit(mask,rotated):
            bound=.85 if rotated else 1e-12
            return least_squares(lambda p:(model(p)-patch)[mask],seed,
                                 bounds=([-2.5,-2.5,.6,.6,0,b-40,-5,-5,-bound],[2.5,2.5,6,6,400,b+40,5,5,bound]),
                                 loss='soft_l1',f_scale=2,max_nfev=150)
        axis=fit(train,False);rotated=fit(train,True)
        score=lambda p:float(np.mean(np.minimum((model(p)-patch)[~train]**2,25)))
        use_rotated=score(rotated.x)<score(axis.x)*.95
        result=fit(np.ones_like(train,dtype=bool),use_rotated);p=result.x
        residual=model(p)-patch;scatter=max(.2,float(1.4826*np.median(np.abs(residual-np.median(residual)))));snr=p[4]/scatter
        uncertainty=max(.15,float(np.sqrt(p[2]*p[3])/max(1,snr)));weights.append(1/uncertainty**2)
        if use_rotated and snr>=8 and max(abs(p[0]),abs(p[1]))<2.4 and abs(p[8])<.84:
            star['x']=float(ix+p[0]);star['y']=float(iy+p[1]);accepted+=1
    row['source_weights']=weights;row['rotated_profiles_selected']=accepted
    print(row['id'],'profiles selected by withheld pixels',accepted,'of',len(row['native_stars']),flush=True)
(root/'capture_series/rotated_profile_stars.json').write_text(json.dumps(rows,indent=2),encoding='utf-8')
