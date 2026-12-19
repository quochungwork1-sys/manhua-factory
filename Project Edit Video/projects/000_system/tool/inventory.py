"""Agent planning inventory. scan / summarize / register; never renders video."""
from workspace import workspace_root
import argparse,hashlib,json,re,sys,importlib.util,math
from pathlib import Path
from storage import read,write,update,digest,inside,stamp,locked
import batches
from input_groups import platform_for

ROOT=workspace_root(__file__)
HISTORY=ROOT/'input/000_system/history.json'
QUEUE=ROOT/'queue.json'
SETTINGS=ROOT/'settings.json'
SUPPORTED={'.html','.htm','.zip','.jpg','.jpeg','.png','.webp','.gif'}

def config():return read(SETTINGS)
def natural(path):return [int(x) if x.isdigit() else x.casefold() for x in re.split(r'(\d+)',str(path))]
def identity(folder):
    name=folder.name
    match=re.search(r'\s*(?:\[|\()\s*(\d+)\s*(?:videos?|vid)?\s*(?:\]|\))\s*$',name,re.I)
    if not match:match=re.search(r'\s+-\s*(\d+)\s*(?:videos?|vid)?\s*$',name,re.I)
    if match:return name[:match.start()].strip(),max(1,int(match.group(1)))
    return name,1
def safe_name(title):return re.sub(r'[<>:"/\\|?*]','-',title).rstrip(' .')[:120]
def source_hash(path):
    h=hashlib.sha256();files=[path]
    if path.is_dir():files=[f for f in path.rglob('*') if f.is_file()]
    elif path.suffix.lower() in {'.html','.htm'}:
        companion=path.with_name(path.stem+'_files')
        if companion.is_dir():files+=sorted(f for f in companion.rglob('*') if f.is_file())
    for f in sorted(files):h.update(str(f.relative_to(path.parent)).encode('utf-8'));h.update(bytes.fromhex(digest(f)))
    return h.hexdigest()
def load_workflow():
    spec=importlib.util.spec_from_file_location('shared_workflow',Path(config()['skill_root'])/'scripts/workflow.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def chapter_sources(folder):
    from manual_packages import is_task_zip
    return [f for f in folder.iterdir() if (f.is_file() and f.suffix.lower() in SUPPORTED and not is_task_zip(f)) or (f.is_dir() and not f.name.endswith('_files') and any(x.suffix.lower() in {'.jpg','.png','.jpeg','.webp','.gif'} for x in f.iterdir()))]

def save_book(book):
    write(ROOT/book['project']/'story.json',book)
    text=summary_text(book)
    (ROOT/book['project']/'TOM-TAT-TRUYEN.txt').write_text(text,encoding='utf-8-sig')
    if book.get('book_project'):
        write(ROOT/book['book_project']/'story.json',book)
        (ROOT/book['book_project']/'TOM-TAT-TRUYEN.txt').write_text(text,encoding='utf-8-sig')

def summary_text(book):
    lines=[book['title'],'']
    for chapter in book.get('chapters',{}).values():
        path=ROOT/book['project']/'chapters'/chapter['id']/'chapter.json'
        data=read(path,{})
        if data.get('summary'):
            lines.extend([chapter.get('name',chapter['id']),data['summary'],''])
            highlights=data.get('highlights',[])
            if highlights:lines.extend(['Điểm nổi bật:']+['- '+str(v) for v in highlights]+[''])
    return '\n'.join(lines)


def prepared_count(book):
    return sum(v.get('status')!='superseded' for v in book.get('videos',{}).values())

def scan(folders=None,source_paths=None):
    with locked(ROOT/'tool/cache/batch.lock'):
        batches.ensure(ROOT)
        return scan_locked(folders,source_paths)

def scan_locked(selected=None,source_paths=None):
    history=read(HISTORY,{'version':1,'books':{}});results=[];issues=[]
    # Retire the empty pseudo-story created by older scans of the manual container.
    history['books']={k:b for k,b in history['books'].items() if not (b.get('input_folder')==str(Path('input/000_quytrinhthucong')) and not b.get('videos'))}
    entries=batches.payload(ROOT) if selected is None else [inside(p,ROOT/'input') for p in selected]
    folders=[p for p in entries if p.is_dir()]
    names={}
    for folder in folders:names.setdefault(identity(folder)[0].casefold(),[]).append(folder.name)
    duplicate={key for key,value in names.items() if len(value)>1}
    for value in duplicate:issues.append({'type':'duplicate_story','folders':names[value],'message':'Một bộ chỉ có một thư mục trong cùng mẻ'})
    for entry in entries:
        if not entry.is_dir():issues.append({'type':'file_outside_story','path':str(entry),'message':'Đặt file vào thư mục bộ truyện'})
    for folder in sorted(folders,key=natural):
        if identity(folder)[0].casefold() in duplicate:continue
        title,target=identity(folder);book_id=hashlib.sha256((history['batch_id']+'|'+title.casefold()).encode()).hexdigest()[:12]
        from input_groups import manual_story
        if manual_story(folder,ROOT):
            from manual_packages import task_quota
            try:target=task_quota(folder) or read(folder/'legacy-origin.json',{}).get('requested_videos') or target
            except ValueError as exc:
                issues.append({'type':'invalid_task_package','path':str(folder),'message':str(exc)});continue
        book_root=ROOT/'projects'/safe_name(title)
        project=book_root/'runs'/history['batch_id'];project.mkdir(parents=True,exist_ok=True)
        book=history['books'].get(book_id,{'title':title,'project':str(project.relative_to(ROOT)),'chapters':{},'videos':{}})
        if book.get('input_folder') and book['input_folder']!=str(folder.relative_to(ROOT)):
            from input_groups import manual_story
            origin=read(folder/'legacy-origin.json',{})
            old_folder=ROOT/book['input_folder']
            if folder.parent==old_folder.parent and identity(folder)[0]==identity(old_folder)[0] and not old_folder.exists():
                # Renaming a not-yet-registered story to add its quota is normal.
                project=ROOT/book['project']
                for chapter in book.get('chapters',{}).values():
                    if chapter.get('input_relative'):
                        prior=ROOT/'input'/chapter['input_relative']
                        if prior.is_relative_to(old_folder):chapter['input_relative']=str((folder/prior.relative_to(old_folder)).relative_to(ROOT/'input'))
            elif manual_story(folder,ROOT) and origin.get('source')==book['input_folder'] and not book.get('videos'):
                # A preliminary legacy scan must not leave HTML/image chapter IDs
                # attached after staging the equivalent source ZIPs.
                write(ROOT/book['project']/'before-manual-staging.json',book)
                project=book_root/'runs'/(history['batch_id']+'-manual');project.mkdir(parents=True,exist_ok=True)
                book={'title':title,'project':str(project.relative_to(ROOT)),'chapters':{},'videos':{}}
            else:
                issues.append({'type':'source_location_changed','path':str(folder),'message':'Bộ đang có kế hoạch tại vị trí khác; giữ nguyên bản đã chốt'})
                continue
        else:project=ROOT/book['project']
        book.update(target_videos=target,input_folder=str(folder.relative_to(ROOT)),book_project=str(book_root.relative_to(ROOT)),batch_id=history['batch_id'],updated_at=stamp())
        book['platform']=platform_for(folder,ROOT)
        pending=[]
        sources=chapter_sources(folder)
        if source_paths is not None:
            allowed={inside(p,folder) for p in source_paths if Path(p).parent==folder}
            sources=[p for p in sources if p.resolve() in allowed]
        if not sources:issues.append({'type':'empty_story','path':str(folder),'message':'Chưa có chap hỗ trợ'})
        for entry in folder.iterdir():
            if entry.is_file() and entry.suffix.lower() not in SUPPORTED|{'.txt','.md','.json','.lock'}:issues.append({'type':'unsupported_file','path':str(entry),'message':'Định dạng chap chưa hỗ trợ'})
        for source in sorted(sources,key=natural):
            chapter_id=hashlib.sha256(source.name.casefold().encode()).hexdigest()[:12]
            chapter_id=next((cid for cid,c in book['chapters'].items() if c.get('name')==source.name),chapter_id)
            fingerprint=source_hash(source)
            chapter=book['chapters'].get(chapter_id,{})
            chapter_root=project/'chapters'/chapter_id
            metadata=chapter_root/'chapter.json'
            if chapter.get('input_fingerprint',chapter.get('fingerprint'))!=fingerprint or not metadata.exists():
                if chapter.get('fingerprint') and chapter.get('input_fingerprint',chapter['fingerprint'])!=fingerprint:
                    if metadata.exists():write(chapter_root/'revisions'/chapter['fingerprint'][:12]/'chapter-summary.json',read(metadata))
                    for job_id in chapter.get('used_by',[]):
                        if job_id in book['videos']:book['videos'][job_id]['status']='superseded'
                # A changed source gets its own import revision; existing crop plans remain intact.
                imported=chapter_root/'revisions'/fingerprint[:12]
                if not (imported/'brief.json').exists():
                    import contextlib,io
                    with contextlib.redirect_stdout(io.StringIO()):load_workflow().initialize(source,imported,'','',None,track_latest=False)
                chapter={'id':chapter_id,'name':source.name,'input_relative':str(source.relative_to(ROOT/'input')),'fingerprint':fingerprint,'import':str(imported.relative_to(project)),'status':'needs_read','used_by':chapter.get('used_by',[]),'updated_at':stamp()}
                write(metadata,{**chapter,'summary':'','highlights':[],'characters':[],'causal_links':[],'status':'needs_read'})
            chapter['input_relative']=str(source.relative_to(ROOT/'input'));book['chapters'][chapter_id]=chapter
            summary=read(metadata,{})
            if summary.get('input_relative')!=chapter['input_relative']:
                summary['input_relative']=chapter['input_relative'];write(metadata,summary)
            if summary.get('status')!='read':pending.append({'id':chapter_id,'name':source.name,'chapter_json':str(metadata),'contact_sheets':str(project/chapter['import']/'review')})
        prepared=prepared_count(book);needed=max(0,target-prepared)
        book['planning_done']=not pending and needed==0
        history['books'][book_id]=book
        save_book(book)
        from manual_packages import is_task_zip
        task_packages=[p.name for p in folder.glob('*.zip') if is_task_zip(p)]
        results.append({'book_id':book_id,'title':title,'project':str(project),'requested':target,'prepared':prepared,'need_videos':needed,'chapters_to_read':pending,'planning_done':book['planning_done'],'task_packages':task_packages})
    # Merge under lock so a render cleanup cannot lose its concurrent status update.
    def merge(current):
        current['books']={k:b for k,b in current['books'].items() if not (b.get('input_folder')==str(Path('input/000_quytrinhthucong')) and not b.get('videos'))}
        for key,new in history['books'].items():
            previous=current['books'].get(key,{})
            # Preserve concurrent render metadata without undoing superseded plans.
            for job_id,old in previous.get('videos',{}).items():
                if job_id not in new['videos']:new['videos'][job_id]=old
                elif old.get('render_status'):new['videos'][job_id]['render_status']=old['render_status']
            for cid,c in new['chapters'].items():
                old=previous.get('chapters',{}).get(cid,{})
                if old.get('fingerprint')==c.get('fingerprint') and old.get('source_deleted'):c['source_deleted']=old['source_deleted']
            current['books'][key]=new
        current['last_scan']=stamp()
    update(HISTORY,{'version':1,'books':{}},merge)
    queue=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
    superseded={job_id for b in history['books'].values() for job_id,v in b.get('videos',{}).items() if v.get('status')=='superseded'}
    for q in queue['jobs']:
        if q['id'] in superseded:q['ready']=False;q['superseded']=True
    write(ROOT/'input/000_system/execution.json',queue);write(QUEUE,queue)
    if not QUEUE.exists():write(QUEUE,{'version':1,'jobs':[]})
    report={'books':results,'input_issues':issues,'all_done':not issues and all(b['planning_done'] for b in results)}
    write(ROOT/'planning-status.json',report);return report

def summarize(path):
    with locked(ROOT/'tool/cache/batch.lock'):
        return summarize_locked(path)

def summarize_locked(path):
    path=inside(path,ROOT/'projects');data=read(path)
    if not data.get('summary') or not data.get('highlights'):raise ValueError('Chapter requires a real summary and highlights, not an empty placeholder')
    data['status']='read';data['read_at']=stamp();write(path,data)
    def mark(history):
        for book in history['books'].values():
            if data['id'] in book['chapters'] and book['chapters'][data['id']]['fingerprint']==data['fingerprint']:
                book['chapters'][data['id']]['status']='read'
                save_book(book)
    update(HISTORY,{'version':1,'books':{}},mark)
    return {'chapter':data['id'],'status':'read'}

def validate_paired_eyes(shot,keys):
    """Opt-in future-plan exception: preserve the entire paired-eye expression."""
    if shot.get('fit')!='contain' or shot.get('motion')!='hold':
        raise ValueError('Paired eyes must stay together: contain + hold, no left/right pan')
    if len(keys) not in [2,3] or any(abs(k['scale']-1)>1e-7 or abs(k['x']-.5)>1e-7 or abs(k['y']-.5)>1e-7 for k in keys):
        raise ValueError('Paired-eye hold requires fixed centered scale-1 keys')

def validate_job(path):
    path=inside(path,ROOT/'projects');job=read(path);project=path.parent
    for key in ['id','book_id','title','narration','shots','sources','editorial']: 
        if not job.get(key):raise ValueError(f'Missing job field: {key}')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',job['id']):raise ValueError('Video id must contain only letters, digits, hyphen or underscore')
    if len(job['narration'])<2 or job['narration'][-1]['role']!='ending_title':raise ValueError('Last phrase must read the story title, with role ending_title')
    if re.search(r'đọc tiếp|xem tiếp|tải app',job['narration'][-1]['text'],re.I):raise ValueError('Ending is title only, no CTA')
    if job.get('bgm_enabled') and not job.get('music'):raise ValueError('BGM requires explicit music file')
    policy=job.get('render',{}).get('transition_policy','follow_incoming')
    if policy not in ['crossfade','follow_incoming']:raise ValueError('Invalid transition_policy')
    transitions={'auto','fade','zoom_in','zoom_out'}|{'swipe_'+d for d in ['left','right','up','down','up_left','up_right','down_left','down_right']}
    for phrase in job['narration']:
        if not phrase.get('text','').strip():raise ValueError('Empty narration')
    prior=0.
    for shot_index,shot in enumerate(job['shots']):
        if shot.get('transition_in','auto') not in transitions:raise ValueError('Invalid transition_in')
        if not shot.get('purpose') or not shot.get('subject'):raise ValueError('Every crop needs purpose and subject/context')
        start=float(shot['from_phrase']);end=float(shot['to_phrase'])
        if abs(start-prior)>1e-7 or end<=start:raise ValueError('Shot phrase anchors must be ordered and contiguous')
        prior=end
        image=inside(project/shot['image'],ROOT/'projects')
        recipe=shot.get('recipe')
        if recipe:
            for src in recipe['sources']:
                source=inside(project/src,ROOT/'projects')
                if not source.is_file():raise FileNotFoundError(source)
            if len(recipe.get('crop',[]))!=4:raise ValueError('Crop must be [x,y,width,height]')
        elif not image.is_file():raise FileNotFoundError(image)
        for field,anchor_field in [('from_cue','from_phrase'),('to_cue','to_phrase')]:
            if shot.get(field):
                phrase=int(shot[anchor_field])
                if not 0<=phrase<len(job['narration']):raise ValueError('Cue references missing phrase')
                haystack=re.findall(r'\w+',job['narration'][phrase]['text'].casefold());needle=re.findall(r'\w+',shot[field].casefold())
                if not needle or sum(haystack[i:i+len(needle)]==needle for i in range(len(haystack)-len(needle)+1))!=1:raise ValueError('Image cue must match one unique narration span')
        camera=job.get('render',{}).get('camera',{})
        max_scale=float(camera.get('max_scale',1.2));rate=float(camera.get('scale_rate',.1))
        if not math.isfinite(max_scale) or not 1<=max_scale<=1.6 or not math.isfinite(rate) or not 0<rate<=.5:raise ValueError('Invalid camera profile')
        keys=shot.get('keyframes',[])
        if keys and (len(keys) not in [2,3] or keys[0]['at']!=0 or keys[-1]['at']!=1):raise ValueError('Use 2–3 keys from at=0 to at=1')
        for k in keys:
            from production_policy import within
            if not all(math.isfinite(float(k[f])) for f in ['at','scale','x','y']) or not within(k['scale'],1,max_scale) or not within(k['x'],0,1) or not within(k['y'],0,1):raise ValueError('Camera key outside profile range')
        if any(b['at']<=a['at'] for a,b in zip(keys,keys[1:])):raise ValueError('Camera keys must advance')
        region=shot.get('protected_region')
        if region:
            if len(region)!=4 or not all(math.isfinite(float(v)) for v in region) or not 0<=region[0]<region[2]<=1 or not 0<=region[1]<region[3]<=1:raise ValueError('Invalid protected subject region')
        if job['editorial'].get('image_anchor_mode')=='word_cues':
            for anchor,cue in [('from_phrase','from_cue'),('to_phrase','to_cue')]:
                if abs(float(shot[anchor])-round(float(shot[anchor])))>1e-7 and not shot.get(cue):raise ValueError('Intra-sentence image changes require real word cues')
        if job['editorial'].get('camera_contract') in {'portrait_safe_fill_v1','portrait_full_frame_v1'}:
            from production_policy import ending_cover,validate_cover,contained_window,validate_window
            if contained_window(shot):
                validate_window(shot)
                continue
            if ending_cover(job,shot):
                validate_cover(shot)
                continue
            if shot.get('composition')=='paired_eyes':
                validate_paired_eyes(shot,keys)
                continue
            if shot.get('fit')!='safe_fill':raise ValueError('Portrait contract requires safe_fill, not a shrunken contain strip')
            if not recipe:raise ValueError('Portrait contract needs a reviewed source crop')
            _,_,crop_w,crop_h=recipe['crop']
            if crop_w<=0 or crop_h<=0:raise ValueError('Invalid crop size')
            fit=max(720/crop_w,900/crop_h);fw=math.ceil(crop_w*fit/2)*2;fh=math.ceil(crop_h*fit/2)*2
            diagonal=['pan_up_left','pan_up_right','pan_down_left','pan_down_right']
            if shot.get('motion') in diagonal and not keys:raise ValueError('Diagonal pan requires reviewed explicit keyframes')
            if shot.get('motion','').startswith('pan'):
                if keys and max(k['scale'] for k in keys)-min(k['scale'] for k in keys)>1e-7:raise ValueError('Pan should not drift through a simultaneous zoom')
    if abs(prior-len(job['narration']))>1e-7:raise ValueError('Shots must include the ending-title phrase')
    history=read(HISTORY,{'books':{}});book=history['books'].get(job['book_id'])
    if not book:raise ValueError('Unknown book_id; scan input first')
    for src in job['sources']:
        c=book['chapters'].get(src['chapter_id'])
        if not c or c['fingerprint']!=src['fingerprint'] or c['status']!='read':raise ValueError('Sources must refer to read chapters with matching fingerprints')
    if not job['editorial'].get('causal_thread') or not job['editorial'].get('cliffhanger') or not job['editorial'].get('hook'):raise ValueError('Missing hook, coherent causal thread or cliffhanger')
    return job

def register(path):
    with locked(ROOT/'tool/cache/batch.lock'):
        history,queue=batches.ensure(ROOT)
        path=Path(path).resolve();job=validate_job(path)
        if read(SETTINGS,{}).get('thumbnail_required',False):
            from thumbnail_package import validate_plan
            thumbnail=validate_plan(path.parent,job)
            if not (path.parent/'execute.json').exists():job['thumbnail']=thumbnail
        original_batch=job.get('batch_id')
        job['batch_id']=history['batch_id']
        output=Path(job.get('output',f"{job['title']}/{job['id']}.mp4"))
        if output.is_absolute() or '..' in output.parts:raise ValueError('Output must stay relative to output folder')
        old_entry=next((q for q in queue['jobs'] if q['id']==job['id']),None)
        try:own_output=read(ROOT/old_entry['path'],{}).get('output') if old_entry else None
        except (ValueError,OSError):own_output=job.get('output') if old_entry and original_batch==history['batch_id'] else None
        reserved={str(Path(read(ROOT/q['path'],{}).get('output',''))).casefold() for q in queue['jobs'] if q['id']!=job['id']}
        base_output=output;attempt=0
        while str(output).casefold() in reserved or ((ROOT/'output'/output).exists() and str(output)!=own_output):
            attempt+=1
            suffix=job['id'][-8:]+('' if attempt==1 else '-'+str(attempt))
            output=base_output.with_name(base_output.stem+'-'+suffix+base_output.suffix)
        job['output']=str(output)
        execution=path.parent/'execute.json'
        relative=str(execution.relative_to(ROOT))
        old=next((q for q in queue['jobs'] if q['id']==job['id']),None)
        if execution.exists() and not old:raise FileExistsError('Each new video needs its own folder; execute.json is already reserved')
        # Existing ready plans are immutable by default; add a new id instead.
        import json,hashlib
        encoded=json.dumps(job,ensure_ascii=False,indent=2).encode('utf-8')
        signature=hashlib.sha256(encoded).hexdigest()
        if old and (old['path']!=relative or old['digest']!=signature):
            raise ValueError('Active batch is append-only: use a new video id; do not overwrite a ready plan')
        from render_profile import pin
        pin(path.parent,read(SETTINGS,{}),contract=job['editorial'].get('camera_contract'))
        write(path,job)
        if not old or not execution.exists() or digest(execution)!=signature:write(execution,job)
        signature=digest(execution)
        value={'id':job['id'],'book_id':job['book_id'],'batch_id':history['batch_id'],'path':relative,'digest':signature,'ready':True,'registered_at':stamp()}
        if not old:queue['jobs'].append(value)
        write(ROOT/'input/000_system/execution.json',queue);write(QUEUE,queue)
        def mark(h):
            book=h['books'][job['book_id']]
            book['videos'].setdefault(job['id'],{'path':relative,'status':'prepared','digest':signature,'prepared_at':stamp()})
            for src in job['sources']:
                c=book['chapters'][src['chapter_id']]
                if job['id'] not in c['used_by']:c['used_by'].append(job['id'])
            book['planning_done']=prepared_count(book)>=book['target_videos'] and all(c['status']=='read' for cid,c in book['chapters'].items() if cid in book.get('task_chapter_ids',book['chapters']))
            save_book(book)
        update(HISTORY,{'version':2,'books':{}},mark)
        return {'job':job['id'],'status':'prepared','batch_id':history['batch_id'],'path':relative}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['scan','summarize','register','validate']);p.add_argument('path',type=Path,nargs='?');p.add_argument('--full',action='store_true');a=p.parse_args()
    result=scan() if a.action=='scan' else summarize(a.path) if a.action=='summarize' else register(a.path) if a.action=='register' else validate_job(a.path)
    if a.action=='scan' and not a.full:
        result={'all_done':result['all_done'],'books_total':len(result['books']),'input_issues':result.get('input_issues',[]),'pending_books':[{'book_id':b['book_id'],'title':b['title'],'project':b['project'],'need_videos':b['need_videos'],'pending_chapters':len(b['chapters_to_read']),'next_chapter':b['chapters_to_read'][:1],'task_packages':b.get('task_packages',[])} for b in result['books'] if not b['planning_done']]}
    if a.action=='validate':result={'job':result['id'],'valid':True}
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
