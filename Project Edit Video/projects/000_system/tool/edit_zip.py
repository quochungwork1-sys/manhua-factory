"""Write a finished edit back into a task ZIP, and read it again on import.

The original task ZIP is never edited. After a package finishes, exactly two
ZIPs stay: the untouched original and one "_edit" ZIP that is overwritten each time.
"""
import base64,copy,hashlib,io,json,os,re,shutil,zipfile
from pathlib import Path
from storage import read,write,digest,inside,stamp
import edit_project as ep

LIMIT=60*1024**2
dump=lambda value:json.dumps(value,ensure_ascii=False,indent=2).encode('utf-8')


# ---------- edit.json <-> package ----------
def source_map(raw,execute):
    """Local panel path -> source id, from the same shots before and after import."""
    result={}
    for a,b in zip(raw['shots'],execute['shots']):
        for sid,local in zip(a['recipe']['source_ids'],b['recipe']['sources']):result[Path(local).as_posix()]=sid
    return result


def members(project,video_id,names):
    """ZIP members holding one video's edit."""
    data=ep.seed(project);base=f'videos/{video_id}/edit';result={};nguon={}
    for key,entry in data['nguon'].items():
        if entry.get('file'):
            name=f'{base}/{key}.json';nguon[key]={**entry,'file':name}
            result[name]=dump({'jpeg':base64.b64encode((Path(project)/'edit-seed'/entry['file']).read_bytes()).decode()})
        else:
            nguon[key]={**entry,'source_ids':[names[Path(s).as_posix()] for s in entry['sources']]};nguon[key].pop('sources')
    S=copy.deepcopy(data['S'])
    for c in S['cau']:c.pop('wav',None)
    result[base+'.json']=dump({'schema':ep.SCHEMA,'chu_goc':data['chu_goc'],'nguon':nguon,'S':S})
    return base+'.json',result


def import_seed(z,manifest,video_id,video,local):
    """Give a freshly imported video its stored edit. ``local`` maps source id -> panel path."""
    name=manifest.get('edit',{}).get('videos',{}).get(video_id)
    if not name:return False
    from manual_packages import json_member
    data=json_member(z,name)
    if data.get('schema')!=ep.SCHEMA:raise ValueError('Bản chỉnh trong ZIP thuộc phiên bản khác; cập nhật tool rồi chạy lại')
    target=Path(video)/'edit-seed'
    if target.exists():shutil.rmtree(target)
    target.mkdir(parents=True);nguon={}
    for key,entry in data['nguon'].items():
        if not re.fullmatch(r'[a-z]-[0-9a-f]{6,64}',key):raise ValueError('Mã ảnh trong bản chỉnh không hợp lệ')
        if entry.get('file'):
            from PIL import Image
            raw=base64.b64decode(json_member(z,entry['file'])['jpeg'],validate=True)
            with Image.open(io.BytesIO(raw)) as im:
                if im.format!='JPEG' or im.width*im.height>80_000_000:raise ValueError('Ảnh trong bản chỉnh không hợp lệ')
                size=im.size
            (target/(key+'.jpg')).write_bytes(raw);nguon[key]={'file':key+'.jpg','gw':size[0],'gh':size[1]}
        else:nguon[key]={'sources':[local(s) for s in entry['source_ids']],'win':[int(v) for v in entry['win']],'gw':int(entry['gw']),'gh':int(entry['gh'])}
    write(target/'edit.json',{'schema':ep.SCHEMA,'tu_goi':True,'nguon':nguon,'chu_goc':data['chu_goc'],'S':data['S']})
    return True


# ---------- job.json that tells the same story ----------
def tokens(text):return re.findall(r'\w+',text.casefold())


def cue_at(text,start):
    """Shortest unique run of words starting at token ``start``."""
    words=tokens(text)
    for size in range(1,len(words)-start+1):
        needle=words[start:start+size]
        if sum(words[i:i+size]==needle for i in range(len(words)-size+1))==1:return ' '.join(needle)
    return None


def anchors(S):
    """Word boundaries usable for a scene change: (seconds, line, cue)."""
    result=[]
    for i,line in enumerate(S['cau']):
        n=0
        for text,a,_ in line['w']:
            cue=None if n==0 else cue_at(line['doc'],n)
            if n==0 or cue:result.append((line['s']+a if n else line['s'],i,cue))
            n+=len(tokens(text))
    return result


def job_variants(raw,S,nguon,names):
    """Most faithful plan first; the caller keeps the first one Factory accepts."""
    from production_policy import contained_window
    told=copy.deepcopy(raw)
    for line,c in zip(told['narration'],S['cau']):line['text']=c['doc']
    order=[c['s'] for c in S['cau']]
    if order==sorted(order) and len(told['narration'])==len(S['cau']):
        points=anchors(S);total=len(S['cau']);edges=[(0,None)];clock=0;last=-1
        for c in S['canh'][:-1]:
            clock+=c['d'];usable=[p for p in points if p[0]>last+1e-6 and p[0]>0.2]
            if not usable:break
            best=min(usable,key=lambda p:abs(p[0]-clock));last=best[0];edges.append((best[1],best[2]))
        if len(edges)==len(S['canh']):
            edges.append((total,None));job=copy.deepcopy(told);job['shots']=[]
            for i,c in enumerate(S['canh']):
                base=copy.deepcopy(raw['shots'][min(c['goc'] if c['goc'] is not None else i,len(raw['shots'])-1)]);entry=nguon[c['anh']]
                for side,(phrase,cue) in (('from',edges[i]),('to',edges[i+1])):
                    base[side+'_phrase']=phrase;base.pop(side+'_cue',None)
                    if cue:base[side+'_cue']=cue
                if not entry.get('file'):
                    x,y,w,h=ep.crop_pixels(entry,c['crop'])
                    base['recipe']={'source_ids':[names[Path(s).as_posix()] for s in entry['sources']],'crop':[entry['win'][0]+x,entry['win'][1]+y,w,h]}
                base['transition_in']='fade' if c['tr']=='cat' else 's'+c['tr'] if c['tr'].startswith('wipe_') else c['tr']
                if c['cam']=='tay' and not contained_window(base) and not base.get('composition'):
                    keys=[{'at':k['at'],'scale':round(min(1.2,max(1,k['s'])),4),'x':round(k['x'],4),'y':round(k['y'],4)} for k in c['k']];a,b=keys[0],keys[-1]
                    if abs(a['scale']-b['scale'])>1e-3:motion='zoom_in' if b['scale']>a['scale'] else 'zoom_out'
                    else:
                        for k in keys:k['scale']=a['scale']
                        dx,dy=b['x']-a['x'],b['y']-a['y']
                        parts=(['down' if dy>0 else 'up'] if abs(dy)>.01 else [])+(['right' if dx>0 else 'left'] if abs(dx)>.01 else [])
                        motion='pan_'+'_'.join(parts) if parts else None
                    if motion:
                        base.update(keyframes=keys,motion=motion,fit='safe_fill',easing=c['nhip']);base.pop('protected_region',None)
                job['shots'].append(base)
            yield job,lambda n:next((i for i,c in enumerate(S['canh']) if c['goc']==n),None)
    if told!=raw:yield told,lambda n:n
    yield raw,lambda n:n


def remap_thumbnail(thumb,where,count):
    result=copy.deepcopy(thumb);picked=[]
    for n in thumb['shot_indices']:
        i=where(n)
        if i is None:i=min(n,count-1)
        if i not in picked:picked.append(i)
    result['shot_indices']=picked
    return result


def accepted(root,path,folder,video_id,project,execute,names):
    """The same gates the importer applies, without registering anything."""
    from manual_packages import load_package,cue_anchor
    from review_plan import review
    data=load_package(root,path,source_folder=folder)
    raw=next(j for j,_ in data['jobs'] if j['id']==video_id);back={v:k for k,v in names.items()}
    job={**copy.deepcopy(raw),'id':execute['id'],'book_id':execute['book_id']}
    for s in job['shots']:
        s['recipe']={'sources':[back[i] for i in s['recipe']['source_ids']],'crop':s['recipe']['crop']}
        for side in ('from','to'):s[side+'_phrase']=cue_anchor(s[side+'_phrase'],s.get(side+'_cue'),job['narration'])
    probe=Path(project)/'edit-check.json';out=Path(project)/'edit-check'
    try:
        write(probe,job);review(probe,out);report=read(out/'camera-review.json')
        if any(sample['warnings'] for shot in report['shots'] for sample in shot['samples']):raise ValueError('Máy quay ra ngoài vùng cần giữ')
    finally:
        probe.unlink(missing_ok=True);Path(str(probe)+'.io.lock').unlink(missing_ok=True)
        if out.exists():shutil.rmtree(out)


# ---------- files ----------
def read_zip(path):
    from manual_packages import checked_zip
    with checked_zip(path,True) as z:return {n:z.read(n) for n in z.namelist() if not n.endswith('/')}


def write_zip(path,files):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);temp=path.with_name(path.name+'.tmp')
    try:
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
            for name,raw in files.items():z.writestr(zipfile.ZipInfo(name,(2026,1,1,0,0,0)),raw,zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(temp) as z:
            if z.testzip():raise ValueError('ZIP bản chỉnh không toàn vẹn')
        os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)


def record_of(root,job_id):
    ledger=read(Path(root)/'input/000_system/manual-packages.json',{'packages':{}})
    found=[(pid,r) for pid,r in ledger['packages'].items() if job_id in r.get('jobs',[])]
    if len(found)!=1:raise ValueError('Không xác định được ZIP tác vụ của video')
    return found[0]


def backups(root,pid):
    """Untouched copies made before the importer added hashes; the oldest is the original."""
    folder=Path(root)/'projects/000_system/package-backups'
    if not folder.is_dir():return []
    return sorted((p for p in folder.glob('*.zip') if re.fullmatch(re.escape(pid)+r'-[0-9a-f]{12}',p.stem) and digest(p).startswith(p.stem[-12:])),key=lambda p:p.stat().st_ctime_ns)


def edit_name(original):
    from task_protocol import task_base
    return task_base(original)+'_edit_tac-vu.zip'


def earlier_edits(old,origin):
    """Edits in an existing edited ZIP made from the same original: video id -> member."""
    try:
        made=json.loads(old['manifest.json'].decode('utf-8-sig')).get('edit') or {}
    except (KeyError,ValueError,AttributeError):return {}
    if made.get('sha256')!=origin['sha256']:return {}
    return {k:v for k,v in (made.get('videos') or {}).items() if v in old}


def carry_over(files,old,video,member):
    """Keep an earlier edit of a video not edited again yet, instead of dropping it."""
    own=lambda n:n==f'videos/{video["id"]}/edit.json' or n.startswith(f'videos/{video["id"]}/edit/')
    if video['job'] not in old or video['thumbnail'] not in old:return False
    for name in [n for n in files if own(n)]:files.pop(name)
    files.update({n:b for n,b in old.items() if own(n)})
    files[video['job']],files[video['thumbnail']]=old[video['job']],old[video['thumbnail']]
    return True


def publish(root,job_id):
    """Rebuild the one edited ZIP from every finished edit of this package."""
    root=Path(root).resolve();pid,rec=record_of(root,job_id);source=root/rec['path'];files=read_zip(source)
    manifest=json.loads(files['manifest.json'].decode('utf-8-sig'));prior=manifest.get('edit')
    saved=backups(root,pid);original=saved[0] if saved else source
    origin={k:prior[k] for k in ('package_id','filename','sha256')} if prior else {'package_id':pid,'filename':source.name,'sha256':digest(original)}
    target=root/'output'/rec['task']['title']/edit_name(origin['filename'])
    old={}
    if target.is_file():
        try:old=read_zip(target)
        except (OSError,ValueError,zipfile.BadZipFile):old={}
    # The original ZIP run again: videos not edited again keep the edit already in the ZIP.
    kept=earlier_edits(old,origin) if old and not prior else {}
    queue={q['id']:q for q in read(root/'input/000_system/execution.json',{'jobs':[]})['jobs']}
    history=read(root/'input/000_system/history.json',{'books':{}});folder=root/history['books'][rec['book_id']]['input_folder']
    videos={};work=root/'tool/cache/edit-zip';work.mkdir(parents=True,exist_ok=True);check=work/(job_id+'_tac-vu.zip')
    manifest['edit']={'schema':ep.SCHEMA,**origin,'videos':videos}
    try:
        for v,jid in zip(manifest['videos'],rec['jobs']):
            project=(root/queue[jid]['path']).parent;seed=ep.seed(project)
            if not seed:
                if v['id'] in kept and carry_over(files,old,v,kept[v['id']]):videos[v['id']]=kept[v['id']]
                continue
            for name in [n for n in files if n==f'videos/{v["id"]}/edit.json' or n.startswith(f'videos/{v["id"]}/edit/')]:files.pop(name)
            raw=json.loads(files[v['job']].decode('utf-8-sig'));thumb=json.loads(files[v['thumbnail']].decode('utf-8-sig'));execute=read(root/queue[jid]['path'])
            names=source_map(raw,execute);main,extra=members(project,v['id'],names)
            files.update(extra);videos[v['id']]=main
            if jid!=job_id and old.get(main)==extra[main]:
                files[v['job']],files[v['thumbnail']]=old[v['job']],old[v['thumbnail']];continue
            for job,where in job_variants(raw,seed['S'],seed['nguon'],names):
                files[v['job']]=dump(job);files[v['thumbnail']]=dump(remap_thumbnail(thumb,where,len(job['shots'])));files['manifest.json']=dump(manifest)
                write_zip(check,files)
                try:accepted(root,check,folder,v['id'],project,execute,names);break
                except (ValueError,KeyError,TypeError,IndexError) as exc:
                    reason=exc
                    from task_protocol import log
                    log(root,'edit_plan_simplified',job=jid,error=str(exc)[:500])
            else:raise ValueError('Không ghi được bản chỉnh vào ZIP: '+str(reason))
        content=hashlib.sha256(b''.join(n.encode()+b'\0'+files[n]+b'\0' for n in sorted(files) if n!='manifest.json')).hexdigest()[:10]
        manifest['package_id']=origin['package_id'][:90]+'-e'+content;files['manifest.json']=dump(manifest)
        if sum(map(len,files.values()))>LIMIT:raise ValueError('ZIP bản chỉnh quá lớn vì có nhiều ảnh thay; bỏ bớt ảnh thay rồi xuất lại')
        if not target.is_file() or old!=files:write_zip(target,files)
    finally:check.unlink(missing_ok=True)
    return target,original


def settle(root,job_id,target,original):
    """Whole package finished: leave the untouched original and the one edited ZIP."""
    root=Path(root).resolve();pid,rec=record_of(root,job_id)
    if rec.get('status')!='completed':return False
    ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path);rec=ledger['packages'][pid]
    done=inside(root/rec['path'],root/'output');manifest=json.loads(read_zip(done)['manifest.json'].decode('utf-8-sig'))
    if manifest.get('edit'):
        # The task itself was an edited ZIP: the new edit takes its place.
        if done.resolve()!=target.resolve():done.unlink(missing_ok=True)
        rec.update(path=str(target.relative_to(root)),digest=digest(target));rec['task']['filename']=target.name
    elif original!=done and original.is_file():
        want=digest(original);temp=done.with_name(done.name+'.tmp');shutil.copyfile(original,temp)
        if digest(temp)!=want:temp.unlink();raise ValueError('Không trả lại được ZIP tác vụ gốc')
        os.replace(temp,done);rec['digest']=want
    rec['settled_at']=stamp();write(ledger_path,ledger)
    for p in backups(root,pid):p.unlink()
    return True


def complete_video(root,q,current,project,job):
    """After a verified MP4: save the edit into the ZIP, then clean this video's work files."""
    root=Path(root).resolve();project=Path(project);edit=ep.load(project)
    if edit:ep.store_seed(project,edit,bool((ep.seed(project) or {}).get('tu_goi')))
    target,original=publish(root,q['id']);settle(root,q['id'],target,original)
    return target,ep.clean_finished(root,q,current,project,job)


def unsaved(root,queued,jobs,completed):
    """Videos already exported whose edit never reached the ZIP (worker stopped or saving failed)."""
    root=Path(root).resolve()
    for q in queued:
        current=jobs.get(q['id'],{})
        if not completed(current,q):continue
        path=inside(root/q['path'],root/'projects')
        if ep.edit_file(path.parent).is_file():yield q,current,path
