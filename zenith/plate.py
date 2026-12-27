"""Local catalogue identification, using Zenith Fix neural proposals and photometric centroids."""
import json,hashlib,time
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.spatial import cKDTree
from PIL import Image,ImageOps
from .infer import detect,load_model
from .image_io import read_rgb
from .star_catalog import load_catalogue
from .navigation import robust_rotation,unit_rows,parse_utc
from .star_database import solver_at_epoch

ROOT=Path(__file__).resolve().parents[1]
DEFAULT_WEIGHTS=ROOT/'weights/star_detector_best_step46000_test_2a9c693d.pt'


class PlateSolveError(ValueError):
    def __init__(self,message,attempts=None):
        super().__init__(message)
        self.attempts=attempts or []


def normalise_photo(source,destination):
    import pillow_heif
    pillow_heif.register_heif_opener()
    whitelist={}
    with Image.open(source) as im:
        exif=im.getexif()
        try:extra=exif.get_ifd(34665)
        except Exception:extra={}
        from .android_metadata import read_opencamera_angles
        whitelist.update(read_opencamera_angles(extra.get(37510)))
        for key,name in [(36867,'datetime_original'),(36881,'offset_original'),(37521,'subsec_original'),
                         (33434,'exposure_s'),(41989,'focal_35mm'),(37386,'focal_mm'),(42036,'lens_model')]:
            value=extra.get(key,exif.get(key))
            if value is not None:
                try:whitelist[name]=float(value) if key in [33434,41989,37386] else str(value)
                except Exception:pass
        for key,name in [(271,'make'),(272,'model'),(274,'exif_orientation')]:
            if key in exif:whitelist[name]=str(exif[key])
        if im.info.get('original_orientation'):
            whitelist['exif_orientation']=str(im.info['original_orientation'])
        # Read only Apple's acceleration tag, never the GPS IFD. Use magnitude
        # of tilt as an error bound; do not guess the image-axis transformation.
        if str(exif.get(271,'')).lower()=='apple':
            try:
                import struct,math
                note=extra.get(37500,b'')
                if note[:14]==b'Apple iOS\x00\x00\x01MM':
                    count=struct.unpack_from('>H',note,14)[0]
                    for i in range(count):
                        tag,kind,n,offset=struct.unpack_from('>HHII',note,16+12*i)
                        if tag==8 and kind==10 and n==3:
                            pairs=[struct.unpack_from('>ii',note,offset+8*j) for j in range(3)]
                            a=np.array([v/d for v,d in pairs])
                            if .97<np.linalg.norm(a)<1.03:
                                whitelist['apple_acceleration_vector']=a.tolist()
                                whitelist['camera_alignment_calibrated']=False
                                whitelist['zenith_tilt_deg']=float(np.rad2deg(np.arctan2(np.linalg.norm(a[:2]),a[2])))
                                whitelist['vertical_evidence']='apple_acceleration_approximate_axis_bound'
                            break
            except (ValueError,TypeError,ZeroDivisionError,struct.error):pass
        work=ImageOps.exif_transpose(im).convert('RGB');work.info.clear();work.save(destination,format='PNG')
        whitelist['width'],whitelist['height']=work.size
    # GPS IFD is deliberately never read; working PNG has no original EXIF.
    whitelist['gps_read']=False
    whitelist['multi_frame']=extra.get(42080) in [2,3]
    from .calibration import apple_metadata_up
    whitelist['nominal_tilt_supported']=apple_metadata_up(whitelist) is not None
    if whitelist.get('datetime_original') and whitelist.get('offset_original'):
        from datetime import datetime,timezone
        try:
            base=whitelist['datetime_original'].replace(':','-',2).replace(' ','T')
            sub=whitelist.get('subsec_original','')
            value=base+('.'+sub if sub.isdigit() else '')+whitelist['offset_original']
            whitelist['utc_from_exif']=datetime.fromisoformat(value).astimezone(timezone.utc).isoformat()
        except ValueError:pass
    return whitelist


@lru_cache(maxsize=1)
def solver():
    # Kept for the probe scripts; loads the preferred restored database.
    from .star_database import default_solver
    return default_solver()


@lru_cache(maxsize=2)
def detector(weights):
    import torch
    return load_model(weights,device='cuda' if torch.cuda.is_available() else 'cpu',allow_prototype=True)[0]


def camera_rays(centroids,size,fov_deg,distortion=0):
    # Exact documented Tetra3 undistortion; convert its pixel-centre convention
    # into right/down/forward camera axes. No station calibration or GPS used.
    from tetra3.tetra3 import _undistort_centroids
    yx=np.asarray(centroids,float)
    if distortion is not None and distortion!=0:yx=_undistort_centroids(yx,size,float(distortion))
    h,w=size;f=(w/2)/np.tan(np.deg2rad(fov_deg)/2)
    return unit_rows(np.column_stack(((yx[:,1]-w/2)/f,(yx[:,0]-h/2)/f,np.ones(len(yx)))))


def camera_rays_global(yx_global,image_size,focal_px,distortion_global=0):
    """Rays from full-image pixel coordinates about the true optical centre.

    The centre of an off-centre crop is NOT the optical axis. Patterns may be
    solved on the crop, but the rays used for attitude fitting must be built
    from full-image coordinates around the image centre.

    Distortion follows the tetra3 convention (normalised to vanish at
    width/2), which is tied to the image width it was fitted on: a coefficient
    from a smaller crop cannot be transferred to the full frame. Off-centre
    regions therefore deliberately run without distortion and must survive
    the geometric RANSAC on their own.
    """
    from tetra3.tetra3 import _undistort_centroids
    yx=np.asarray(yx_global,float)
    if distortion_global:
        yx=_undistort_centroids(yx,image_size,float(distortion_global))
    h,w=image_size
    return unit_rows(np.column_stack(((yx[:,1]-w/2)/focal_px,(yx[:,0]-h/2)/focal_px,np.ones(len(yx)))))


def region_offsets(size,w,h,multi_region):
    """Search regions for one crop size: centre first, then corners when asked.

    Centre-only is the proven mainline behaviour. Corner regions are an
    explicitly experimental search for frames whose sky sits at the side of
    the photograph; they stay opt-in until they recover real failed frames.
    """
    size=min(int(size),w,h)
    centre=((w-size)//2,(h-size)//2)
    regions=[centre]
    if multi_region:
        for corner in ((0,0),(w-size,0),(0,h-size),(w-size,h-size)):
            if corner!=centre and corner[0]>=0 and corner[1]>=0:regions.append(corner)
    return regions


def catalogue_at_time(hips,utc,fallback):
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.time import Time
    import warnings
    cat=load_catalogue();lookup={int(s[0]):s for s in cat}
    ra=[];dec=[];used=[]
    for i,hip in enumerate(hips):
        row=lookup.get(int(hip))
        if row is None:continue
        star=SkyCoord(ra=row[1]*u.deg,dec=row[2]*u.deg,pm_ra_cosdec=row[4]*u.mas/u.yr,
            pm_dec=row[5]*u.mas/u.yr,obstime=Time(1991.25,format='jyear'),frame='icrs')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore');star=star.apply_space_motion(new_obstime=Time(parse_utc(utc)))
        ra.append(float(star.ra.deg));dec.append(float(star.dec.deg));used.append(i)
    return ra,dec,used


def candidate_crop_sizes(width,height,focal_35mm,requested):
    sizes=list(requested)
    # Narrow lenses need a larger native-pixel region to contain enough sky.
    # Enlarging the region never resizes the photograph or changes star pixels.
    if focal_35mm is not None and 50<=float(focal_35mm)<500:
        sizes=[min(width,height),int(.85*min(width,height))]+sizes
    return tuple(dict.fromkeys(min(int(value),width,height) for value in sizes))


def solve_off_axis(photo,rgb,neural,solver,utc,weights,focal_35mm,attempts,progress=None):
    """Sky candidate from off-centre tiles, or None. See zenith.offaxis."""
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from . import offaxis
    found=offaxis.search_tiles(rgb,neural,solver,focal_35mm,attempts,progress=progress)
    if found is None:return None
    h,w=rgb.shape[:2]
    ra,dec,used=catalogue_at_time(found['ids'],utc,None)
    if len(used)<offaxis.MIN_TILE_MATCHES:return None
    yx=found['yx'][used];hips=[found['ids'][i] for i in used]
    sky=lambda a,d:unit_rows(SkyCoord(ra=np.asarray(a)*u.deg,dec=np.asarray(d)*u.deg).cartesian.xyz.value.T)
    xyz=sky(ra,dec)
    focal=offaxis.focal_from_35mm(w,h,focal_35mm)
    initial=float(np.rad2deg(2*np.arctan(w/(2*focal))))
    try:fov,distortion,rays,rotation,error,inliers=offaxis.fit_full_frame(yx,xyz,(h,w),initial)
    except ValueError:return None
    # One physical camera must explain nearly all stars of all solved tiles.
    if len(inliers)<max(offaxis.MIN_TILE_MATCHES,int(np.ceil(.8*len(used)))):return None
    # Independent evidence: bright catalogue stars that played no part above.
    catalogue=load_catalogue()
    bright=catalogue[(catalogue[:,3]<=6.5)&~np.isin(catalogue[:,0].astype(int),hips)]
    vectors=sky(bright[:,1],bright[:,2])
    predicted,_=offaxis.predict_pixels(vectors,rotation,(h,w),fov,distortion)
    check=offaxis.held_out_check(rgb.mean(axis=2),predicted)
    attempts.append({'proposal_mode':'off_axis_full_frame_check','full_frame_inliers':int(len(inliers)),
        'full_frame_stars':len(used),'held_out':check})
    if not check['passed']:return None
    ra=np.asarray(ra)[inliers].tolist();dec=np.asarray(dec)[inliers].tolist()
    constellations=SkyCoord(ra=np.array(ra)*u.deg,dec=np.array(dec)*u.deg).get_constellation()
    matched=[{'hip':int(hips[i]),'ra':ra[j],'dec':dec[j],'x':float(yx[i][1]-.5),'y':float(yx[i][0]-.5),
        'camera_ray':rays[i].tolist(),'constellation':str(constellations[j])} for j,i in enumerate(inliers)]
    boresight=rotation@np.array([0.,0.,1.])
    return {'status':'sky_identified','photo_sha256':hashlib.sha256(Path(photo).read_bytes()).hexdigest(),
        'weights_sha256':hashlib.sha256(Path(weights).read_bytes()).hexdigest(),'neural_candidates':len(neural),
        'star_count':len(matched),'stars':matched,'constellations':sorted(set(map(str,constellations))),
        'camera_rays':rays[inliers].tolist(),'ra_deg':ra,'dec_deg':dec,'utc':utc,
        'pointing_ra_deg':float(np.rad2deg(np.arctan2(boresight[1],boresight[0]))%360),
        'pointing_dec_deg':float(np.rad2deg(np.arcsin(boresight[2]))),
        'rotation_camera_to_icrs':rotation.tolist(),
        'angular_rms_deg':float(np.sqrt(np.mean(error[inliers]**2))),
        'plate_rmse_arcsec':max(t['rmse_arcsec'] for t in found['tiles']),
        'plate_false_match_probability':max(t['false_match_probability'] for t in found['tiles']),
        'fov_crop_deg':fov,'crop':[0,0,w,h],'distortion':distortion,'gps_used':False,
        'off_axis':{'tiles':found['tiles'],'held_out':check},
        'detector':'off_axis_tiles_full_frame_verified',
        'coordinate_convention':'normalised working photo pixels, x right/y down; rays right/down/forward'}


def solve_photo(photo,utc,weights=None,crop_sizes=(1400,1024,900,700,500,400,350),*,allow_contrast=True,focal_35mm=None,progress=None,_catalogue_only=False,multi_region=False):
    import tetra3,torch
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    parse_utc(utc);torch.set_num_threads(3);start=time.perf_counter()
    # The star table is re-propagated to the capture year, so catalogue
    # verification follows the photograph in time instead of a fixed epoch.
    epoch_solver=solver_at_epoch(parse_utc(utc).year)
    with read_rgb(photo) as im:rgb=np.asarray(im).copy()
    # Dark 8-bit photographs can have all stellar signal below the network's
    # training range. Stretch intensities only; preserve every pixel coordinate.
    lo,hi=np.percentile(rgb,[1,99.9])
    if allow_contrast and hi<80 and hi>lo:
        import tempfile
        from .image_io import scientific_scale
        with tempfile.TemporaryDirectory(prefix='zenith_photometry_') as folder:
            adjusted=Path(folder)/'contrast.png'
            Image.fromarray(scientific_scale(rgb)).save(adjusted)
            result=solve_photo(adjusted,utc,weights,crop_sizes,allow_contrast=False,focal_35mm=focal_35mm,progress=progress,_catalogue_only=_catalogue_only)
        result.update(photo_sha256=hashlib.sha256(Path(photo).read_bytes()).hexdigest(),
            preprocessing={'method':'linear_percentile_1_99.9','low':float(lo),'high':float(hi),
                           'resized':False,'original_changed':False})
        result['seconds']=time.perf_counter()-start
        return result
    weights=str(Path(weights or DEFAULT_WEIGHTS).resolve())
    h,w=rgb.shape[:2];neural=np.empty((0,2))
    if not _catalogue_only:
        m=detector(weights)
        if progress:progress('Detecting star candidates at full image resolution')
        detections,heat=detect(photo,m,device=next(m.parameters()).device.type);del heat
        neural=np.asarray([[s['y']+.5,s['x']+.5] for s in detections['stars']]).reshape(-1,2)
    elif progress:progress('Checking a strict photometric catalogue fallback; no location is assumed')
    attempts=[]
    best=None
    accepted=0
    sizes=candidate_crop_sizes(w,h,focal_35mm,crop_sizes)
    # EXIF focal lengths can be wrong for clip-on or mis-reported lenses; when
    # a focal hint exists, plan a late hint-free retry for the largest crops
    # so one wrong hint cannot end the whole recognition.
    hint_planned=focal_35mm is not None and 5<float(focal_35mm)<500
    # Exact mainline order: centred regions, hint-enabled first, then the
    # planned late hint-free retries for the three largest crops.
    plan=[(size,mode,True,True,(w-size)//2,(h-size)//2) for size in sizes for mode in ['clean','sensitive','soft']]
    if hint_planned:plan+=[(size,mode,False,True,(w-size)//2,(h-size)//2) for size in sizes[:3] for mode in ['clean','sensitive']]
    if multi_region:
        # Experimental off-centre regions, appended after the proven order.
        for size in sizes:
            for x0,y0 in region_offsets(size,w,h,multi_region):
                if (x0,y0)==((w-size)//2,(h-size)//2):continue
                for mode in ['clean','sensitive']:plan.append((size,mode,False,False,x0,y0))
    off_axis_tried=_catalogue_only
    for size,mode,hint_enabled,centred,x0,y0 in plan:
        # Once the three largest centred crops have failed, look at the rest of
        # a wide-angle frame before spending time on tiny or hint-free crops.
        if not off_axis_tried and best is None and (size not in sizes[:3] or not hint_enabled):
            off_axis_tried=True
            candidate=solve_off_axis(photo,rgb,neural,epoch_solver,utc,weights,focal_35mm,attempts,progress)
            if candidate is not None:
                best=((candidate['star_count'],),candidate);accepted=1
                break
        opened=mode!='sensitive'
        hint={}
        if hint_enabled and centred and focal_35mm is not None and 5<float(focal_35mm)<500:
            sensor_width_35=43.2666153*w/np.hypot(w,h)
            fov=float(np.rad2deg(2*np.arctan(size*sensor_width_35/(2*w*float(focal_35mm)))))
            hint={'fov_estimate':fov,'fov_max_error':max(2,.12*fov)}
            if fov>34:continue
        crop=rgb[y0:y0+size,x0:x0+size].mean(axis=2)
        if mode=='soft':
            from scipy.ndimage import gaussian_filter
            crop=gaussian_filter(crop,.8)
        centroids=tetra3.get_centroids_from_image(crop,sigma=3,min_area=4 if opened else 3,max_area=250 if opened else 600,
            max_axis_ratio=2.5 if opened else 4,max_returned=80 if opened else 100,binary_open=opened)
        neural_support='catalogue_only'
        if not _catalogue_only:
            if len(neural):
                # With sparse neural proposals the photometric candidates are
                # still allowed near any proposal with a wider radius; the
                # geometric RANSAC verification stays the gatekeeper.
                radius=10 if len(neural)>=6 else 14
                distance,_=cKDTree(neural).query(centroids+[y0,x0]);centroids=centroids[distance<=radius]
                neural_support='full' if len(neural)>=6 else 'relaxed'
            else:centroids=centroids[:0]
        attempts.append({'size':size,'noise_opening':opened,'centroid_mode':mode,'region':[int(x0),int(y0)],
                         'region_centred':bool(centred),
                         'proposal_mode':'strict_catalogue_photometry' if _catalogue_only else 'own_StarNet',
                         'photometric_sources':len(centroids),'neural_support':neural_support,
                         'neural_supported_photometric_sources':None if _catalogue_only else len(centroids),**hint})
        minimum=10 if _catalogue_only else 6
        if len(centroids)<minimum:continue
        if progress:progress(f'Matching the star catalogue: region {size} × {size}, reference points {len(centroids)}')
        # A cold/loaded CPU can miss a valid first-region solve at the old 3 s
        # deadline. Give that one primary attempt 12 s; keep all other budgets.
        solve_budget=12000 if len(attempts)==1 and not _catalogue_only else (4000 if hint else 9000)
        result=epoch_solver.solve_from_centroids(centroids,(size,size),pattern_checking_stars=20 if _catalogue_only else 16,
            match_radius=.004,match_threshold=1e-10 if _catalogue_only else 1e-8,solve_timeout=solve_budget,distortion=(-.08,.08) if hint else (-.12,.12),return_matches=True,**hint)
        attempts[-1]['solver_budget_ms']=solve_budget
        attempts[-1]['solver_elapsed_ms']=float(result.get('T_solve') or 0.)
        attempts[-1]['matches']=int(result['Matches']) if result.get('Matches') is not None else None
        attempts[-1]['rmse_arcsec']=float(result['RMSE']) if result.get('RMSE') is not None else None
        if result.get('Matches') is None or result['Matches']<minimum or result['RMSE']>(80 if _catalogue_only else 180):continue
        ids=result.get('matched_catID')
        if ids is None:continue
        ra,dec,used=catalogue_at_time(ids,utc,result['matched_stars'])
        if len(ra)<minimum:continue
        if _catalogue_only and np.any(np.ptp(np.asarray(result['matched_centroids'])[used],axis=0)<size*.35):continue
        matched_centroids=np.asarray(result['matched_centroids'])[used]
        if centred:
            rays=camera_rays(matched_centroids,(size,size),result['FOV'],result['distortion'])
        else:
            # Off-centre region: rays come from full-image coordinates about
            # the optical centre. The crop's distortion coefficient cannot be
            # transferred to the full frame (tetra3 normalises it to the crop
            # width), so off-centre hypotheses run distortion-free and must
            # survive the geometric RANSAC on their own.
            focal=(size/2)/np.tan(np.deg2rad(result['FOV'])/2)
            rays=camera_rays_global(matched_centroids+np.array([y0,x0],float),(h,w),focal,0)
        xyz=unit_rows(SkyCoord(ra=np.array(ra)*u.deg,dec=np.array(dec)*u.deg).cartesian.xyz.value.T)
        try:
            rotation,error,inliers=robust_rotation(rays,xyz,threshold_deg=.08 if _catalogue_only else .12,min_inliers=minimum)
        except ValueError:
            continue
        rays=rays[inliers];error=error[inliers]
        ra=np.asarray(ra)[inliers].tolist();dec=np.asarray(dec)[inliers].tolist()
        used=np.asarray(used)[inliers].tolist()
        constellations=SkyCoord(ra=np.array(ra)*u.deg,dec=np.array(dec)*u.deg).get_constellation()
        matched=[]
        for j,i in enumerate(used):
            y,x=result['matched_centroids'][i]
            matched.append({'hip':int(ids[i]),'ra':ra[j],'dec':dec[j],'x':float(x+x0-.5),'y':float(y+y0-.5),
                'camera_ray':rays[j].tolist(),'constellation':str(constellations[j])})
        boresight=rotation@np.array([0.,0.,1.])
        candidate={'status':'sky_identified','photo_sha256':hashlib.sha256(Path(photo).read_bytes()).hexdigest(),
            'weights_sha256':hashlib.sha256(Path(weights).read_bytes()).hexdigest(),'neural_candidates':len(neural),
            'star_count':len(matched),'stars':matched,'constellations':sorted(set(map(str,constellations))),
            'camera_rays':rays.tolist(),'ra_deg':ra,'dec_deg':dec,'utc':utc,
            'pointing_ra_deg':float(np.rad2deg(np.arctan2(boresight[1],boresight[0]))%360),
            'pointing_dec_deg':float(np.rad2deg(np.arcsin(boresight[2]))),
            'rotation_camera_to_icrs':rotation.tolist(),
            'angular_rms_deg':float(np.sqrt(np.mean(error**2))),'plate_rmse_arcsec':float(result['RMSE']),
            'plate_false_match_probability':float(result['Prob']),'fov_crop_deg':float(result['FOV']),
            'crop':[x0,y0,size,size],'distortion':float(result['distortion']),
            'seconds':time.perf_counter()-start,'gps_used':False,'attempts':attempts,
            'detector':'strict_catalogue_verified_photometric_fallback' if _catalogue_only else 'own_StarNet_proposals_with_photometric_centroid_refinement',
            'coordinate_convention':'normalised working photo pixels, x right/y down; rays right/down/forward'}
        score=(len(matched),-candidate['angular_rms_deg'],-candidate['plate_false_match_probability'])
        if best is None or score>best[0]:best=(score,candidate)
        accepted+=1
        if accepted>=3:break
    if best is not None:
        candidate=best[1]
        # Refine the optical model only if held-out catalogue stars improve.
        # The refinement is conservative and preserves the original solution
        # whenever the fit is underconstrained or cannot be evaluated.
        try:
            from .optical_refinement import refine_plate
            candidate=refine_plate(candidate)
        except (ValueError,TypeError,np.linalg.LinAlgError) as exc:
            candidate['optical_refinement']={'accepted':False,'reason':type(exc).__name__}
        candidate['attempts']=attempts
        candidate['seconds']=time.perf_counter()-start
        candidate['accepted_plate_solutions']=accepted
        return candidate
    if not _catalogue_only:
        try:
            # Bound fallback latency on unfamiliar cameras; the three largest
            # useful native regions are retained rather than retrying every crop.
            fallback_sizes=candidate_crop_sizes(w,h,focal_35mm,crop_sizes)[:3]
            fallback=solve_photo(photo,utc,weights,fallback_sizes,allow_contrast=False,focal_35mm=focal_35mm,progress=progress,_catalogue_only=True)
            fallback['attempts']=attempts+fallback['attempts'];fallback['seconds']=time.perf_counter()-start
            fallback['primary_neural_candidates']=len(neural)
            return fallback
        except PlateSolveError as error:
            attempts.extend(error.attempts)
    raise PlateSolveError('Several recognition strategies were attempted, but no reliable star-catalogue match was found. The photo was saved; try another with more visible sky.',attempts)
