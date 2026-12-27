"""Render an English evidence-based demo; original pixels and saved real matches.

Animation is a visualization of recorded results, not a live runtime capture.
No synthetic star positions or geographic reference are used as model input.
"""
import json,math,subprocess,wave,hashlib,shutil
from pathlib import Path
import numpy as np
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[2];OUT=Path(__file__).resolve().parent
W,H,FPS,DURATION=1280,720,24,88
BG=(11,14,17);PANEL=(19,26,30);FG=(238,244,241);MUTED=(157,174,168);ACCENT=(151,239,210)
FONT=Path('C:/Windows/Fonts/segoeui.ttf');BOLD=Path('C:/Windows/Fonts/seguisb.ttf')
@lru_cache(maxsize=64)
def font(size,bold=False):return ImageFont.truetype(str(BOLD if bold else FONT),size)
FONTS={n:font(n) for n in (14,16,18,20,22,26,32,40,52,68)}
def text(draw,xy,s,size=22,fill=FG,bold=False):draw.text(xy,s,font=font(size,bold),fill=fill)
def ease(v):v=max(0,min(1,v));return v*v*(3-2*v)
def lines(draw,s,width,size=22):
    words=s.split();out=[];current=''
    for word in words:
        candidate=(current+' '+word).strip()
        if draw.textlength(candidate,font=FONTS[size])>width and current:out.append(current);current=word
        else:current=candidate
    return out+[current] if current else out
def paragraph(draw,xy,s,width=600,size=22,fill=MUTED):
    x,y=xy
    for line in lines(draw,s,width,size):text(draw,(x,y),line,size,fill);y+=size*1.45
    return y

solution=json.loads((ROOT/'navigation_runs/834c3021f5cd4a61a442d47100b820f6/solution.json').read_text(encoding='utf-8'))
photo_path=ROOT/'navigation_runs/834c3021f5cd4a61a442d47100b820f6/working.png'
with Image.open(photo_path) as im:PHOTO=im.convert('RGB');NATIVE_SIZE=im.size
PHOTO.thumbnail((1600,1200),Image.Resampling.LANCZOS)
stars=solution['plate']['stars'];stars=sorted(stars,key=lambda s:(s['y'],s['x']))
log=Path('C:/Codex/zenith-fix/runs/replay_v9_shape/metrics.jsonl')
metrics=[json.loads(line) for line in log.read_text(encoding='utf-8').splitlines() if line.strip()]
metrics=[r for r in metrics if 'loss' in r and 'step' in r]
world=json.loads((ROOT/'web_navigation/world.json').read_text(encoding='utf-8'))
SCRIPT=json.loads((OUT/'script.json').read_text(encoding='utf-8'))

def photo_panel(frame,rect,progress=0,zoom=1,markers=True):
    x,y,w,h=map(int,rect);draw=ImageDraw.Draw(frame)
    scale=min(w/PHOTO.width,h/PHOTO.height)*zoom
    nw,nh=int(PHOTO.width*scale),int(PHOTO.height*scale)
    picture=PHOTO.resize((nw,nh),Image.Resampling.LANCZOS)
    canvas=Image.new('RGB',(w,h),(5,9,13));px,py=(w-nw)//2,(h-nh)//2;canvas.paste(picture,(px,py))
    cd=ImageDraw.Draw(canvas)
    if markers:
        for s in stars[:int(len(stars)*progress)]:
            a,b=px+s['x']*PHOTO.width/NATIVE_SIZE[0]*scale,py+s['y']*PHOTO.height/NATIVE_SIZE[1]*scale
            cd.ellipse((a-3,b-3,a+3,b+3),outline=ACCENT,width=1)
    frame.paste(canvas,(x,y));draw.rounded_rectangle((x,y,x+w,y+h),radius=12,outline=(55,73,66),width=1)

def chart(draw,t):
    box=(70,300,770,535);draw.rounded_rectangle(box,14,fill=PANEL,outline=(45,61,55))
    count=max(2,min(len(metrics),int(len(metrics)*ease(t))))
    chosen=metrics[:count];vals=np.log10(np.maximum([r['loss'] for r in metrics],1e-8));low,high=np.percentile(vals,[1,99])
    for f in (0,.5,1):
        y=330+f*165;draw.line((95,y,745,y),fill=(43,55,50));text(draw,(98,y-20),f'{10**(high-f*(high-low)):.2g}',14,MUTED)
    # Actual recorded step losses; subsample for legibility without fabricating a trend.
    points=[]
    for i in np.linspace(0,count-1,min(count,180)).astype(int):
        x=95+650*i/max(1,len(metrics)-1);y=330+165*(high-np.clip(vals[i],low,high))/max(.001,high-low);points.append((x,y))
    draw.line(points,fill=ACCENT,width=2)
    text(draw,(95,510),'Recorded loss · logarithmic scale',14,MUTED)

def map_panel(frame,t):
    d=ImageDraw.Draw(frame);x0,y0,x1,y1=70,180,850,560
    d.rounded_rectangle((x0,y0,x1,y1),16,fill=(11,24,29),outline=(53,78,68))
    # A regional zoom of genuine Natural Earth boundaries, centred on the computed point.
    lon,lat=solution['longitude'],solution['latitude'];span=12-6*ease(t/8)
    def xy(p):return ((p[0]-lon)*math.cos(math.radians(lat))/span*600+460,370-(p[1]-lat)/span*600)
    layer=Image.new('RGB',(780,380),(11,24,29));ld=ImageDraw.Draw(layer)
    for longitude in range(-180,181):
        xx,_=xy((longitude,lat));ld.line((xx-x0,0,xx-x0,380),fill=(27,44,47))
    for latitude in range(-80,81):
        _,yy=xy((lon,latitude));ld.line((0,yy-y0,780,yy-y0),fill=(27,44,47))
    for feature in world['features']:
        geom=feature['geometry'];polys=[geom['coordinates']] if geom['type']=='Polygon' else geom['coordinates'] if geom['type']=='MultiPolygon' else []
        for poly in polys:
            pts=[(xy(p)[0]-x0,xy(p)[1]-y0) for p in poly[0]]
            if len(pts)>2:ld.polygon(pts,fill=(31,54,51),outline=(75,105,90))
    frame.paste(layer,(x0,y0));d=ImageDraw.Draw(frame)
    radius=float(solution.get('estimated_radius_m') or 0)/1000
    if radius:
        ry=radius/111.2/span*600;rx=ry
        # Conditional illustrative bound from the saved solution; never a fabricated tight radius.
        overlay=Image.new('RGBA',(W,H),(0,0,0,0));od=ImageDraw.Draw(overlay)
        od.ellipse((460-rx,370-ry,460+rx,370+ry),fill=(*ACCENT,30),outline=(*ACCENT,230),width=3)
        frame.paste(overlay,(0,0),overlay)
    pulse=7+2*math.sin(t*2);d.ellipse((460-pulse,370-pulse,460+pulse,370+pulse),fill=ACCENT,outline=(255,255,255),width=2)
    text(d,(90,195),'PRELIMINARY POSITION',14,ACCENT,True)
    text(d,(90,530),'Natural Earth boundaries · offline map',14,MUTED)

def frame_at(t):
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im);chapter=min(3,int(t//22));local=t-chapter*22
    text(d,(60,30),'ZENITH FIX',20,FG,True);text(d,(1000,33),'STARS. TIME. NO GPS.',14,ACCENT)
    d.line((60,70,1220,70),fill=(42,56,49))
    if chapter==0:
        text(d,(70,140),'YOUR OWN MODEL.',16,ACCENT,True)
        text(d,(70,190),'Find your place.',52,FG,True);text(d,(70,258),'Follow the stars.',52,ACCENT,True)
        paragraph(d,(74,350),'A custom star detector. Real sky photographs. Astronomical catalogue verification.',490,22)
        text(d,(74,480),'118,913',40,FG,True);text(d,(74,536),'trainable parameters in our compact U-Net',16,MUTED)
        photo_panel(im,(640,135,570,430),ease(local/18),1+.04*ease(local/20))
        d=ImageDraw.Draw(im);text(d,(660,581),'Real phone photograph · recorded star matches',14,MUTED)
    elif chapter==1:
        text(d,(70,110),'BUILT & TRAINED FROM SCRATCH',16,ACCENT,True)
        text(d,(70,150),'We trained the detector.',40,FG,True)
        paragraph(d,(72,218),'PyTorch · CUDA mixed precision · overlapping full-resolution tiles',1050,22)
        chart(d,local/19)
        r=metrics[min(len(metrics)-1,max(0,int(len(metrics)*ease(local/19))-1))]
        text(d,(850,300),'512 × 512',32,ACCENT,True);text(d,(850,350),'training tiles',18,MUTED)
        text(d,(850,412),'STEP '+str(r['step']),26,FG,True);text(d,(850,452),'Loss '+format(r['loss'],'.5f'),22,MUTED)
        text(d,(72,574),'Unknown pixels are ignored. Recorded training visualization — not live.',16,MUTED)
    elif chapter==2:
        text(d,(70,102),'INSIDE A REAL PHOTOGRAPH',16,ACCENT,True)
        text(d,(70,137),'Propose. Match. Verify.',32,FG,True)
        zoom=1+.22*math.sin(math.pi*min(1,local/18))
        progress=ease((local-3)/14)
        photo_panel(im,(70,195,780,390),progress,zoom)
        d=ImageDraw.Draw(im);text(d,(900,220),str(int(408*progress)),68,ACCENT,True)
        text(d,(900,310),'catalogue matches',18,FG);paragraph(d,(900,365),'Markers use verified coordinates from this saved real-photo result.',290,18)
        text(d,(900,520),'Not every bright pixel',16,MUTED);text(d,(900,545),'is a star.',16,MUTED)
        text(d,(72,596),'Recorded pipeline visualization. No synthetic stars added.',14,MUTED)
    else:
        text(d,(70,105),'ASTRONOMY → EARTH',16,ACCENT,True)
        map_panel(im,local);d=ImageDraw.Draw(im)
        text(d,(900,190),'PRELIMINARY',14,ACCENT,True)
        text(d,(900,230),f"{solution['latitude']:.4f}°",32,FG,True)
        text(d,(900,280),f"{solution['longitude']:.4f}°",32,FG,True)
        paragraph(d,(900,350),'Circle: conditional input-error envelope. Not validated geographic accuracy.',290,18)
        text(d,(900,465),'~19 km',40,ACCENT,True)
        text(d,(900,520),'known-photo reference error',16,MUTED)
        text(d,(72,580),'Calibration remains experimental. GPS is used only for external evaluation.',16,MUTED)
    # Sentence-level English captions, paced within each 22-second section.
    sentences=[s.strip()+'.' for s in SCRIPT[chapter].split('. ') if s.strip()]
    durations=np.array([len(s.split()) for s in sentences],float);boundaries=np.r_[0,np.cumsum(durations/durations.sum()*21)]
    index=min(len(sentences)-1,max(0,int(np.searchsorted(boundaries,local,side='right')-1)))
    caption=sentences[index].rstrip('.')+'.';caption_lines=lines(d,caption,1110,20)
    d.rectangle((0,635,W,H),fill=(6,10,12))
    yy=648 if len(caption_lines)>1 else 664
    for line in caption_lines:
        length=d.textlength(line,font=FONTS[20]);text(d,((W-length)/2,yy),line,20,FG);yy+=27
    d.rectangle((60,710,60+1160*t/DURATION,713),fill=ACCENT)
    return im


def main():
    audio=json.loads((OUT/'audio/manifest.json').read_text(encoding='utf-8'));waves=[Path(r['path']) for r in audio if r['path'].endswith('.wav')]
    joined=OUT/'narration-original.wav'
    with wave.open(str(joined),'wb') as out:
        for i,path in enumerate(waves):
            with wave.open(str(path),'rb') as w:
                if i==0:out.setparams(w.getparams())
                out.writeframes(w.readframes(w.getnframes()))
    ffmpeg=shutil.which('ffmpeg');output=OUT/'Zenith_Fix_English_Demo.mp4'
    silent=OUT/'demo-picture.mp4'
    command=[ffmpeg,'-y','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-',
             '-an','-c:v','libx264','-preset','veryfast','-crf','20','-threads','4','-pix_fmt','yuv420p',str(silent)]
    process=subprocess.Popen(command,stdin=subprocess.PIPE)
    for i in range(DURATION*FPS):
        image=frame_at(i/FPS)
        if i in (0,24*30,24*58,24*78):image.save(OUT/f'preview_{i//FPS:02d}.png')
        process.stdin.write(image.tobytes())
        if i%(FPS*11)==0:print(f'Rendering {i/FPS:.0f}/{DURATION}s',flush=True)
    process.stdin.close()
    if process.wait()!=0:raise RuntimeError('Video encoding failed')
    subprocess.run([ffmpeg,'-y','-v','error','-i',str(silent),'-i',str(joined),'-c:v','copy','-af','loudnorm=I=-16:TP=-1.5:LRA=11',
                    '-c:a','aac','-ar','48000','-b:a','192k','-map_metadata','-1','-movflags','+faststart','-t',str(DURATION),str(output)],check=True)
    credits='Zenith Fix English demo. Animation of recorded results, not a live screen recording.\nPhoto: John Velasco / Future; original source and evaluation provenance retained in project manifests.\nMap: Natural Earth public-domain boundaries.\nVoice: generated with Sound, English catalogue voice; no music.\nTraining graph: actual saved replay_v9_shape metrics.jsonl; not a new training run.\nStar markers: 408 saved catalogue-verified positions on the original phone frame.\nLocation: saved GPS-free solution. Conditional radius is not validated geographic accuracy.\n'
    (OUT/'CREDITS.txt').write_text(credits,encoding='utf-8')
    (OUT/'evidence.json').write_text(json.dumps({'video_sha256':hashlib.sha256(output.read_bytes()).hexdigest(),
        'working_photo_sha256':hashlib.sha256(photo_path.read_bytes()).hexdigest(),'training_log_sha256':hashlib.sha256(log.read_bytes()).hexdigest(),
        'verified_stars':len(stars),'duration_seconds':DURATION,'live_recording':False,'synthetic_stars':False,'music':False},indent=2),encoding='utf-8')
    print(output,output.stat().st_size,flush=True)


if __name__=='__main__':main()
