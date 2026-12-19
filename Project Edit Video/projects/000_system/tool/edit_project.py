"""Pre-export editor: the saved edit of one video and the timeline made from it. No UI.

projects/.../videos/<id>/edit/edit.json keeps the whole edit. timeline.json and
words.json are always generated from it. job.json and the task ZIP stay as they are.
"""
import copy,hashlib,io,json,math,shutil,sys,wave
from pathlib import Path
from storage import read,write,inside

SCHEMA=1
TRANSITIONS=('fade','zoom_in','zoom_out')+tuple(f'{a}_{b}' for a in ('swipe','wipe') for b in ('left','right','up','down','up_left','up_right','down_left','down_right'))
EDGES=('cat','fade','zoom_in','zoom_out')


def geometry(settings=None):
    """The renderer's geometry module, found through the installed skill folder."""
    if 'edit_geometry' not in sys.modules:
        if settings is None:
            from workspace import workspace_root
            settings=read(workspace_root(__file__)/'settings.json',{})
        sys.path.append(str(Path(settings['skill_root'])/'scripts'))
    import edit_geometry
    return edit_geometry


def folder(project):return Path(project)/'edit'
def edit_file(project):return folder(project)/'edit.json'
def seed_file(project):return Path(project)/'edit-seed/edit.json'
def load(project):return read(edit_file(project),None)
def save(project,data):write(edit_file(project),data)
def enabled(root):return bool(read(Path(root)/'settings.json',{}).get('edit_before_export',False))


def waiting(root):
    """The video now waiting for a person, or None."""
    state=read(Path(root)/'tool/cache/run_state.json',{})
    return state.get('edit_job') if state.get('status')=='waiting_edit' else None


# ---------- artwork ----------
def source_size(project,sources):
    from PIL import Image
    from image_sources import image_io_path
    width=height=0
    for raw in sources:
        with Image.open(image_io_path(Path(project)/raw)) as im:
            w,h=im.size
            if im.getexif().get(274) in {5,6,7,8}:w,h=h,w
        width=max(width,w);height+=h
    return width,height


def source_window(project,recipe):
    """Artwork around the authored crop, so it can be widened without loading a whole strip."""
    W,H=source_size(project,recipe['sources']);x,y,w,h=recipe['crop'];margin=round(h*.75)
    top=max(0,y-margin);bottom=min(H,y+h+margin)
    win=[0,top,W,bottom-top]
    return win,[x/W,(y-top)/win[3],w/W,h/win[3]]


def add_source(edit,project,recipe):
    win,crop=source_window(project,recipe)
    entry={'sources':list(recipe['sources']),'win':win,'gw':win[2],'gh':win[3]}
    key='n-'+hashlib.sha256(json.dumps([entry['sources'],win]).encode()).hexdigest()[:14]
    edit['nguon'][key]=entry
    return key,crop


def add_picture(project,data):
    """Store a picture chosen by the person; bounded so the edited ZIP stays small."""
    from PIL import Image,ImageOps
    with Image.open(io.BytesIO(data)) as opened:
        opened.seek(0)
        if opened.width*opened.height>80_000_000:raise ValueError('Ảnh quá lớn')
        im=ImageOps.exif_transpose(opened).convert('RGB')
    im.thumbnail((2160,3840));quality=92
    while True:
        buffer=io.BytesIO();im.save(buffer,'JPEG',quality=quality)
        if buffer.tell()<=int(2.5*1024**2):break
        if quality>60:quality-=10
        else:im.thumbnail((im.width*3//4,im.height*3//4))
    raw=buffer.getvalue();key='t-'+hashlib.sha256(raw).hexdigest()[:14]
    target=folder(project)/'anh'/(key+'.jpg');target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
    return key,{'file':key+'.jpg','gw':im.width,'gh':im.height}


def window_image(root,project,entry):
    from PIL import Image
    if entry.get('file'):
        with Image.open(inside(folder(project)/'anh'/entry['file'],project)) as im:return im.convert('RGB')
    from image_sources import source_crop
    return source_crop(project,{'sources':entry['sources'],'crop':entry['win']},Path(root)/'projects')


def crop_pixels(entry,crop):
    W,H=entry['gw'],entry['gh'];x,y=min(W-1,max(0,round(crop[0]*W))),min(H-1,max(0,round(crop[1]*H)))
    return x,y,max(1,min(W-x,round(crop[2]*W))),max(1,min(H-y,round(crop[3]*H)))


# ---------- create ----------
def pauses(project,index):
    ledger=read(Path(project)/'audio/speech-rhythm.json',{});head=f'{index}:'
    return {k[len(head):]:v for k,v in ledger.items() if k.startswith(head)}


def lines_from(project,rows,fps):
    result=[]
    for i,row in enumerate(rows):
        with wave.open(str(Path(project)/row['wav'])) as f:samples=f.getnframes()
        result.append({'id':f't{i}','text':row['text'],'doc':row['text'],'s':row.get('start',0),'d':samples/48000,'lech':0,'pos':None,
                       'w':[[w['text'],w['start'],w['end']] for w in row['words']],'wav':row['wav'].replace('\\','/'),'mau':samples,'nhip':pauses(project,i)})
    return result


def caption_base(timeline):
    cap=timeline['caption'];return {k:cap.get(k,v) for k,v in {'x':.5,'y':.745,'size':225,'black_outline':11,'outer_outline':14}.items()}


def logo_default(root,project,timeline,settings=None):
    """Centre of the stock logo position, as fractions of the frame."""
    if not timeline.get('logo'):return {'x':.75,'y':.048,'on':False}
    geometry(settings)
    from edit_export import prepared_logo
    W,H=timeline['width'],timeline['height'];logo=prepared_logo(timeline['logo'],W,H,timeline.get('logo_box',[.40,.14]))
    return {'x':(W-logo.width-round(W*.035)+logo.width/2)/W,'y':(round(H*.025)+logo.height/2)/H,'on':True}


def create(root,project,job,timeline,settings=None):
    """Machine-made starting point: the same picture the ordinary renderer would give."""
    g=geometry(settings);from_transitions=__import__('transitions')
    project=Path(project);fps=timeline['fps'];shots=timeline['shots'];edit={'schema':SCHEMA,'rev':0,'trang_thai':'cho','nguon':{},'lui':[],'loi':None}
    seconds=timeline.get('motion_transition_seconds');plain=timeline.get('transition_frames',12);canh=[];effects=['cat'];counts=[0]
    for shot in shots[1:]:
        effect=from_transitions.incoming(shot,timeline.get('transition_policy','crossfade'))
        comp=shot.get('composition')
        if isinstance(comp,dict) and comp.get('camera_mode')=='edge_pan_v12' and comp.get('transition_style')=='wipe' and effect.startswith('swipe_'):effect='wipe_'+effect[6:]
        effects.append(effect);counts.append(round(.4*fps) if effect!='fade' and seconds==.4 else plain)
    for i,(shot,authored) in enumerate(zip(shots,job['shots'])):
        f=round(shot['end']*fps)-round(shot['start']*fps);extra=counts[i+1] if i+1<len(shots) else 0
        if authored.get('recipe'):key,crop=add_source(edit,project,authored['recipe'])
        else:
            key,entry=add_picture(project,(project/shot['image']).read_bytes());edit['nguon'][key]=entry;crop=[0,0,1,1]
        x,y,w,h=crop_pixels(edit['nguon'][key],crop)
        canh.append({'id':f'c{i}','goc':i,'anh':key,'ten':(authored.get('subject') or authored.get('purpose') or f'Cảnh {i+1}')[:80],'d':f/fps,'crop':crop,
                     **g.effective(shot,w,h,f+extra,fps,timeline),'mv':['khong','khong'],'tr':effects[i],'td':counts[i]/fps if i else .4})
    base=caption_base(timeline)
    edit['S']={'canh':canh,'cuoi':'cat','cau':lines_from(project,timeline['phrases'],fps),
               'chu':{'x':base['x'],'y':base['y'],'c':base['size']},'logo':logo_default(root,project,timeline,settings)}
    edit.update(goc=copy.deepcopy(edit['S']),chu_goc=base,fps=fps)
    return edit


# ---------- checks ----------
def problems(S,fps=60):
    """Reasons a person must fix before exporting; same rules as the editor page."""
    out=[];total=sum(round(c['d']*fps) for c in S['canh'])/fps;order=sorted(range(len(S['cau'])),key=lambda i:S['cau'][i]['s'])
    for n,i in enumerate(order):
        c=S['cau'][i]
        if c['text'].strip()!=c['doc']:out.append((i,f'Câu {i+1} đã đổi chữ nhưng chưa đọc lại'))
        if n:
            p=S['cau'][order[n-1]];over=p['s']+p['d']-c['s']
            if over>.03:out.append((i,f'Câu {i+1} đè câu {order[n-1]+1} {over:.1f} giây'.replace('.',',')))
        if c['s']+c['d']>total+.02:out.append((i,f'Câu {i+1} dài quá cuối video {c["s"]+c["d"]-total:.1f} giây'.replace('.',',')))
    return out


def number(v,low,high):
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v):raise ValueError('Số không hợp lệ trong bản chỉnh')
    return min(high,max(low,v))


def clean(S,edit,fps=60):
    """Accept only known fields and safe ranges from the page or an imported ZIP."""
    g=geometry();result={'canh':[],'cau':[]}
    if not S.get('canh') or len(S['canh'])>400 or len(S.get('cau',[]))!=len(edit['goc']['cau']):raise ValueError('Bản chỉnh thiếu cảnh hoặc thiếu câu')
    for c in S['canh']:
        if c['anh'] not in edit['nguon']:raise ValueError('Cảnh dùng ảnh chưa có trong bản chỉnh')
        x,y,w,h=(number(v,0,1) for v in c['crop']);w=max(.01,min(w,1-x));h=max(.01,min(h,1-y))
        keys=[{'at':number(k['at'],0,1),'s':number(k['s'],.2,3),'x':number(k['x'],0,1),'y':number(k['y'],0,1)} for k in c['k']]
        if len(keys) not in (2,3) or keys[0]['at']!=0 or keys[-1]['at']!=1 or any(b['at']<=a['at'] for a,b in zip(keys,keys[1:])):raise ValueError('Máy quay cần 2–3 mốc từ đầu đến cuối cảnh')
        if c['tr'] not in ('cat',)+TRANSITIONS or c['nhip'] not in ('linear','smooth','speed_ramp') or c['cam'] not in ('goc','tay') or len(c['mv'])!=2 or any(m not in g.MOTIONS for m in c['mv']):raise ValueError('Hiệu ứng cảnh không hợp lệ')
        prot=[number(v,0,1) for v in c['prot']] if c.get('prot') and c['cam']=='goc' else None
        result['canh'].append({'id':str(c['id'])[:40],'goc':c['goc'] if type(c.get('goc')) is int else None,'anh':c['anh'],'ten':str(c.get('ten',''))[:80],
            'd':max(2,round(number(c['d'],0,600)*fps))/fps,'crop':[x,y,w,h],'fit':'contain' if c.get('fit')=='contain' else 'safe_fill','fitk':number(c['fitk'],.2,1) if c.get('fitk') else None,
            'full':bool(c.get('full',True)),'cam':c['cam'],'prot':prot,'nhip':c['nhip'],'k':keys,'mv':list(c['mv']),'tr':c['tr'],'td':number(c.get('td',.4),.1,2)})
    if result['canh'][0]['tr'] not in EDGES:result['canh'][0]['tr']='cat'
    if S.get('cuoi') not in EDGES:raise ValueError('Cách kết thúc không hợp lệ')
    place=lambda p:{'x':number(p['x'],0,1),'y':number(p['y'],0,1),'c':number(p['c'],10,600)}
    for i,c in enumerate(S['cau']):
        w=[[str(q[0])[:200],number(q[1],0,600),number(q[2],0,600)] for q in c['w']]
        if not w or len(c['text'])>3000:raise ValueError('Câu trống hoặc quá dài')
        result['cau'].append({'id':f't{i}','text':str(c['text']),'doc':str(c['doc']),'s':round(number(c['s'],0,3600)*fps)/fps,'d':number(c['d'],0,600),'lech':number(c.get('lech',0),-60,60),
            'pos':place(c['pos']) if c.get('pos') else None,'w':w,'wav':str(c['wav']),'mau':int(c['mau']),'nhip':{str(k)[:40]:number(v,0,2) for k,v in (c.get('nhip') or {}).items()}})
    result.update(cuoi=S['cuoi'],chu=place(S['chu']),logo={'x':number(S['logo']['x'],0,1),'y':number(S['logo']['y'],0,1),'on':bool(S['logo']['on'])})
    return result


# ---------- timeline ----------
def word_rows(S,fps):
    """Absolute caption words; a word never starts before the previous one ends."""
    words=[]
    for i,c in enumerate(S['cau']):
        for text,a,b in c['w']:
            item={'text':text,'start':a+c['s']+c['lech'],'end':b+c['s']+c['lech'],'phrase':i+1}
            if c['pos']:item['cap']={'x':c['pos']['x'],'y':c['pos']['y'],'size':c['pos']['c']}
            words.append(item)
    total=sum(round(c['d']*fps) for c in S['canh']);result=[];previous=0
    for w in sorted(words,key=lambda w:w['start']):
        a=max(previous,round(w['start']*fps));b=min(total,round(w['end']*fps))
        if b<=a:
            if a<total and w['end']>w['start'] and round(w['end']*fps)>=previous:b=a+1
            else:continue
        w.update(start=a/fps,end=b/fps);previous=b;result.append(w)
    return result


def apply(root,project,edit,timeline):
    """Write the crops, words.json and timeline.json described by an edit."""
    g=geometry();project=Path(project);S=edit['S'];fps=timeline['fps'];iw,ih=g.frame_size(timeline['width'],timeline['height'])
    shots=[];legacy=[];cursor=0;opened={}
    for c in S['canh']:
        entry=edit['nguon'][c['anh']];box=crop_pixels(entry,c['crop'])
        name='edit/crops/'+hashlib.sha256(json.dumps([c['anh'],box]).encode()).hexdigest()[:20]+'.png'
        if not (project/name).is_file():
            (project/name).parent.mkdir(parents=True,exist_ok=True)
            if entry.get('file'):
                with window_image(root,project,entry) as im,im.crop((box[0],box[1],box[0]+box[2],box[1]+box[3])) as part:part.save(project/(name+'.tmp'),'PNG')
            else:
                from image_sources import source_crop
                recipe={'sources':entry['sources'],'crop':[entry['win'][0]+box[0],entry['win'][1]+box[1],box[2],box[3]]}
                with source_crop(project,recipe,Path(root)/'projects') as im:im.save(project/(name+'.tmp'),'PNG')
            (project/(name+'.tmp')).replace(project/name)
        f=round(c['d']*fps)
        shots.append({**{k:c[k] for k in ('fit','fitk','full','cam','prot','nhip','k','mv','tr','td')},'f':f,'image':name})
        legacy.append({'image':name,'start':cursor/fps,'end':(cursor+f)/fps,'motion':'zoom_in','fit':c['fit'],'transition_in':'fade'});cursor+=f
    base=edit['chu_goc'];k=S['chu']['c']/base['size']
    caption={**timeline['caption'],'x':S['chu']['x'],'y':S['chu']['y'],'size':S['chu']['c'],'black_outline':round(base['black_outline']*k,2),'outer_outline':round(base['outer_outline']*k,2)}
    phrases=[{'index':i+1,'text':c['doc'],'wav':c['wav'],'start':c['s'],'end':min(c['s']+c['d'],cursor/fps),'duration':c['d'],'words':[{'text':t,'start':a,'end':b} for t,a,b in c['w']]} for i,c in enumerate(S['cau'])]
    phrases.sort(key=lambda p:p['start'])
    result={**timeline,'caption':caption,'duration':cursor/fps,'content_frames':cursor,'shots':legacy,'phrases':phrases,'words':'words.json',
            'edit':{'schema':SCHEMA,'shots':shots,'ending':S['cuoi'],'logo':S['logo']}}
    write(project/'words.json',word_rows(S,fps));write(project/'timeline.json',result)
    return result


def narration_text(project):
    """Spoken lines in playing order for the .txt beside the MP4, or None when not edited."""
    edit=load(project)
    return [c['doc'] for c in sorted(edit['S']['cau'],key=lambda c:c['s'])] if edit else None


# ---------- re-create an earlier edit (edited ZIP, or a finished video run again) ----------
def seed(project):return read(seed_file(project),None)


def seed_narration(project,narration):
    """Before TTS: speak the edited words with the pauses that were approved."""
    data=seed(project)
    if not data:return narration
    ledger={f'{i}:{k}':v for i,c in enumerate(data['S']['cau']) for k,v in (c.get('nhip') or {}).items()}
    write(Path(project)/'audio/speech-rhythm.json',ledger)
    return [c['doc'] for c in data['S']['cau']]


def fit_samples(project,row,target,name):
    """Match the approved length by changing only trailing silence. Returns (wav, samples)."""
    with wave.open(str(Path(project)/row['wav'])) as f:params=f.getparams();data=f.readframes(f.getnframes())
    have=len(data)//2
    if have!=target:
        if have<target:data+=b'\0\0'*(target-have)
        else:
            import numpy as np
            active=np.flatnonzero(np.frombuffer(data,dtype='<i2'));keep=max(target,int(active[-1])+1 if len(active) else 0);data=data[:keep*2]
        out=Path(project)/'edit/audio'/name;out.parent.mkdir(parents=True,exist_ok=True)
        with wave.open(str(out),'wb') as f:f.setparams(params);f.writeframes(data)
        return 'edit/audio/'+name,len(data)//2
    return row['wav'].replace('\\','/'),have


def from_seed(root,project,job,timeline):
    """Rebuild the editable state from a stored edit and freshly spoken audio."""
    data=seed(project);project=Path(project);fps=timeline['fps'];rows=read(project/'audio/aligned.json')
    edit={'schema':SCHEMA,'rev':0,'trang_thai':'cho','nguon':{},'lui':[],'loi':None,'chu_goc':data['chu_goc'],'fps':fps}
    for key,entry in data['nguon'].items():
        if entry.get('file'):
            source=inside(project/'edit-seed'/entry['file'],project);target=folder(project)/'anh'/entry['file'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
            edit['nguon'][key]=dict(entry)
        else:
            w,h=source_size(project,entry['sources']);x,y,ww,hh=entry['win']
            if min(x,y)<0 or min(ww,hh)<=0 or x+ww>w or y+hh>h:raise ValueError('Vùng ảnh trong bản chỉnh nằm ngoài ảnh nguồn')
            edit['nguon'][key]={'sources':entry['sources'],'win':[x,y,ww,hh],'gw':ww,'gh':hh}
    S=copy.deepcopy(data['S'])
    if len(rows)!=len(S['cau']):raise ValueError('Số câu trong bản chỉnh không khớp lời đọc')
    for i,(c,row) in enumerate(zip(S['cau'],rows)):
        wav,samples=fit_samples(project,row,c['mau'],f'{i+1:02}-{c["mau"]}.wav');length=samples/48000;more=length-c['d']
        c.update(wav=wav,mau=samples,d=length,w=[[w['text'],w['start'],w['end']] for w in row['words']],nhip=pauses(project,i),text=c['doc'])
        if abs(more)>1/fps:ripple(S,i,more,fps)
    edit['goc']=S;S=clean(S,edit,fps);edit.update(S=S,goc=copy.deepcopy(S))
    return edit


def ripple(S,index,more,fps):
    """A re-spoken line changed length: move what follows and stretch the shot under its end."""
    line=S['cau'][index];end=line['s']+line['d']-more;steps=round(more*fps)/fps
    for c in S['cau']:
        if c is not line and c['s']>=end-.02:c['s']=round((c['s']+steps)*fps)/fps
    cursor=0;at=len(S['canh'])-1
    for j,c in enumerate(S['canh']):
        cursor+=c['d']
        if max(0,end-.05)<cursor-1e-6:at=j;break
    rest=steps
    for j in range(at,-1,-1):
        if abs(rest)<=.01:break
        new=max(.4,S['canh'][j]['d']+rest);rest-=new-S['canh'][j]['d'];S['canh'][j]['d']=round(new*fps)/fps


def store_seed(project,edit,tu_goi):
    """Keep only what is needed to make this video again."""
    target=Path(project)/'edit-seed';temp=Path(project)/'edit-seed.tmp'
    if temp.exists():shutil.rmtree(temp)
    temp.mkdir(parents=True);used={c['anh'] for c in edit['S']['canh']};sources={}
    for key in used:
        entry=edit['nguon'][key];sources[key]=entry
        if entry.get('file'):shutil.copy2(folder(project)/'anh'/entry['file'],temp/entry['file'])
    write(temp/'edit.json',{'schema':SCHEMA,'tu_goi':tu_goi,'nguon':sources,'chu_goc':edit['chu_goc'],'S':edit['S']})
    if target.exists():shutil.rmtree(target)
    temp.rename(target)


# ---------- worker hooks ----------
def speech_files(root,project):
    """Shared-cache files behind this video's speech."""
    rows=read(Path(project)/'audio/aligned.json',None) or [];lines=[r['text'] for r in rows];edit=load(project)
    if edit:lines+=[c['doc'] for c in edit['S']['cau']]
    from speech_rhythm import fragments
    files={Path(root)/'tool/cache/tts'/(hashlib.sha256(t.encode()).hexdigest()[:12]+'-original.mp3') for line in lines for t,_ in fragments(line)}
    for r in rows:
        wav=Path(project)/r['wav']
        if wav.is_file():files.add(Path(root)/'tool/cache/alignment'/(hashlib.sha256(wav.read_bytes()+r['text'].encode()).hexdigest()+'.json'))
    return files


def speech_cache(root,q,project):
    """Drop this video's downloaded speech, except lines another unfinished video still needs."""
    geometry();mine=speech_files(root,project);keep=set();state=read(Path(root)/'tool/cache/run_state.json',{}).get('jobs',{})
    from speech_rhythm import fragments
    for other in read(Path(root)/'input/000_system/execution.json',{'jobs':[]})['jobs']:
        if other['id']==q['id'] or state.get(other['id'],{}).get('status')=='completed':continue
        for line in read(Path(root)/other['path'],{}).get('narration',[]):
            keep|={Path(root)/'tool/cache/tts'/(hashlib.sha256(t.encode()).hexdigest()[:12]+'-original.mp3') for t,_ in fragments(line['text'])}
    removed=[]
    for path in mine-keep:
        if path.is_file():path.unlink();removed.append(path.name)
    return removed


def base_timeline(root,project,job,output,make_timeline):
    """Timing shell for a stored edit: its own shots replace the authored word cues."""
    n=len(job['narration']);shell={**job,'shots':[{**job['shots'][0],'from_phrase':0,'to_phrase':n,'from_cue':None,'to_cue':None}]}
    make_timeline(Path(project)/'job.json',shell,output)


def prepare(root,project,job,settings=None):
    """Before rendering: create the edit once, then refresh the generated timeline."""
    geometry(settings);project=Path(project);timeline=read(project/'timeline.json');edit=load(project)
    if edit is None:
        edit=from_seed(root,project,job,timeline) if seed(project) else create(root,project,job,timeline,settings)
        save(project,edit)
    return edit,apply(root,project,edit,timeline)


def clean_finished(root,q,current,project,job):
    """This video's MP4 is verified: drop everything only needed to make it."""
    from cache_cleanup import completed_cache_target,linked
    root=Path(root);project=inside(project,root/'projects');target=completed_cache_target(root,q,current,job)
    removed=speech_cache(root,q,project)
    for path in [target,project/'audio',project/'crops',project/'edit',project/'review']:
        if path is None or not path.exists():continue
        if linked(path):raise ValueError('Không dọn qua liên kết: '+str(path))
        shutil.rmtree(path);removed.append(path.name)
    return removed
