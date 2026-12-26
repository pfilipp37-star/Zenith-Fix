import json,time,sys
from pathlib import Path
import numpy as np
from PIL import Image
from zenith.plate import solver
index=sys.argv[1] if len(sys.argv)>1 else '08'
p=Path('C:/Codex/zenith-fix/reports/navigation/phone_candidates_2')/(index+'.jpg')
with Image.open(p) as im:rgb=np.asarray(im.convert('RGB'))
import tetra3
h,w=rgb.shape[:2];rows=[]
for size in [1400,1024]:
    crop=rgb[(h-size)//2:(h+size)//2,(w-size)//2:(w+size)//2].mean(axis=2)
    fov=np.rad2deg(2*np.arctan(size*43.2666153*w/np.hypot(w,h)/(2*w*24)))
    for sigma in [5,8]:
        c=tetra3.get_centroids_from_image(crop,sigma=sigma,min_area=4,max_area=250,max_axis_ratio=2.5,max_returned=80,binary_open=True)
        result=solver().solve_from_centroids(c,(size,size),pattern_checking_stars=16,match_radius=.004,match_threshold=1e-8,solve_timeout=3000,distortion=(-.08,.08),return_matches=True,fov_estimate=fov,fov_max_error=max(2,.12*fov))
        print(index,size,sigma,len(c),result.get('Matches'),flush=True)
        if result.get('Matches') is not None and result['Matches']>=8 and result['RMSE']<=180:
            output={'index':index,'size':size,'sigma':sigma,'result':result}
            Path('capture_series/'+index+'_solver.json').write_text(json.dumps(output,default=lambda v:v.tolist() if isinstance(v,np.ndarray) else float(v),indent=2));sys.exit(0)
