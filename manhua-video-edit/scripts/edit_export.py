"""Render a timeline changed in the pre-export editor (timeline.json with an ``edit`` section).

Shots are cached by content, so moving or trimming one does not rebuild the
others. Untouched shots use the same geometry and encoder settings as
edit_render; that file stays the only renderer when the editor is off.
"""
from pathlib import Path
import argparse,hashlib,json,math,os,shutil,subprocess,time
from PIL import Image,ImageEnhance,ImageFilter
from edit_geometry import (base_size,canvas_size,frame_size,motion_at,transition_frames,END_SECONDS)
from edit_render import run,render_audio_mix,camera_expression
from media_limits import raster_geometry
from render_recovery import render_scene

VERSION=1
NO_WINDOW=getattr(subprocess,'CREATE_NO_WINDOW',0)


def atomic(path,value):
    temp=path.with_name(path.name+'.tmp');temp.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    for _ in range(20):
        try:os.replace(temp,path);return
        except OSError:time.sleep(.05)


class Progress:
    def __init__(self,work,total):self.path=work/'edit-progress.json';self.total=total
    def __call__(self,step,done):
        atomic(self.path,{'buoc':step,'phan':round(min(1,done/self.total),4),'luc':time.time()})


def background(src,iw,ih):
    cover=max(iw/src.width,ih/src.height)*1.2
    bg=src.resize((math.ceil(src.width*cover),math.ceil(src.height*cover)),Image.Resampling.LANCZOS)
    x=(bg.width-iw)//2;y=(bg.height-ih)//2
    return bg.crop((x,y,x+iw,y+ih)).filter(ImageFilter.GaussianBlur(15))


def pose(image,back,m):
    """Same order as the editor canvas: move, rotate, scale around the centre."""
    w,h=image.size;s=m.get('s',1);dx=m.get('x',0)*w;dy=m.get('y',0)*h;r=m.get('r',0)
    if s!=1 or dx or dy or r:
        c,d=math.cos(r)/s,math.sin(r)/s;cx,cy=w/2,h/2
        coeffs=(c,d,cx-c*(cx+dx)-d*(cy+dy),-d,c,cy+d*(cx+dx)-c*(cy+dy))
        moved=image.transform((w,h),Image.Transform.AFFINE,coeffs,Image.Resampling.BILINEAR)
        mask=Image.new('L',(w,h),255).transform((w,h),Image.Transform.AFFINE,coeffs,Image.Resampling.BILINEAR)
        image=Image.composite(moved,back,mask)
    if m.get('f'):image=Image.blend(image,Image.new('RGB',(w,h),'white'),min(1,m['f']))
    return image


def add_motion(raw,target,shot,frames,fps,bg,log):
    """Re-encode one shot, changing only the frames the entrance/exit touches."""
    w,h=bg.size;size=w*h*3;back=ImageEnhance.Brightness(bg).enhance(.6)
    with Path(log).open('wb') as err:
        dec=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-i',str(raw),'-an','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],stdout=subprocess.PIPE,stderr=err,bufsize=size,creationflags=NO_WINDOW)
        enc=subprocess.Popen(['ffmpeg','-v','error','-nostdin','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{h}','-r',str(fps),'-i','pipe:0','-an','-c:v','libx264','-threads','4','-preset','ultrafast','-crf','17','-pix_fmt','yuv420p',str(target)],stdin=subprocess.PIPE,stderr=err,bufsize=size,creationflags=NO_WINDOW)
        try:
            for n in range(frames):
                data=dec.stdout.read(size)
                if len(data)!=size:raise RuntimeError('Thiếu khung hình khi dựng motion; xem '+str(log))
                m=motion_at(shot,n,shot['f'],fps)
                if m:data=pose(Image.frombytes('RGB',(w,h),data),back,m).tobytes()
                enc.stdin.write(data)
            enc.stdin.close();dec.stdout.close()
            if enc.wait() or dec.wait():raise RuntimeError('FFmpeg lỗi khi dựng motion; xem '+str(log))
        finally:
            for p in (dec,enc):
                if p.poll() is None:p.kill();p.wait()


def shot_signature(shot,image,frames,size):
    keep={k:shot.get(k) for k in ('fit','fitk','full','cam','prot','nhip','k','mv')}
    return hashlib.sha256(json.dumps([VERSION,keep,shot['f'],frames,size,hashlib.sha256(Path(image).read_bytes()).hexdigest()],sort_keys=True).encode()).hexdigest()[:20]


def render_shot(shot,image,frames,fps,work,log):
    size=shot['size'];iw,ih=size
    name=shot_signature(shot,image,frames,size);dest=work/f'canh-{name}.mp4'
    if dest.is_file() and dest.stat().st_size>0:return dest
    with Image.open(image) as opened:src=opened.convert('RGB')
    bg=background(src,iw,ih);bgfile=work/'nen.png';bg.save(bgfile)
    fw,fh=base_size(shot,src.width,src.height,iw,ih);cw,ch=canvas_size(fw,fh,iw,ih)
    rw,rh,rfw,rfh=raster_geometry(cw,ch,fw,fh);fgfile=work/'hinh.png'
    with Image.new('RGBA',(rw,rh),(0,0,0,0)) as canvas:
        with src.convert('RGBA').resize((rfw,rfh),Image.Resampling.LANCZOS) as fg:canvas.paste(fg,((rw-fg.width)//2,(rh-fg.height)//2))
        canvas.save(fgfile)
    limit=max(1,9.99*iw/cw)
    for key in shot['k']:key['s']=min(key['s'],limit)
    u=f'on/{max(1,frames-1)}'
    ze,xe,ye=(camera_expression(shot['k'],f,u,shot['nhip']) for f in ('s','x','y'))
    if shot['cam']=='goc':
        x=f'(iw-iw/zoom)*{xe}';y=f'(ih-ih/zoom)*{ye}'
        if shot.get('prot'):
            l,t,r,b=shot['prot'];l,r=(((cw-fw)/2+v*fw)/cw for v in (l,r));t,b=(((ch-fh)/2+v*fh)/ch for v in (t,b))
            x=f'max(0,min(iw-iw/zoom,min(iw*{l},max(iw*{r}-iw/zoom,{x}))))';y=f'max(0,min(ih-ih/zoom,min(ih*{t},max(ih*{b}-ih/zoom,{y}))))'
    else:
        px,py=(rw-rfw)/2,(rh-rfh)/2
        x=f'({px}+max(0,{rfw}-iw/zoom)*{xe}+min(0,{rfw}-iw/zoom)/2)';y=f'({py}+max(0,{rfh}-ih/zoom)*{ye}+min(0,{rfh}-ih/zoom)/2)'
    filters=(f"[1:v]format=rgba,zoompan=z='({cw/iw})*{ze}':x='{x}':y='{y}':d={frames}:s={iw}x{ih}:fps={fps},format=rgba,setsar=1[fg];"
             f"[0:v][fg]overlay=0:0:shortest=1,format=yuv420p[v]")
    moving=(shot.get('mv') or ['khong','khong'])!=['khong','khong']
    temp=work/f'canh-{name}.partial.mp4';raw=work/f'canh-{name}.tho.mp4' if moving else temp
    render_scene(run,['ffmpeg','-v','error','-y','-filter_complex_threads','1','-loop','1','-framerate',fps,'-i',bgfile,'-i',fgfile,'-filter_complex',filters,'-map','[v]','-an','-frames:v',frames,'-r',fps,'-c:v','libx264','-threads','4','-preset','ultrafast','-crf','10' if moving else '17','-pix_fmt','yuv420p',raw],log,[bgfile,fgfile])
    if moving:
        add_motion(raw,temp,shot,frames,fps,bg,str(log)+'.motion.txt');raw.unlink(missing_ok=True)
    src.close();bg.close();os.replace(temp,dest)
    return dest


def build_visual(shots,scenes,fps,size,ending,work,report):
    from camera_transitions import segment
    iw,ih=size;counts=[transition_frames(shots,i,fps) for i in range(len(shots))]
    last=shots[-1];tail=0 if ending=='cat' else max(2,min(round(END_SECONDS*fps),last['f']-counts[-1]))
    black=None
    if counts[0] or tail:
        black=work/'den.mp4'
        if not black.is_file():
            temp=work/'den.partial.mp4'
            run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'color=black:s={iw}x{ih}:r={fps}','-frames:v',fps*2,'-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p',temp]);os.replace(temp,black)
    inputs=[];filters=[];labels=[];order=[]
    def add(path,begin=None,end=None):
        n=len(inputs);inputs.append(path);trim='' if begin is None else f'trim=start_frame={begin}:end_frame={end},'
        filters.append(f'[{n}:v]{trim}setpts=PTS-STARTPTS,settb=AVTB[p{n}]');labels.append(f'[p{n}]');order.append([Path(path).name,begin,end])
    for i,shot in enumerate(shots):
        if counts[i]:
            edge=work/f'noi-{i:03}.mp4'
            segment(scenes[i-1] if i else black,scenes[i],shots[i-1]['f'] if i else 0,counts[i],iw,ih,fps,shot['tr'],edge);add(edge)
            order.append(edge.with_suffix('.signature').read_text(encoding='utf-8'))
        stop=shot['f']-(tail if i==len(shots)-1 else 0)
        if stop>counts[i]:add(scenes[i],counts[i],stop)
        report('Nối các cảnh',i+1)
    if tail:
        edge=work/'noi-ket.mp4';segment(scenes[-1],black,last['f']-tail,tail,iw,ih,fps,ending,edge);add(edge)
        order.append(edge.with_suffix('.signature').read_text(encoding='utf-8'))
    visual=work/'visual.mp4';total=sum(s['f'] for s in shots)
    signature=json.dumps([VERSION,order,total]);sigfile=work/'visual.edit.json'
    if not(visual.is_file() and sigfile.is_file() and sigfile.read_text(encoding='utf-8')==signature):
        sigfile.unlink(missing_ok=True);command=['ffmpeg','-v','error','-y','-filter_complex_threads','1']
        for path in inputs:command+=['-threads','1','-i',path]
        filters.append(''.join(labels)+f'concat=n={len(labels)}:v=1:a=0[v]')
        run(command+['-filter_complex',';'.join(filters),'-map','[v]','-an','-frames:v',total,'-r',fps,'-c:v','libx264','-threads','4','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',visual],work/'transitions.log')
        sigfile.write_text(signature,encoding='utf-8')
    return visual


def prepared_logo(path,W,H,bounds):
    """Same sizing rules as edit_render; shared with the editor's preview."""
    with Image.open(path) as opened:logo=opened.convert('RGBA')
    box=logo.getchannel('A').getbbox()
    if box:logo=logo.crop(box)
    factor=min(W*bounds[0]/logo.width,H*bounds[1]/logo.height)
    if Path(path).name.casefold()=='logow.png':factor=min(W*.16/logo.width,H*.075/logo.height)
    return logo.resize((max(1,round(logo.width*factor)),max(1,round(logo.height*factor))),Image.Resampling.LANCZOS)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('timeline',type=Path);p.add_argument('--scenes-only',action='store_true');a=p.parse_args()
    timeline=a.timeline.resolve();base=timeline.parent;m=json.loads(timeline.read_text(encoding='utf-8'));edit=m['edit']
    W,H,fps=m['width'],m['height'],m['fps'];size=frame_size(W,H);shots=edit['shots'];N=m['content_frames']
    if sum(s['f'] for s in shots)!=N:raise ValueError('Content frame count mismatch')
    work=Path(os.environ.get('CODEX_RENDER_CACHE',str(base/'intermediate')));work.mkdir(exist_ok=True,parents=True)
    report=Progress(work,len(shots)*2+6);scenes=[]
    for i,shot in enumerate(shots):
        shot['size']=size
        frames=shot['f']+(transition_frames(shots,i+1,fps) if i+1<len(shots) else 0)
        scenes.append(render_shot(shot,base/shot['image'],frames,fps,work,work/f'scene-{i:02}.log'))
        report('Dựng cảnh',i+1);print(f'Scene {i+1}/{len(shots)}',flush=True)
    if a.scenes_only:return
    build_visual(shots,scenes,fps,size,edit.get('ending','cat'),work,lambda step,n:report(step,len(shots)+n))
    report('Ghép chữ và giọng',len(shots)*2+1)
    render_audio_mix(m,base,work,N,fps,N/fps)
    from caption_theme import captions
    words=json.loads((base/m['words']).read_text(encoding='utf-8'))
    (work/'captions.ass').write_text(captions(words,m['caption'],W,H,fps,N/fps),encoding='utf-8-sig')
    inputs=['-i','visual.mp4'];filters=f'[0:v]scale={W}:{H}:flags=lanczos,setsar=1[up];';audio=1
    if m.get('logo') and edit.get('logo',{}).get('on',True):
        logo=prepared_logo(base/m['logo'],W,H,m.get('logo_box',[.40,.14]));logo.save(work/'logo.png')
        x,y=edit['logo']['x']*W-logo.width/2,edit['logo']['y']*H-logo.height/2
        inputs+=['-loop','1','-i','logo.png'];audio=2
        filters+=f'[up][1:v]overlay=x={round(x)}:y={round(y)}:shortest=1[branded];[branded]'
    else:filters+='[up]'
    fonts=(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts').as_posix().replace(':',r'\:')
    if os.environ.get('CODEX_FONT_DIR'):
        (work/'fonts').mkdir(exist_ok=True)
        for f in Path(os.environ['CODEX_FONT_DIR']).glob('*.ttf'):shutil.copy2(f,work/'fonts'/f.name)
        fonts='fonts'
    filters+=f"ass=filename=captions.ass:fontsdir='{fonts}',fps={fps},format=yuv420p,setsar=1,tpad=stop_mode=clone:stop_duration=0.05,trim=end_frame={N},setpts=N/({fps}*TB)[v]"
    out=base/m['output'];out.parent.mkdir(parents=True,exist_ok=True);temporary=out.with_name(out.stem+'.partial.mp4')
    run(['ffmpeg','-hide_banner','-y','-filter_complex_threads','1',*inputs,'-i','mix.wav','-filter_complex',filters,'-map','[v]','-map',f'{audio}:a:0','-frames:v',N,'-t',N/fps,'-r',fps,'-c:v','libx264','-threads','6','-preset','veryfast','-crf','19','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart',temporary],work/'final.render.log',cwd=work)
    from output_publish import publish
    publish(temporary,out);report('Kiểm file MP4',len(shots)*2+6);print('DONE',out,flush=True)


if __name__=='__main__':main()
