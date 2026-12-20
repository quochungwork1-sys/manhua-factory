"""Local, resumable queue executor. No OpenAI calls; agent only authors job plans."""
from workspace import workspace_root
import argparse,hashlib,json,os,shutil,subprocess,sys,time,traceback,re
from pathlib import Path
from storage import read,write,update,digest,inside,stamp,locked
import batches
from batch_session import read_policy,save_policy
from production_policy import validate_duration,validate_timeline

ROOT=workspace_root(__file__)
sys.path.insert(0,str(ROOT/'tool/cache/build_lib'))
import psutil

class Stopped(Exception):pass
class WaitingEdit(Exception):pass

def tree_stop(process,kill=False):
    try:children=psutil.Process(process.pid).children(recursive=True)
    except psutil.Error:children=[]
    for child in reversed(children):
        try:child.resume();child.terminate() if not kill else child.kill()
        except psutil.Error:pass
    try:process.terminate() if not kill else process.kill()
    except OSError:pass
    try:process.wait(timeout=4)
    except subprocess.TimeoutExpired:
        for child in children:
            try:child.kill()
            except psutil.Error:pass
        process.kill()

def running_control(cache):
    control=read(cache/'control.json',{})
    if control.get('stop'):raise Stopped()
    while control.get('paused'):
        time.sleep(.2);control=read(cache/'control.json',{})
        if control.get('stop'):raise Stopped()

def run_process(args,env,cache,log):
    running_control(cache)
    # Leave headroom for the model/encoder instead of cascading allocation errors.
    import ctypes
    class MemoryStatus(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ['total','available','commit','available_commit','virtual','available_virtual','extended']]
    memory=MemoryStatus();memory.length=ctypes.sizeof(memory)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)) and min(memory.available,memory.available_commit)<1536*1024**2:
        raise MemoryError('Không đủ bộ nhớ dự phòng (RAM/commit dưới 1,5 GB). Đóng bớt ứng dụng rồi bấm tiếp; giữ nguyên checkpoint.')
    with Path(log).open('ab') as out:
        child=subprocess.Popen([str(x) for x in args],stdout=out,stderr=subprocess.STDOUT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        suspended=False
        try:
            while child.poll() is None:
                control=read(cache/'control.json',{})
                if control.get('stop'):tree_stop(child);raise Stopped()
                if control.get('paused') and not suspended:
                    try:
                        root=psutil.Process(child.pid)
                        for proc in reversed(root.children(recursive=True)+[root]):
                            try:proc.suspend()
                            except psutil.Error:pass
                        suspended=True
                    except psutil.Error:pass
                elif not control.get('paused') and suspended:
                    try:
                        root=psutil.Process(child.pid)
                        for proc in [root]+root.children(recursive=True):
                            try:proc.resume()
                            except psutil.Error:pass
                    except psutil.Error:pass
                    suspended=False
                time.sleep(.2)
            if child.returncode:raise RuntimeError(f'Bước xử lý lỗi ({child.returncode}); xem {log}')
        finally:
            if child.poll() is None:tree_stop(child,kill=True)

def job_logo(job,settings):
    """Resolve the input channel while keeping registered plans immutable."""
    profile=read(Path(settings['skill_root'])/'profiles/default.json')
    history=read(ROOT/'input/000_system/history.json',{})
    book=history.get('books',{}).get(job.get('book_id'),{})
    platform=book.get('platform') if book.get('batch_id')==job.get('batch_id') else job.get('platform')
    if platform:
        logos={name.casefold():logo for name,logo in settings.get('platform_logos',{}).items()}
        if platform.casefold() not in logos:raise ValueError('Missing logo for input platform: '+platform)
        return logos[platform.casefold()]
    rule=settings.get('batch_branding',{}).get(job.get('batch_id'),{})
    titles={name.casefold():logo for name,logo in rule.get('title_overrides',{}).items()}
    return titles.get(job.get('title','').casefold(),rule.get('default_logo',profile.get('logo')))


def materialize(path,job,settings):
    from PIL import Image,ImageOps
    project=path.parent
    for d in ['audio','crops','handoff']:(project/d).mkdir(exist_ok=True)
    write(project/'narration.json',[p['text'] for p in job['narration']])
    from render_profile import load
    profile=load(project,settings,job)
    profile.pop('assets',None)
    default_logo=job_logo(job,settings)
    for shot in job['shots']:
        if not shot.get('recipe'):continue
        output=inside(project/shot['image'],ROOT/'projects');output.parent.mkdir(parents=True,exist_ok=True)
        from image_sources import source_crop
        with source_crop(project,shot['recipe'],ROOT/'projects') as image:image.save(output)
    profile.update(duration=job.get('duration'),outro=None,bgm_enabled=job.get('bgm_enabled',False))
    profile.update(job.get('render',{}))
    profile.update(logo=default_logo,outro=None,assets={})
    if not settings.get('allow_test_resolution',False):
        portrait=profile['width']<profile['height']
        profile['width'],profile['height']=(1080,1920) if portrait else (1920,1080)
        profile['fps']=60
        if not job.get('render',{}).get('caption'):
            profile['caption'].update(size=225 if portrait else 150,black_outline=11 if portrait else 8,outer_outline=14 if portrait else 10)
    if job.get('music'):profile.update(music=job['music'],music_gain=job.get('music_gain',.12))
    write(project/'profile.json',profile)
    text=f"{job['title']}\n\n"+'\n\n'.join(p['text'] for p in job['narration'])
    (project/'handoff/KICH-BAN.txt').write_text(text,encoding='utf-8-sig')
    write(project/'handoff/EDITORIAL.json',job['editorial'])

def make_timeline(path,job,output):
    project=path.parent;rows=read(project/'audio/aligned.json');profile=read(project/'profile.json')
    settings=read(ROOT/'settings.json')
    if not settings.get('allow_test_resolution',False):
        portrait=profile['width']<profile['height']
        profile.update(width=1080 if portrait else 1920,height=1920 if portrait else 1080,fps=60,outro=None,ending='title_only')
        profile.pop('outro_gain',None)
        if not job.get('render',{}).get('caption'):
            profile['caption'].update(size=225 if portrait else 150,black_outline=11 if portrait else 8,outer_outline=14 if portrait else 10)
    fps=profile['fps'];cursor=.15;words=[]
    for row in rows:
        # New TTS already includes punctuation pauses; retain legacy audio spacing.
        row['start']=round(cursor*fps)/fps;row['end']=row['start']+row['duration']
        gap=0 if row.get('speech_rhythm_version',0)>=1 else .18
        cursor=row['end']+gap
        for w in row['words']:
            if w['end']<=w['start']:raise ValueError(f'Timing chưa đạt: câu {row["index"]}, từ {w["text"]}; tool không bịa timing')
            item=dict(w);item['start']+=row['start'];item['end']+=row['start'];item['phrase']=row['index'];words.append(item)
    natural=rows[-1]['end']+.4
    duration=round(natural*fps)/fps if job.get('duration') is None else round(job['duration']*fps)/fps
    if duration<natural-.4:raise ValueError('Lời đọc vượt thời lượng yêu cầu')
    validate_duration(job,duration)
    def anchor(value,cue=None):
        if value>=len(rows):return duration
        i=int(value);fraction=value-i
        if cue:
            tokens=[];starts=[]
            for word in rows[i]['words']:
                for token in re.findall(r'\w+',word['text'].casefold()):
                    tokens.append(token);starts.append(word['start'])
            needle=re.findall(r'\w+',cue.casefold())
            matches=[j for j in range(len(tokens)-len(needle)+1) if needle and tokens[j:j+len(needle)]==needle]
            if len(matches)!=1:raise ValueError(f'Cue ảnh phải khớp duy nhất ở câu {i}: {cue}')
            return round((rows[i]['start']+starts[matches[0]])*fps)/fps
        a=rows[i]['start'] if i else 0
        b=rows[i+1]['start'] if i+1<len(rows) else duration
        return round((a+(b-a)*fraction)*fps)/fps
    shots=[]
    for s in job['shots']:
        value={k:v for k,v in s.items() if k not in ['recipe','from_phrase','to_phrase','from_cue','to_cue']}
        value.update(start=anchor(s['from_phrase'],s.get('from_cue')),end=anchor(s['to_phrase'],s.get('to_cue')),easing=s.get('easing','linear'))
        from production_policy import ending_cover
        if ending_cover(job,s):value['ending_cover']=True
        if value['end']<=value['start']:raise ValueError('Ảnh không có thời lượng sau khi căn cue theo giọng đọc')
        shots.append(value)
    profile.update(logo=job_logo(job,read(ROOT/'settings.json')),assets={},duration=duration,content_frames=round(duration*fps),outro_frames=0,phrases=rows,shots=shots,words='words.json',output=str(output),outro=None)
    write(project/'words.json',words);write(project/'timeline.json',profile)

def publish_review(project,output):
    job=read(project/'execute.json',read(project/'job.json',{}))
    lines=[p['text'] for p in job['narration']];timeline=read(project/'timeline.json',{})
    if timeline.get('edit'):lines=[p['text'] for p in timeline['phrases']]
    text='\n\n'.join(lines)+'\n'
    target=output.with_suffix('.txt');temp=target.with_name(target.name+'.tmp')
    temp.write_text(text,encoding='utf-8-sig');os.replace(temp,target)
    from thumbnail_package import publish
    publish(project,output)
    return target


def verify(project,output):
    m=read(project/'timeline.json')
    data=json.loads(subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(output)],capture_output=True,check=True).stdout)
    validate_duration(read(project/'execute.json',{}),float(data['format']['duration']),'MP4')
    v=next(s for s in data['streams'] if s['codec_type']=='video');n,d=map(int,v['avg_frame_rate'].split('/'))
    assert [v['width'],v['height']]==[m['width'],m['height']]
    assert int(v['nb_frames'])==round(m['duration']*m['fps']) and abs(n/d-m['fps'])<1e-6
    assert abs(float(data['format']['duration'])-m['duration'])<.05
    assert any(s['codec_type']=='audio' for s in data['streams'])
    publish_review(project,output)
    write(project/'handoff/OUTPUT-CHECK.json',{'verified_at':stamp(),'output':str(output),'duration':m['duration'],'frames':int(v['nb_frames']),'bgm':m.get('bgm_enabled',False),'ending':'title_only'})

def cleanup_sources(state):
    if read(ROOT/'settings.json',{}).get('workflow')=='task-v2':
        from task_protocol import finish
        with locked(ROOT/'tool/cache/batch.lock'):return finish(ROOT,state)
    if not read(ROOT/'settings.json',{}).get('archive_input_after_verified_render',True):return []
    with locked(ROOT/'tool/cache/batch.lock'):
        archived=batches.archive_finished(ROOT,state)
        batches.ensure(ROOT)
        return archived


def save_unsaved_edits(state,file,settings):
    """Stopped between "exported" and "edit saved": finish that first. Runs before the queue is
    replaced by a new batch, because the stopped video may belong to an earlier batch."""
    from edit_zip import unsaved,complete_video
    from task_protocol import log
    queue=read(ROOT/'input/000_system/execution.json',{'jobs':[]})['jobs']
    history=read(ROOT/'input/000_system/history.json',{'books':{}})
    known=[q for q in queue if history.get('books',{}).get(q['book_id'],{}).get('videos',{}).get(q['id'],{}).get('status') not in {'superseded','deleted'}]
    found=list(unsaved(ROOT,known,state.get('jobs',{}),batches.completed))
    if not found:return
    import edit_project;edit_project.geometry(settings)
    for q,row,path in found:
        try:
            saved,removed=complete_video(ROOT,q,row,path.parent,read(path))
            row.pop('cache_cleanup_error',None);write(file,state)
            log(ROOT,'edit_saved',job=q['id'],path=str(saved),cleaned=removed,retried=True)
        except Exception as exc:
            row['cache_cleanup_error']=str(exc);state['edit_warning']='Video đã xuất nhưng chưa ghi được bản chỉnh vào ZIP; giữ file tạm: '+str(exc);write(file,state)
            log(ROOT,'edit_save_failed',job=q['id'],error=str(exc),traceback=traceback.format_exc())

def execute(root=None):
    global ROOT
    if root:ROOT=Path(root).resolve()
    import inventory
    inventory.ROOT=ROOT;inventory.HISTORY=ROOT/'input/000_system/history.json';inventory.QUEUE=ROOT/'queue.json';inventory.SETTINGS=ROOT/'settings.json'
    settings=read(ROOT/'settings.json');cache=ROOT/'tool/cache';cache.mkdir(parents=True,exist_ok=True)
    with locked(cache/'batch.lock'):batches.ensure(ROOT)
    file=cache/'run_state.json';state=read(file,{'version':1,'jobs':{}})
    # The GUI may have created only session/status fields on a fresh install.
    state.setdefault('jobs',{})
    state.pop('error',None);state.pop('cleanup_warning',None);state.pop('edit_job',None);state.pop('edit_warning',None)
    def status(**values):
        before=tuple(state.get(k) for k in ['status','current_job','step','message'])
        state.update(values,worker_pid=os.getpid(),updated_at=stamp());write(file,state)
        if before!=tuple(state.get(k) for k in ['status','current_job','step','message']):
            from task_protocol import log
            log(ROOT,'worker_status',status=state.get('status'),job=state.get('current_job'),step=state.get('step'),message=state.get('message'))
    initial_queue=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
    initial_units=sum(6 if state.get('jobs',{}).get(q['id'],{}).get('status')=='completed' else sum(v=='done' for v in state.get('jobs',{}).get(q['id'],{}).get('steps',{}).values()) for q in initial_queue.get('jobs',[]) if q.get('ready') and state.get('jobs',{}).get(q['id'],{}).get('digest')==q.get('digest'))
    status(status='running',message='Đang kiểm tra hàng đợi',tts_error=False,run_started_epoch=time.time(),run_start_units=initial_units)
    failed=set()
    try:
        from native_tools import environment
        runtime_env=environment(ROOT)
        from manual_packages import import_all
        if settings.get('workflow')=='task-v2':
            from task_protocol import finish
            with locked(cache/'batch.lock'):finish(ROOT,state)
            if settings.get('edit_before_export'):save_unsaved_edits(state,file,settings)
        from task_batch import discover,refresh_queue
        policy=read_policy(ROOT)
        frozen=policy.get('mode')=='frozen'
        selected=set(policy.get('selected_task_ids') or ()) if frozen else None
        paths=policy.get('selected_task_sources') or {}
        if frozen:
            if not selected:
                status(status='paused',message='Không có video đã chọn để xử lý.',
                       current_job=None,step=None,active_task_ids=[])
                return
            missing_bindings=selected-set(paths)
            if missing_bindings:
                raise ValueError('Video chưa được gắn ZIP nguồn: '+', '.join(sorted(missing_bindings)))
            allowed_paths={paths[jid] for jid in selected}
        else:
            allowed_paths=None
        status(message='Đang kiểm tra ZIP của mẻ đã chọn')
        # No discovery, import, rewriting or validation of unselected new ZIPs.
        preflight=discover(ROOT,reject_invalid=True,allowed_paths=allowed_paths)
        from task_batch import recycled_selected_ids
        rejected_ids=set()
        def retire_recycled(records):
            nonlocal selected
            if not frozen:return
            dropped=recycled_selected_ids(records,paths) & selected
            if not dropped:return
            rejected_ids.update(dropped)
            selected-=dropped
            for jid in dropped:
                old=state.setdefault('jobs',{}).setdefault(jid,{})
                if old.get('status')!='completed':
                    old.update(status='cancelled',error='ZIP tác vụ lỗi đã đưa vào Thùng rác Windows')
            selection=read_policy(ROOT)
            sources={jid:paths[jid] for jid in selected}
            save_policy(ROOT,selected,mode='frozen',
                        cancelled=set(selection.get('cancelled_task_ids',()))|dropped,
                        task_sources=sources)
            status(active_task_ids=sorted(selected),total=len(selected))
        retire_recycled(preflight.get('rejected',[]))
        from batch_import import import_selected
        imported,blocked_ids=import_selected(ROOT,state,selected,paths,preflight,import_all)
        retire_recycled(imported.get('rejected',[]))
        discovered=preflight
        # Do NOT call refresh_queue for a frozen mẻ: it would retire previously
        # registered, deferred or temporarily missing jobs from execution.json.
        if not frozen:refresh_queue(ROOT,discovered)
        imported_prefixes={hashlib.sha256(p['package'].encode()).hexdigest()[:16] for p in imported['packages']}
        # A previous session may contain prepared work already registered in
        # execution.json. Never equate a cached import list with batch membership.
        eligible={j['id'] for j in discovered.get('jobs',[]) if j.get('id')}
        if imported_prefixes:
            eligible |= {j['id'] for j in discovered.get('jobs',[])
                         if j.get('id','').split('-',1)[0] in imported_prefixes}
        if selected is not None:
            # Rendering strictly follows the session selected at idle startup.
            # import_all may register future tasks, but never render them here.
            task_ids=eligible & set(selected)
        else:
            task_ids=eligible
        task_ids-=blocked_ids
        selected_queue=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
        units=sum(6 if state.get('jobs',{}).get(q['id'],{}).get('status')=='completed'
                  else sum(v=='done' for v in state.get('jobs',{}).get(q['id'],{}).get('steps',{}).values())
                  for q in selected_queue.get('jobs',[]) if q['id'] in task_ids
                  and q.get('ready') and state.get('jobs',{}).get(q['id'],{}).get('digest')==q.get('digest'))
        status(active_task_ids=sorted(task_ids),run_start_units=units,
               run_started_epoch=time.time(),total=len(task_ids))
        import_errors='; '.join(Path(e['path']).name+' • '+e['error'] for e in imported['errors'])
        if selected is not None and not task_ids:
            if import_errors:
                status(status='needs_attention',message='ZIP đã bỏ qua: '+import_errors,current_job=None,step=None)
            elif rejected_ids:
                status(status='completed',
                       message=f'Đã loại {len(rejected_ids)} video thuộc ZIP lỗi vào Thùng rác; mẻ không còn video.',
                       current_job=None,step=None,active_task_ids=[])
            else:
                status(status='paused',message='Không tìm thấy video đã chọn trong INPUT; không tự nhận mẻ mới.',
                       current_job=None,step=None)
            return
        while True:
            running_control(cache)
            queued=read(ROOT/'input/000_system/execution.json',read(ROOT/'queue.json',{'jobs':[]}))['jobs']
            history=read(ROOT/'input/000_system/history.json',{'books':{}})
            queued=[q for q in queued if q['id'] in task_ids and history.get('books',{}).get(q['book_id'],{}).get('videos',{}).get(q['id'],{}).get('status') not in {'superseded','deleted'}]
            pending=[q for q in queued if q.get('ready') and q['id'] not in failed and not batches.completed(state['jobs'].get(q['id'],{}),q)]
            if not pending:break
            q=pending[0];step='validate';env={};edited=editing=False
            job_cache=cache/'jobs'/q['id']
            current=state.setdefault('jobs',{}).setdefault(q['id'],{'digest':q.get('digest'),'steps':{}})
            try:
                path=inside(ROOT/q['path'],ROOT/'projects');job=inventory.validate_job(path)
                if digest(path)!=q['digest']:raise ValueError('Job JSON changed after registration; register again')
                old=state['jobs'].get(q['id'],{})
                current=old if old.get('digest')==q['digest'] else {'digest':q['digest'],'steps':{}}
                current.setdefault('steps',{})
                if current.get('status')=='completed' and not batches.completed(current,q):
                    current['steps'].pop('render',None);current['steps'].pop('verify',None);current['status']='pending'
                state['jobs'][q['id']]=current
                job_cache=cache/'jobs'/q['id'];job_cache.mkdir(parents=True,exist_ok=True)
                env=dict(runtime_env,PYTHONUTF8='1',PYTHONUNBUFFERED='1',CODEX_RENDER_CACHE=str(job_cache/'render'),CODEX_TTS_CACHE=str(cache/'tts'),CODEX_AUDIO_CACHE=str(job_cache/'audio'),CODEX_ALIGN_CACHE=str(cache/'alignment'),CODEX_MODEL_DIR=settings['model_dir'])
                env['CODEX_TTS_URL']=settings.get('tts_url','http://192.168.1.67:8002/api2/convert-tts')
                skill=Path(settings['skill_root']);python=settings['python'];project=path.parent
                if current['steps'].get('align')=='done' and current.get('status')!='completed':
                    aligned=read(project/'audio/aligned.json',[])
                    if not aligned or any(not row.get('words') or any(w['end']<=w['start'] for w in row['words']) for row in aligned):
                        for checkpoint in ['align','timeline','render','verify']:current['steps'].pop(checkpoint,None)
                # Off and never edited: none of the editor's code is reached.
                editing=settings.get('workflow')=='task-v2' and bool(settings.get('edit_before_export'))
                if editing or (project/'edit').is_dir() or (project/'edit-seed').is_dir():
                    import edit_project
                    edit_project.geometry(settings);seed=edit_project.seed(project)
                    edited=editing or edit_project.load(project) is not None or bool(seed and seed.get('tu_goi'))
                    if edited and current['steps'] and not (project/'audio/aligned.json').is_file():current['steps']={}
                from output_layout import resolve as resolve_output
                output=resolve_output(ROOT,project,job);output.parent.mkdir(parents=True,exist_ok=True)
                # Refresh only derived steps if the configured logo changed.
                previous=read(project/'timeline.json',{})
                expected_logo=job_logo(job,settings)
                changed_output=bool(previous.get('outro'))
                if not settings.get('allow_test_resolution',False):
                    portrait=previous.get('width',1080)<previous.get('height',1920)
                    expected_size=(1080,1920) if portrait else (1920,1080)
                    changed_output=changed_output or (previous.get('width'),previous.get('height'))!=expected_size or previous.get('fps')!=60
                if changed_output or previous.get('logo')!=expected_logo or previous.get('output')!=str(output):
                    for obsolete in ['timeline','render','verify']:current['steps'].pop(obsolete,None)
                words=max(1,sum(len(n['text'].split()) for n in job.get('narration',[])))
                current.setdefault('step_units',{}).update(materialize=max(1,sum(s['recipe']['crop'][2]*s['recipe']['crop'][3] for s in job.get('shots',[]) if s.get('recipe'))),tts=words,align=words,timeline=max(1,len(job.get('shots',[]))))
                steps=['materialize','tts','align','timeline','render','verify']
                for step in steps:
                    if current['steps'].get(step)=='done':continue
                    if step=='render':
                        timing_plan=read(project/'timeline.json')
                        latest_settings=read(ROOT/'settings.json',{})
                        if latest_settings.get('caption_theme') is not None:
                            from caption_theme_settings import apply_theme
                            timing_plan=apply_theme(timing_plan,latest_settings['caption_theme'])
                            write(project/'timeline.json',timing_plan)
                        elif timing_plan.get('caption',{}).get('custom_theme'):
                            original=read(project/'profile.json',{})
                            timing_plan['caption']=original.get('caption',{})
                            write(project/'timeline.json',timing_plan)
                        if edited:
                            edit,timing_plan=edit_project.prepare(ROOT,project,job,settings)
                            if editing and edit['trang_thai']!='duyet':raise WaitingEdit()
                        current['step_units']['render']=max(1,timing_plan['content_frames']*timing_plan['width']*timing_plan['height'])
                    if step=='verify' and output.is_file():current['step_units']['verify']=max(1,output.stat().st_size)
                    if step=='render':validate_timeline(job,read(project/'timeline.json'))
                    running_control(cache);current['status']='running';current['step']=step;current['step_started_epoch']=time.time()
                    status(current_job=q['id'],step=step,message=f'{job["title"]} • {step}',completed=sum(state['jobs'].get(entry['id'],{}).get('status')=='completed' for entry in queued if entry.get('ready')),total=len(queued))
                    if step=='materialize':
                        materialize(path,job,settings)
                        if edited:write(project/'narration.json',edit_project.seed_narration(project,[p['text'] for p in job['narration']]))
                    elif step=='timeline' and edited and edit_project.seed(project):edit_project.base_timeline(ROOT,project,job,output,make_timeline)
                    elif step=='timeline':make_timeline(path,job,output)
                    elif step=='verify':verify(project,output)
                    else:
                        script={'tts':'tts.py','align':'align.py','render':'edit_export.py' if edited else 'edit_render.py'}[step]
                        arg=project/'timeline.json' if step=='render' else project
                        if step=='render':
                            from output_versions import keep_previous
                            previous_mp4=keep_previous(output)
                            if previous_mp4:
                                from task_protocol import log
                                log(ROOT,'mp4_preserved',job=q['id'],path=str(previous_mp4))
                        run_process([python,skill/'scripts'/script,arg],env,cache,job_cache/'execution.log')
                    current.setdefault('step_seconds',{})[step]=max(.001,time.time()-current['step_started_epoch'])
                    if step=='render':
                        from statistics import median
                        rates={}
                        for timing_path in (job_cache/'render').glob('*.log.timing.json'):
                            timing=read(timing_path,{})
                            if timing.get('success') and timing.get('started',0)>=current['step_started_epoch'] and timing.get('frames',0)>0 and timing.get('seconds',0)>0:
                                kind='scene' if timing_path.name.startswith('scene-') else 'transition' if timing_path.name.startswith('transition-build.') else 'final' if timing_path.name.startswith('final.') else 'visual'
                                rates.setdefault(kind,[]).append(timing['seconds']/timing['frames'])
                        current['render_rates']={kind:median(values) for kind,values in rates.items()}
                    current['steps'][step]='done';write(file,state)
                info=output.stat()
                deliverables=[output,output.with_suffix('.txt'),output.with_name(output.stem+'-thumbnail-prompt.txt')]
                deliverables += [output.with_name(output.stem+f'-thumb-ref-{i}.png') for i in range(1,len(job.get('thumbnail',{}).get('shot_indices',[]))+1)]
                snapshots=[{'path':str(f),'size':f.stat().st_size,'mtime_ns':f.stat().st_mtime_ns,'digest':digest(f)} for f in deliverables]
                current.update(status='completed',output=str(output),output_size=info.st_size,output_mtime_ns=info.st_mtime_ns,output_digest=digest(output),deliverables=snapshots,finished_at=stamp());status(message='Đã xuất xong '+q['id'])
                def rendered(h):h['books'][q['book_id']]['videos'][q['id']]['render_status']='completed'
                update(ROOT/'input/000_system/history.json',{'books':{}},rendered)
                if settings.get('workflow')=='task-v2':
                    from task_protocol import finish,log
                    # A package can span resumed sessions. Completed siblings
                    # outside this session are still required to seal its ZIP.
                    with locked(cache/'batch.lock'):finish(ROOT,state)
                    log(ROOT,'video_completed',job=q['id'],output=str(output))
                if editing:
                    # Edit saved into the ZIP first; only then is this video's work removed.
                    from edit_zip import complete_video
                    try:
                        saved,removed=complete_video(ROOT,q,current,project,job)
                        current.pop('cache_cleanup_error',None);write(file,state)
                        log(ROOT,'edit_saved',job=q['id'],path=str(saved),cleaned=removed)
                    except Exception as exc:
                        current['cache_cleanup_error']=str(exc);state['edit_warning']='Video đã xuất nhưng chưa ghi được bản chỉnh vào ZIP; giữ file tạm: '+str(exc);write(file,state)
                        log(ROOT,'edit_save_failed',job=q['id'],error=str(exc),traceback=traceback.format_exc())
                    continue
                try:
                    from cache_cleanup import cleanup_completed_job
                    if cleanup_completed_job(ROOT,q,current,job,state=state):
                        current.pop('cache_cleanup_error',None)
                        write(file,state)
                        from task_protocol import log
                        log(ROOT,'job_cache_cleaned',job=q['id'])
                except Exception as exc:
                    current['cache_cleanup_error']=str(exc)
                    write(file,state)
                    from task_protocol import log
                    log(ROOT,'job_cache_cleanup_failed',job=q['id'],error=str(exc))

            except Stopped:raise
            except WaitingEdit:
                current['status']='pending';current.pop('error',None)
                status(status='waiting_edit',edit_job=q['id'],current_job=None,step=None,message='Chờ bạn chỉnh: '+job['title'])
                return
            except Exception as exc:
                message=str(exc)
                if editing and step in ('render','verify') and edit_project.load(project):
                    # Keep the edit and let the person fix it; never skip to the next video.
                    from task_protocol import log
                    log(ROOT,'edit_export_failed',job=q['id'],step=step,error=message,traceback=traceback.format_exc())
                    edit=edit_project.load(project);edit.update(trang_thai='cho',loi=message[-600:]);edit_project.save(project,edit)
                    for done in ('render','verify'):current['steps'].pop(done,None)
                    current.update(status='pending',error=message)
                    status(status='waiting_edit',edit_job=q['id'],current_job=None,step=None,message='Xuất chưa được, mở lại màn chỉnh: '+message[-200:])
                    return
                tail=(job_cache/'execution.log').read_text(encoding='utf-8',errors='replace')[-6000:] if (job_cache/'execution.log').exists() else ''
                offline=step=='tts' and bool(re.search(r'Không kết nối|ConnectionError|ReadTimeout|ConnectTimeout|WinError 10061|Connection refused|(?:408|429|500|502|503|504) (?:Server|Client) Error',tail,re.I))
                if offline:
                    from urllib.parse import urlsplit
                    message='TTS '+urlsplit(env['CODEX_TTS_URL']).netloc+' chưa sẵn sàng hoặc đang lỗi. Kiểm tra dịch vụ rồi bấm tiếp; giữ nguyên tiến độ.'
                from task_protocol import log
                log(ROOT,'video_failed',job=q['id'],step=step,error=message,traceback=traceback.format_exc())
                current.update(status='failed',step=step,error=message);failed.add(q['id']);status(message=message)
                job_cache.mkdir(parents=True,exist_ok=True)
                (job_cache/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
                source=paths.get(q['id'])
                siblings={jid for jid,p in paths.items() if p==source} if source else {q['id']}
                task_ids-=siblings
                pending=[entry for entry in pending if entry['id'] in task_ids]
                state.setdefault('skipped_packages',[]).append({'path':source,'job':q['id'],'error':message})
                if offline:break
                if isinstance(exc,MemoryError) or re.search(r'MemoryError|mkl_malloc|Unable to allocate|could not create decoder object',tail,re.I):break
        state.pop('cleanup_warning',None)
        if state.get('edit_warning'):state['cleanup_warning']=state.pop('edit_warning')
        try:
            deleted=cleanup_sources(state)
        except Exception as exc:deleted=[];state['cleanup_warning']=str(exc)
        choices=read(cache/'archive_choices.json',{})
        active_batch=read(ROOT/'input/000_system/history.json',{}).get('batch_id')
        conflicts=[c for c in read(cache/'archive_conflicts.json',{'items':[]})['items'] if c.get('batch_id')==active_batch and choices.get(c['id']) not in ['keep_input','keep_done'] and Path(c['input']).exists()]
        if settings.get('workflow')=='task-v2':conflicts=[]
        finalization=read(cache/'archive_state.json',{})
        stage=None if settings.get('workflow')=='task-v2' else finalization.get('status')
        outcome='needs_attention' if import_errors or failed or state.get('cleanup_warning') or stage=='blocked' else 'needs_choice' if conflicts else stage if stage in ['waiting_plan','waiting_render'] else 'paused' if stage=='moving' else 'completed'
        message=('Có '+str(len(failed))+' video lỗi: '+'; '.join(job_id+' • '+state['jobs'][job_id].get('step','')+': '+state['jobs'][job_id].get('error','') for job_id in sorted(failed))) if failed else state.get('cleanup_warning') or (finalization.get('reason') if stage else None) or ('Có file trùng cần chọn bản giữ lại' if conflicts else 'Mẻ chưa hoàn tất' if import_errors else 'Đã hoàn thành mẻ; đã chuyển các ZIP tác vụ hoàn tất sang OUTPUT')
        if rejected_ids:message+=f' • Đã hủy {len(rejected_ids)} video thuộc tác vụ lỗi (xem nhật ký)'
        if import_errors:message+=' • Gói chưa nhập/dọn chưa xong: '+import_errors
        status(status=outcome,message=message,tts_error=any(state['jobs'][jid].get('step')=='tts' for jid in failed),current_job=None,step=None,archived_sources=deleted,completed=sum(state['jobs'].get(entry['id'],{}).get('status')=='completed' for entry in queued if entry.get('ready')))
    except Stopped:status(status='paused',message='Đã lưu tiến độ. Bấm để tiếp tục.')
    except Exception as exc:status(status='needs_attention',message=str(exc),error=traceback.format_exc())
    finally:state['worker_pid']=None;write(file,state)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);args=p.parse_args()
    try:
        with locked((args.root or ROOT)/'tool/cache/worker.lock'):execute(args.root)
    except Exception as exc:
        cache=(args.root or ROOT)/'tool/cache';cache.mkdir(parents=True,exist_ok=True)
        (cache/'startup-error.log').write_text(traceback.format_exc(),encoding='utf-8')
        try:state=read(cache/'run_state.json',{'jobs':{}})
        except Exception:state={'jobs':{}}
        state.update(status='needs_attention',worker_pid=None,message='Lỗi cấu hình/JSON: '+str(exc));write(cache/'run_state.json',state)
        raise SystemExit(1)
