"""Importable integration surface for Zenith Fix; no reference GPS metadata is read."""
import json
from .infer import detect,load_model
from .astronomy import catalog_match_rotation,solve_geography

class ZenithFixDetector:
    def __init__(self,weights,device='cuda',allow_prototype=False):
        self.device=device;self.model,self.checkpoint=load_model(weights,device,allow_prototype)
    def detect(self,image,threshold=.5):
        result,_=detect(image,self.model,self.device,threshold=threshold)
        result['model_status']=self.checkpoint['status'];return result
    def locate(self,identified_stars,camera_rays,utc,rotation_camera_to_enu,orientation_independent=False):
        return solve_geography([s['ra'] for s in identified_stars],[s['dec'] for s in identified_stars],camera_rays,utc,rotation_camera_to_enu,orientation_independent=orientation_independent)
