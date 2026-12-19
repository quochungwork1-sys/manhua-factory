"""Render the edit timeline with safe-fit motion, static blur, crossfades and word captions.

Audio must already have speed/pitch applied. Does not invent word timestamps.
Uses a 720x1280 motion intermediate for portrait source art, then final-resolution overlays.
"""
from pathlib import Path
import argparse,json,math,subprocess,wave,sys,os,time,unicodedata,shutil
import numpy as np
from PIL import Image,ImageFilter,ImageOps
from transitions import incoming,filter_options
from media_limits import raster_geometry
from render_recovery import camera_keys,render_scene
from motion_v12 import viewport as v12_viewport, canvas_size as v12_canvas_size, validate_pan as v12_validate_pan, is_v12, PAN_DIRECTIONS
sys.stdout.reconfigure(encoding='utf-8')

def caption_text(text):
    """Remove display punctuation without changing narration or word timing."""
    return ''.join(c for c in text if not unicodedata.category(c).startswith('P')).strip().upper()

def run(command,log=None,cwd=None):
    command=[str(x) for x in command]
    measured=bool(log and Path(command[0]).stem.lower()=='ffmpeg')
    started=time.time()
    if measured:
        progress=Path(str(log)+'.progress').resolve()
        progress.write_text('',encoding='utf-8')
        command[1:1]=['-progress',str(progress),'-nostats']
        Path(str(log)+'.started.json').write_text(json.dumps({'started':started,'frames':int(command[command.index('-frames:v')+1]) if '-frames:v' in command else None}),encoding='utf-8')
    p=subprocess.run([str(x) for x in command],cwd=cwd,capture_output=True,text=True,encoding='utf-8',errors='replace')
    if log:Path(log).write_text(p.stderr,encoding='utf-8')
    if measured:
        frames=int(command[command.index('-frames:v')+1]) if '-frames:v' in command else None
        Path(str(log)+'.timing.json').write_text(json.dumps({'started':started,'finished':time.time(),'seconds':time.time()-started,'frames':frames,'success':p.returncode==0}),encoding='utf-8')
    if p.returncode:raise RuntimeError(p.stderr[-6000:])
    return p

def wavwrite(path,samples):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,48000,0,'NONE','not compressed'))
        f.writeframes((np.clip(samples,-.99,.99)*32767).astype('<i2').tobytes())

def render_audio_mix(m, base, work, content_frames, fps, content_duration, sr=48000):
    """Mix speech, optional music and outro with bounded audio memory.

    Instead of keeping full-length float64 time, bed, voice, duck and mix
    arrays simultaneously, this uses a single float32 output buffer.  The
    WAV result is still 48-kHz mono 16-bit PCM, as before.
    """
    content_samples = content_frames * sr // fps
    total_samples = round(m['duration'] * sr)
    if total_samples < content_samples:
        raise ValueError('Audio duration is shorter than the content')
    total = np.zeros(total_samples, dtype=np.float32)

    if m.get('bgm_enabled', False):
        if not m.get('music'):
            raise ValueError('Explicit BGM enabled but no music file supplied')
        music_bytes = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', str(base / m['music']),
             '-ar', str(sr), '-ac', '1', '-f', 'f32le', 'pipe:1'],
            capture_output=True, check=True,
        ).stdout
        music = np.frombuffer(music_bytes, dtype='<f4')
        n = min(len(music), content_samples)
        total[:n] = music[:n] * float(m.get('music_gain', .12))
        del music, music_bytes

        # Merge speaking intervals: overlapping phrases duck the bed once,
        # matching the original duck[start:end] = .3 behaviour.
        intervals = []
        for phrase in m['phrases']:
            with wave.open(str(base / phrase['wav']), 'rb') as f:
                if f.getframerate() != sr:
                    raise ValueError('Phrase must be 48kHz')
                begin = round(phrase['start'] * sr)
                end = begin + f.getnframes()
            if begin < 0 or end > content_samples:
                raise ValueError('Voice phrase exceeds the content duration')
            intervals.append((begin, end))
        if intervals:
            ordered = sorted(intervals)
            begin, end = ordered[0]
            for next_begin, next_end in ordered[1:]:
                if next_begin <= end:
                    end = max(end, next_end)
                else:
                    total[begin:end] *= .3
                    begin, end = next_begin, next_end
            total[begin:end] *= .3

        # Apply fade-in/out in small blocks, not with a full-size time array.
        block = sr * 2
        for begin in range(0, content_samples, block):
            end = min(content_samples, begin + block)
            t = np.arange(begin, end, dtype=np.float32) / sr
            total[begin:end] *= np.minimum(t / .6, 1) * np.minimum(
                (content_duration - t) / .8, 1
            )

    # Add speech after ducking the music. Do not recompute word timing.
    for phrase in m['phrases']:
        with wave.open(str(base / phrase['wav']), 'rb') as f:
            if f.getframerate() != sr:
                raise ValueError('Phrase must be 48kHz')
            data = np.frombuffer(f.readframes(f.getnframes()), dtype='<i2')
        start = round(phrase['start'] * sr)
        end = start + len(data)
        if start < 0 or end > content_samples:
            raise ValueError('Voice phrase exceeds the content duration')
        total[start:end] += data.astype(np.float32) * (.92 / 32768)

    if m.get('outro'):
        outro_bytes = subprocess.run(
            ['ffmpeg', '-v', 'error', '-i', str(base / m['outro']),
             '-ar', str(sr), '-ac', '1', '-f', 'f32le', 'pipe:1'],
            capture_output=True, check=True,
        ).stdout
        outro = np.frombuffer(outro_bytes, dtype='<f4')
        n = min(total_samples - content_samples, len(outro))
        total[content_samples:content_samples + n] = outro[:n] * .8

    peak = float(np.max(np.abs(total))) if total_samples else 0.0
    if peak > .98:
        total *= .98 / peak
    wavwrite(work / 'mix.wav', total)


def ass_time(t):
    c=round(t*100)
    return f'{c//360000}:{c//6000%60:02}:{c//100%60:02}.{c%100:02}'

def camera_expression(keys,field,u,easing):
    def blend(a,b):
        q=f'min(max(({u}-{a["at"]})/{b["at"]-a["at"]},0),1)'
        if easing=='speed_ramp':q=f'({q}-sin(2*PI*{q})/(2*PI))'
        elif easing=='smooth':q=f'({q}*{q}*(3-2*{q}))'
        return f'({a[field]}+({b[field]}-{a[field]})*{q})'
    pieces=[blend(a,b) for a,b in zip(keys,keys[1:])]
    return pieces[0] if len(pieces)==1 else f'if(lt({u},{keys[1]["at"]}),{pieces[0]},{pieces[1]})'

def protect_camera(keys,region,fw,fh,cw,ch,view_w,view_h):
    """Keep an authored face/action rectangle visible throughout camera motion."""
    if not region:return None
    left,top,right,bottom=map(float,region)
    if not all(math.isfinite(v) for v in region) or not 0<=left<right<=1 or not 0<=top<bottom<=1:
        raise ValueError('Invalid protected subject region')
    cap=min(view_w/(fw*(right-left)),view_h/(fh*(bottom-top)))
    if cap<1-1e-6:raise ValueError('Protected subject cannot fit; choose contain or a wider source crop')
    for key in keys:key['scale']=min(key['scale'],cap)
    return [((cw-fw)/2+left*fw)/cw,((ch-fh)/2+top*fh)/ch,
            ((cw-fw)/2+right*fw)/cw,((ch-fh)/2+bottom*fh)/ch]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('timeline',type=Path)
    p.add_argument('--scenes-only',action='store_true')
    p.add_argument('--preview-only',action='store_true')
    a=p.parse_args()
    timeline=a.timeline.resolve();base=timeline.parent
    m=json.loads(timeline.read_text(encoding='utf-8'))
    out=base/m['output'];out.parent.mkdir(exist_ok=True,parents=True)
    work=Path(os.environ.get('CODEX_RENDER_CACHE',str(base/'intermediate')));work.mkdir(exist_ok=True,parents=True)
    W,H,FPS=m['width'],m['height'],m['fps']
    iw,ih=(720,1280) if W<H else (1280,720)
    safe_w,safe_h=(iw,iw*1.25) if W<H else (ih,ih)
    camera=m.get('camera',{})
    max_scale=float(camera.get('max_scale',1.2))
    scale_rate=float(camera.get('scale_rate',.1))
    if not math.isfinite(max_scale) or not 1<=max_scale<=1.6 or not math.isfinite(scale_rate) or not 0<scale_rate<=.5:
        raise ValueError('Invalid camera zoom/rate limits')
    cf=m.get('transition_frames',12);fade=cf/FPS
    effects=[]
    for entering in m['shots'][1:]:
        effect=incoming(entering,m.get('transition_policy','crossfade'))
        comp=entering.get('composition') if isinstance(entering.get('composition'),dict) else {}
        if is_v12(entering) and comp.get('transition_style')=='wipe' and effect.startswith('swipe_'):
            effect='wipe_'+effect[len('swipe_'):]
        effects.append(effect)
    counts=[round(.4*FPS) if effect!='fade' and m.get('motion_transition_seconds')==.4 else cf for effect in effects]
    N=m['content_frames'];D=N/FPS
    previous=0
    scenes=[];audit=[]
    for index,shot in enumerate(m['shots']):
        start,end=round(shot['start']*FPS),round(shot['end']*FPS)
        if start!=previous or end<=start:raise ValueError('Scenes must cover content contiguously')
        previous=end
        frames=end-start+(counts[index] if index<len(m['shots'])-1 else 0)
        seconds=frames/FPS
        comp=shot.get('composition') if isinstance(shot.get('composition'),dict) else {}
        v12=is_v12(shot)
        view=v12_viewport(iw,ih,comp) if v12 else None
        view_w,view_h=(view.width,view.height) if v12 else (iw,ih)
        view_left,view_top=(view.left,view.top) if v12 else (0,0)
        with Image.open(base/shot['image']) as source_image:
            src=ImageOps.exif_transpose(source_image).convert('RGB')
        cover=max(iw/src.width,ih/src.height)*1.2
        bg=src.resize((math.ceil(src.width*cover),math.ceil(src.height*cover)),Image.Resampling.LANCZOS)
        x=(bg.width-iw)//2;y=(bg.height-ih)//2
        bg=bg.crop((x,y,x+iw,y+ih)).filter(ImageFilter.GaussianBlur(15))
        bgfile=work/f'bg-{index:02}.png';bg.save(bgfile);bg.close()
        if v12 and shot.get('fit')!='safe_fill':
            raise ValueError('V12 foreground viewport is only allowed with fit=safe_fill')
        target_w,target_h=((view_w,view_h) if v12 else ((iw,ih) if shot.get('fit')=='safe_fill' and m.get('foreground_fit')=='full_frame' else (safe_w,safe_h)))
        scale=(min if shot.get('fit')=='contain' else max)(target_w/src.width,target_h/src.height)
        if shot.get('ending_cover'):
            # Keep the complete cover centered with margin even at maximum zoom.
            peak=max(k['scale'] for k in shot['keyframes'])
            scale=min(iw/src.width,ih/src.height)*.90/peak
        elif shot.get('fit')=='contain' and shot.get('protected_region')==[0,0,1,1]:
            peak=max(k['scale'] for k in shot['keyframes'])
            scale=min(iw/src.width,ih/src.height)*.94/peak
        rounding=math.floor if shot.get('fit')=='contain' else math.ceil
        fw,fh=max(2,rounding(src.width*scale/2)*2),max(2,rounding(src.height*scale/2)*2)
        # Large panoramas must pan all the way. Otherwise use a bounded zoom.
        requested=shot.get('motion','zoom_in')
        if shot.get('keyframes'):motion=requested
        elif fh>ih+2:motion='pan_up' if requested=='pan_up' else 'pan_down'
        elif fw>iw+2:motion='pan_right' if requested=='pan_right' else 'pan_left'
        else:motion='zoom_out' if requested=='zoom_out' else 'zoom_in'
        d=(frames-1)/FPS
        zmax=1+min(max_scale-1,d*scale_rate)
        progress=f'min(t/{max(.001,d)},1)'
        if motion=='zoom_in':z=f'(1+{zmax-1}*{progress})'
        elif motion=='zoom_out':z=f'({zmax}-{zmax-1}*{progress})'
        else:z='1'
        fx,fy=shot.get('focus',[.5,.5])
        first,last=(1,zmax) if motion!='zoom_out' else (zmax,1)
        if motion in ['pan_up','pan_down']:first=last=1
        if motion in ['pan_left','pan_right']:first=last=1
        keys=shot.get('keyframes') or [{'at':0,'scale':first,'x':fx,'y':0 if motion=='pan_down' else 1 if motion=='pan_up' else fy},{'at':1,'scale':last,'x':0 if motion=='pan_left' else 1 if motion=='pan_right' else fx,'y':1 if motion=='pan_down' else 0 if motion=='pan_up' else fy}]
        if motion in ['pan_left','pan_right'] and not shot.get('keyframes'):keys[0]['x']=1 if motion=='pan_left' else 0
        keys=camera_keys(keys,max_scale)
        if len(keys) not in [2,3] or keys[0]['at']!=0 or keys[-1]['at']!=1:raise ValueError('Camera requires 2–3 endpoint keys')
        for k in keys:
            if not 1<=k['scale']<=max_scale or not 0<=k['x']<=1 or not 0<=k['y']<=1:raise ValueError('Camera key outside safe range')
        for k1,k2 in zip(keys,keys[1:]):
            if k2['at']<=k1['at']:raise ValueError('Camera key times must increase')
        # Preserve the requested end for zoom-out and start for zoom-in on short
        # shots; don't ask the user to repair technical timing after TTS.
        for _ in range(3):
            for k1,k2 in zip(keys,keys[1:]):
                allowed=max(.001,d*(k2['at']-k1['at']))*scale_rate
                if k2['scale']-k1['scale']>allowed:k2['scale']=k1['scale']+allowed
                elif k1['scale']-k2['scale']>allowed:k1['scale']=k2['scale']+allowed
        easing=shot.get('easing','speed_ramp')
        dest=work/f'scene-{index:02}.mp4'
        signature=json.dumps({'shot':{k:v for k,v in shot.items() if k!='transition_in'},'frames':frames,'src_mtime':(base/shot['image']).stat().st_mtime,'version':(12 if v12 else 8),'easing':easing,'camera':camera,**({'foreground_fit':'full_frame'} if m.get('foreground_fit')=='full_frame' else {})})
        sigfile=dest.with_suffix('.json')
        needs_render=not(dest.is_file() and dest.stat().st_size>0 and sigfile.exists() and sigfile.read_text()==signature)
        fgfile=work/f'fg-{index:02}.png'
        # Match canvas/output aspect exactly; base zoom permits full pan traversal
        # while preserving subpixel precision and a separately static background.
        unit_w,unit_h=(9,16) if iw<ih else (16,9)
        units=math.ceil(max(fw/unit_w,fh/unit_h,iw/unit_w,ih/unit_h))
        cw,ch=(v12_canvas_size(view,fw,fh) if v12 else (unit_w*units,unit_h*units))
        # raster_geometry may downscale very large source panels to stay within
        # memory limits. V12 camera coordinates must use ACTUAL raster pixels.
        v12_raster=raster_geometry(cw,ch,fw,fh) if v12 else None
        if v12 and shot.get('protected_region') and motion in PAN_DIRECTIONS:
            raise ValueError('V12 edge pan must not use a continuous protected_region that locks A->B traversal; QC subject visibility at each cue instead')
        original_scales=[k['scale'] for k in keys]
        protected=protect_camera(keys,shot.get('protected_region'),fw,fh,cw,ch,view_w,view_h)
        if v12 and any(abs(k['scale']-o)>1e-6 for k,o in zip(keys,original_scales)):
            raise ValueError('V12 camera protected_region would silently change authored zoom scale')
        camera_qc=None
        if v12 and motion in PAN_DIRECTIONS:
            # The first frames of B are consumed by its transition_in.
            overlap=(counts[index-1]/FPS) if index>0 else 0
            readable=(end-start)/FPS-overlap
            camera_qc=v12_validate_pan(motion=motion,keys=keys,easing=easing,
                fw=fw,fh=fh,view=view,seconds=readable,
                max_viewports_per_second=float(comp.get('max_pan_vps',.60)))
        if needs_render:
            rw,rh,rw_fg,rh_fg=(v12_raster if v12 else raster_geometry(cw,ch,fw,fh))
            with Image.new('RGBA',(rw,rh),(0,0,0,0)) as canvas:
                with src.convert('RGBA').resize((rw_fg,rh_fg),Image.Resampling.LANCZOS) as fg:
                    canvas.paste(fg,((rw-fg.width)//2,(rh-fg.height)//2))
                    canvas.save(fgfile)
        u=f'on/{max(1,frames-1)}'
        ze=camera_expression(keys,'scale',u,easing);xe=camera_expression(keys,'x',u,easing);ye=camera_expression(keys,'y',u,easing)
        camera_x=f'(iw-iw/zoom)*{xe}';camera_y=f'(ih-ih/zoom)*{ye}'
        if v12:
            # Pan across the REAL foreground, not across transparent padding.
            # FFmpeg iw/ih are source-canvas dimensions; zoom contains cw/view_w.
            render_cw,render_ch,render_fw,render_fh=v12_raster
            pad_x=(render_cw-render_fw)/2;pad_y=(render_ch-render_fh)/2
            camera_x=f'({pad_x}+max(0,{render_fw}-iw/zoom)*{xe})'
            camera_y=f'({pad_y}+max(0,{render_fh}-ih/zoom)*{ye})'
            if motion in ('zoom_in','zoom_out') and comp.get('anchor') is not None:
                anchor=comp['anchor']
                if not isinstance(anchor,(list,tuple)) or len(anchor)!=2 or not all(type(t) in (float,int) and 0<=t<=1 for t in anchor):
                    raise ValueError('V12 zoom anchor must be [face_x,face_y] normalized to the CROPPED panel')
                ax,ay=anchor
                camera_x=f'max({pad_x},min({pad_x}+max(0,{render_fw}-iw/zoom),{pad_x}+{ax}*{render_fw}-iw/(2*zoom)))'
                camera_y=f'max({pad_y},min({pad_y}+max(0,{render_fh}-ih/zoom),{pad_y}+{ay}*{render_fh}-ih/(2*zoom)))'
        if protected:
            l,t,r,b=protected
            camera_x=f'max(0,min(iw-iw/zoom,min(iw*{l},max(iw*{r}-iw/zoom,{camera_x}))))'
            camera_y=f'max(0,min(ih-ih/zoom,min(ih*{t},max(ih*{b}-ih/zoom,{camera_y}))))'
        ratio=(v12_raster[0]/view_w) if v12 else (cw/view_w)
        filters=f"[1:v]format=rgba,zoompan=z='({ratio})*{ze}':x='{camera_x}':y='{camera_y}':d={frames}:s={view_w}x{view_h}:fps={FPS},format=rgba,setsar=1[fg];[0:v][fg]overlay={view_left}:{view_top}:shortest=1,format=yuv420p[v]"
        input_args=['-i',fgfile]
        if needs_render:
            render_scene(run,['ffmpeg','-v','error','-y','-filter_complex_threads','1','-loop','1','-framerate',FPS,'-i',bgfile,*input_args,'-filter_complex',filters,'-map','[v]','-an','-frames:v',frames,'-r',FPS,'-c:v','libx264','-threads','4','-preset','ultrafast','-crf','17','-pix_fmt','yuv420p',dest],work/f'scene-{index:02}.log',[bgfile,fgfile])
            sigfile.write_text(signature)
        audit.append({'scene':index+1,'start':start/FPS,'end':end/FPS,'motion':motion,
                      'fit':[fw,fh],'keyframes':keys,'easing':easing,'source':shot['image'],
                      **({'v12_view':[view_left,view_top,view_w,view_h], 'pan_qc':camera_qc}
                          if v12 else {})})
        scenes.append(dest)
        src.close()
        print(f'Scene {index+1}/{len(m["shots"])}: {motion}',flush=True)
    if previous!=N:raise ValueError('Content frame count mismatch')
    (base/'motion-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    if a.scenes_only:return
    # One transition per scene boundary; captions and logo stay above this layer.
    visual=work/'visual.mp4'
    transition_audit=[]
    for i in range(1,len(scenes)):
        effect=effects[i-1]
        duration=counts[i-1]/FPS
        offset=round(m['shots'][i]['start']*FPS)/FPS
        if duration<=0 or duration>m['shots'][i]['end']-m['shots'][i]['start']:raise ValueError('Transition must fit inside incoming shot; choose a longer shot or crossfade')
        transition_audit.append({'incoming_shot':i,'effect':effect,'start':offset,'duration':duration})
    (work/'transition-audit.json').write_text(json.dumps(transition_audit,indent=2),encoding='utf-8')
    if any(item['effect']!='fade' for item in transition_audit):
        from camera_transitions import graph as camera_graph,VERSION as transition_backend
        visual_inputs,fs,last=camera_graph(scenes,m['shots'],FPS,counts,iw,ih,[item['effect'] for item in transition_audit],work)
    else:
        transition_backend='crossfade'
        visual_inputs=scenes
        fs=[f'[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p[s{i}]' for i in range(len(scenes))]
        last='s0'
        for i,item in enumerate(transition_audit,1):
            label=f'x{i}'
            fs.append(f'[{last}][s{i}]xfade={filter_options("fade",fade,item["start"])}[{label}]')
            last=label
    cmd=['ffmpeg','-v','error','-y','-filter_complex_threads','1']
    for scene in visual_inputs:cmd+=['-threads','1','-i',scene]
    # Keep a filtergraph text file for diagnosis, but pass the graph directly
    # to FFmpeg. The old -filter_complex_script option is unavailable in some
    # bundled FFmpeg builds; -filter_complex works across supported versions.
    filter_graph=';'.join(fs)
    filterfile=work/'transitions.filter';filterfile.write_text(filter_graph,encoding='utf-8')
    visual_signature=json.dumps({'scenes':[s.with_suffix('.json').read_text() for s in scenes],'frames':N,'fade':cf,'transitions':transition_audit,'camera_backend':transition_backend,'version':3})
    visual_sig=work/'visual.signature.json'
    if not(visual.is_file() and visual.stat().st_size>0 and visual_sig.exists() and visual_sig.read_text()==visual_signature):
        run(cmd+['-filter_complex',filter_graph,'-map',f'[{last}]','-an','-frames:v',N,'-r',FPS,'-c:v','libx264','-threads','4','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',visual],work/'transitions.log')
        visual_sig.write_text(visual_signature)
    if a.preview_only:return
    # Voice only by default. Music requires an explicit opt-in.
    # Render audio from one bounded float32 buffer, not six float64 arrays.
    render_audio_mix(m, base, work, N, FPS, D)
    # Explicit word events, two outlines; uppercase preserves Vietnamese accents.
    words=json.loads((base/m['words']).read_text(encoding='utf-8'))
    from caption_theme import captions
    (work/'captions.ass').write_text(captions(words,m['caption'],W,H,FPS,D),encoding='utf-8-sig')
    inputs=['-i','visual.mp4']
    filters=f"[0:v]scale={W}:{H}:flags=lanczos,setsar=1[up];"
    video_count=1
    if m.get('logo'):
        logo_path=base/m['logo']
        logo=Image.open(logo_path).convert('RGBA')
        alpha_bounds=logo.getchannel('A').getbbox()
        if alpha_bounds:logo=logo.crop(alpha_bounds)
        # Size visible artwork, including upscaling small PNGs; retain source alpha.
        bounds=m.get('logo_box', [0.40, 0.14])
        factor=min(W*bounds[0]/logo.width,H*bounds[1]/logo.height)
        # Woacomic only: make the visible logo approximately match the red
        # reference rectangle (about 16% of frame width, 7.5% of height).
        # Keep the original PNG untouched and preserve its aspect ratio.
        # Other platforms continue using the standard logo_box calculation.
        if logo_path.name.casefold()=='logow.png':
            factor=min(W*0.16/logo.width,H*0.075/logo.height)
        logo=logo.resize((max(1,round(logo.width*factor)),max(1,round(logo.height*factor))),Image.Resampling.LANCZOS)
        logo.save(work/'logo.png');inputs+=['-loop','1','-i','logo.png'];video_count=2
        filters+=f"[up][1:v]overlay=x=W-w-{round(W*.035)}:y={round(H*.025)}:shortest=1[branded];[branded]"
    else:filters+='[up]'
    caption_fonts=(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts').as_posix().replace(':',r'\:')
    if os.environ.get('CODEX_FONT_DIR'):
        # Relative fonts avoid drive-letter escaping on destination computers.
        font_folder=work/'fonts';font_folder.mkdir(exist_ok=True)
        for font_file in Path(os.environ['CODEX_FONT_DIR']).glob('*.ttf'):
            shutil.copy2(font_file,font_folder/font_file.name)
        caption_fonts='fonts'
    filters+=f"ass=filename=captions.ass:fontsdir='{caption_fonts}',fps={FPS},format=yuv420p,setsar=1,settb=AVTB[content]"
    if m.get('outro'):
        outro_index=video_count;audio_index=video_count+1
        inputs+=['-i',base/m['outro'],'-i','mix.wav']
        filters+=f";[{outro_index}:v]fps={FPS},scale={W}:{H}:flags=lanczos,setsar=1,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={m['outro_frames']},setpts=PTS-STARTPTS,settb=AVTB,format=yuv420p[outro];[content][outro]concat=n=2:v=1:a=0[combined]"
    else:
        inputs+=['-i','mix.wav'];audio_index=video_count;filters+=';[content]null[combined]'
    filters+=f";[combined]fps={FPS},tpad=stop_mode=clone:stop_duration=0.05,trim=end_frame={round(m['duration']*FPS)},setpts=N/({FPS}*TB)[v]"
    temporary=out.with_name(out.stem+'.partial.mp4')
    run(['ffmpeg','-hide_banner','-y','-filter_complex_threads','1',*inputs,'-filter_complex',filters,'-map','[v]','-map',f'{audio_index}:a:0','-frames:v',round(m['duration']*FPS),'-t',m['duration'],'-r',FPS,'-c:v','libx264','-threads','6','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',temporary],work/'final.render.log',cwd=work)
    from output_publish import publish
    publish(temporary,out)
    info=json.loads(run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',out]).stdout)
    v=next(s for s in info['streams'] if s['codec_type']=='video')
    assert (v['width'],v['height'],int(v['nb_frames']))==(W,H,round(m['duration']*FPS)),v
    assert abs(float(info['format']['duration'])-m['duration'])<.05
    (work/'final.probe.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print('DONE',out,flush=True)

if __name__=='__main__':main()
