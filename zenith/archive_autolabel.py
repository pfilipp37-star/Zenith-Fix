"""Conservative native-pixel source proposals, separate from approved labels.

Photutils proposes point sources. Proposals are NOT star truth, negative truth,
or train entries until an independent astrometric/temporal review accepts them.
Source images and the running trainer's index are never modified.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import time
import warnings

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy.ndimage import gaussian_filter, binary_erosion
import yaml
from astropy.stats import sigma_clipped_stats
from photutils.detection import DAOStarFinder

ROOT = Path(__file__).resolve().parents[1]


def camera_configs():
    result = {}
    for path in (ROOT / 'data/originals/asi_meta').rglob('*.yaml'):
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not data.get('camera_name'):
            continue
        if str(data.get('mounted', '9999'))[:10] <= '2022-06-20' < str(data.get('demounted', '9999'))[:10]:
            result[data['camera_name']] = (path, data)
    return result


def source_mask(config_path, config, shape):
    h, w = shape
    name = Path(config['camera_mask_file']).stem
    parts = name.split('_')
    alternatives = [config_path.parent / 'masks' / (name + '.png')]
    # Published YAML sometimes reverses the camera/date filename tokens.
    if len(parts) >= 3:
        alternatives.append(config_path.parent / 'masks' / ('_'.join([parts[1], parts[0]] + parts[2:]) + '.png'))
    path = next((p for p in alternatives if p.is_file()), None)
    if path:
        m = np.asarray(Image.open(path).convert('L'))
        if m.shape != shape:
            raise ValueError(f'Native mask size mismatch: {path}')
        # Source masks use white for the visible sky. Never infer negative truth.
        valid = m > 127
        evidence = str(path.relative_to(ROOT))
    else:
        # A conservative central region for proposals only, not a sky truth mask.
        c = config['internal_calibration']; yy, xx = np.ogrid[:h, :w]
        valid = (xx - c['xc'])**2 + (yy - c['yc'])**2 < (.65 * min(w, h) / 2)**2
        evidence = 'conservative central circle; published PNG mask missing'
    valid[:100] = False  # camera's burned-in text/telemetry
    return binary_erosion(valid, iterations=10), evidence


def propose(row, configs, destination):
    started = time.perf_counter()
    path = ROOT / row['path']
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != row['sha256']:
        raise ValueError(f'Original SHA-256 mismatch: {path}')
    image = Image.open(path).convert('RGB')
    a = np.asarray(image).astype(np.float32).mean(axis=2)
    cp, config = configs[row['location_id']]
    valid, mask_evidence = source_mask(cp, config, a.shape)
    background = gaussian_filter(a, sigma=12)
    residual = a - background
    _, median, std = sigma_clipped_stats(residual[valid][::8], sigma=3, maxiters=5)
    threshold = max(6. * float(std), 6.)
    # Exclude clipped solar disk/reflections and use original, unresized pixels.
    valid &= a < 245
    candidates = []
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        finder = DAOStarFinder(threshold=threshold, fwhm=2.5,
            sharpness_range=(.25, .95), roundness_range=(-.6, .6),
            exclude_border=True, min_separation=4)
        table = finder(residual - median, mask=~valid)
    if table is not None:
        for s in table:
            x, y = float(s['x_centroid']), float(s['y_centroid'])
            candidates.append({'x':x, 'y':y, 'flux':float(s['flux']),
                'sharpness':float(s['sharpness']), 'roundness':float(s['roundness2']),
                'status':'unconfirmed_point_source', 'catalogue_id':None,
                'training_authorized':False})
    result = {'image':row['path'], 'image_sha256':digest,
        'width':image.width, 'height':image.height, 'capture_utc':row['capture_utc'],
        'location_id':row['location_id'], 'solar_altitude_deg':row['solar_altitude_deg'],
        'exposure_settings':config.get('exposure_settings'), 'mask_evidence':mask_evidence,
        'method':'Photutils DAOStarFinder 3.0.0, native pixels, local Gaussian background, 6 sigma / >=6 DN',
        'threshold_dn':threshold, 'background_std_dn':float(std),
        'candidates':candidates, 'stars':[], 'reviewed_background':[],
        'training_authorized':False, 'confirmed_stars':0,
        'status':'requires_astrometric_confirmation' if candidates else 'no_point_source_passed_this_threshold',
        'all_unreviewed_pixels_ignored':True, 'seconds':time.perf_counter()-started,
        'limitations':'No candidate is approved by point-source shape alone. No detection does not prove a star-free frame.'}
    destination.mkdir(parents=True, exist_ok=True)
    (destination / (row['id'] + '.json')).write_text(json.dumps(result, indent=2), encoding='utf-8')
    # Human review artifact only: native-pixel crops, no change to dataset originals.
    sheet = Image.new('RGB', (768, 224), '#161b22')
    draw = ImageDraw.Draw(sheet)
    if candidates:
        selected = sorted(candidates, key=lambda s:s['flux'], reverse=True)[:6]
        for k, s in enumerate(selected):
            x,y = int(round(s['x'])), int(round(s['y']))
            crop = image.crop((x-48,y-48,x+48,y+48))
            crop = ImageOps.autocontrast(crop)
            xx = (k % 6)*128
            sheet.paste(crop, (xx+16,20))
            draw.text((xx+4,120),f"{s['x']:.1f}, {s['y']:.1f}",fill='white')
        draw.text((4,160),'Contrast-enhanced NATIVE 96px crops; NOT confirmed stars',fill='white')
    else:
        cx,cy = int(image.width/2),int(image.height/2)
        sheet.paste(ImageOps.autocontrast(image.crop((cx-96,cy-96,cx+96,cy+96))),(8,8))
        draw.text((212,30),'No point source passed configured threshold',fill='white')
    draw.text((4,202),row['location_id']+' '+row['capture_utc']+'  sun='+str(round(row['solar_altitude_deg'],2)),fill='white')
    sheet.save(destination / (row['id'] + '_review.png'))
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--samples',default='reports/archive_annotation/pilot_images.json')
    p.add_argument('--output',default='reports/archive_annotation/pilot')
    p.add_argument('--limit',type=int,default=0)
    args = p.parse_args()
    rows = json.loads(Path(args.samples).read_text(encoding='utf-8'))
    if args.limit: rows = rows[:args.limit]
    configs = camera_configs(); out = Path(args.output); out.mkdir(parents=True,exist_ok=True)
    counts = Counter(); total_candidates = 0; start=time.perf_counter()
    for i, row in enumerate(rows):
        dest=out/(row['id']+'.json')
        try:
            r=json.loads(dest.read_text(encoding='utf-8')) if dest.exists() else propose(row,configs,out)
            counts[r['status']]+=1; total_candidates+=len(r['candidates'])
        except Exception as e:
            r={'image':row['path'],'error':str(e),'training_authorized':False}
            dest.write_text(json.dumps(r,indent=2),encoding='utf-8');counts['error']+=1
        summary={'processed':i+1,'total':len(rows),'statuses':dict(counts),
            'point_source_proposals':total_candidates,'confirmed_stars':0,
            'training_index_modified':False,'seconds':time.perf_counter()-start}
        (out/'status.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
        print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    main()
