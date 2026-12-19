"""Manual cleanup recycles; verified completed-package job caches are deleted."""
import ctypes,json,os,shutil
from pathlib import Path
from storage import inside,read,write,stamp

def linked(p):return p.is_symlink() or p.is_junction()

def recycle(path,root):
    path=inside(path,root)
    if linked(path):raise ValueError('Không dọn liên kết thư mục: '+str(path))
    if not path.exists():return
    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_=[('hwnd',ctypes.c_void_p),('wFunc',ctypes.c_uint),('pFrom',ctypes.c_wchar_p),('pTo',ctypes.c_wchar_p),('fFlags',ctypes.c_ushort),('fAnyOperationsAborted',ctypes.c_bool),('hNameMappings',ctypes.c_void_p),('lpszProgressTitle',ctypes.c_wchar_p)]
    request=SHFILEOPSTRUCTW(None,3,str(path)+'\0\0',None,0x40|0x10|0x4|0x400,False,None,None)
    code=ctypes.windll.shell32.SHFileOperationW(ctypes.byref(request))
    if code or request.fAnyOperationsAborted or path.exists():raise OSError(f'Không đưa vào Thùng rác ({code}): {path}')

def walk_files(folder):
    if not folder.is_dir() or linked(folder):return
    for p in folder.iterdir():
        if linked(p):continue
        if p.is_dir():yield from walk_files(p)
        elif p.is_file():yield p

def protected_output(path):
    name=path.name.casefold()
    if path.suffix.lower()=='.zip':return True
    if path.suffix.lower()=='.mp4' and not name.endswith('.partial.mp4'):return True
    if path.suffix.lower() in {'.png','.jpg','.jpeg','.webp'} and any(s in name for s in ['thumbnail','thumb-ref','thum-ref']):return True
    if path.suffix.lower()=='.txt':
        return 'prompt' in name or path.with_suffix('.mp4').exists()
    return False

def candidates(root):
    root=Path(root).resolve();paths=[]
    projects=root/'projects'
    if projects.exists():paths.extend(p for p in projects.iterdir() if not linked(p) and p.name!='000_system')
    cache=root/'tool/cache'
    for name in ['jobs','tests','build','queue-backups','manual-export-errors']:
        p=cache/name
        if p.exists() and not linked(p):paths.append(p)
    for path in walk_files(root/'output'):
        if not protected_output(path):paths.append(path)
    return paths

def cleanup(root):
    from video_library import idle_worker
    from storage import locked
    from task_protocol import log
    root=Path(root).resolve();removed=[];errors=[]
    with idle_worker(root),locked(root/'tool/cache/manual-import.lock'),locked(root/'tool/cache/batch.lock'):
        for path in candidates(root):
            try:recycle(path,root);removed.append(str(path.relative_to(root)))
            except Exception as exc:errors.append(str(exc))
        # Disposable plans may have disappeared. Rebuild solely from input tasks.
        queue=read(root/'input/000_system/execution.json',{'jobs':[]})
        queue['jobs']=[q for q in queue['jobs'] if (root/q['path']).is_file()]
        write(root/'input/000_system/execution.json',queue);write(root/'queue.json',queue)
        history=read(root/'input/000_system/history.json',{'books':{}})
        history['books']={bid:b for bid,b in history.get('books',{}).items() if (root/b['project']).is_dir()};write(root/'input/000_system/history.json',history)
        ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}})
        ledger['packages']={pid:r for pid,r in ledger['packages'].items() if r.get('status')=='completed' or all(any(q['id']==j for q in queue['jobs']) for j in r.get('jobs',[]))};write(ledger_path,ledger)
        state=read(root/'tool/cache/run_state.json',{'jobs':{}})
        state.update(status='idle',worker_pid=None,current_job=None,step=None,message='Đã dọn cache; quét lại ZIP tác vụ')
        retained={q['id'] for q in queue['jobs']}
        state['jobs']={j:v for j,v in state.get('jobs',{}).items() if j in retained}
        state['active_task_ids']=[j for j in state.get('active_task_ids',[]) if j in retained]
        state['total']=len(state['active_task_ids'])
        state['completed']=sum(state['jobs'].get(j,{}).get('status')=='completed' for j in state['active_task_ids'])
        write(root/'tool/cache/run_state.json',state)
        write(root/'input/000_system/cache-cleanup.json',{'at':stamp(),'recycled':removed,'errors':errors});log(root,'cache_cleanup',recycled=len(removed),errors=errors)
    return {'recycled':len(removed),'errors':errors}


def completed_cache_target(root,q,current,job):
    """Validate published files and a single disposable job-cache directory."""
    from batches import completed
    root=Path(root).resolve()
    if not completed(current,q):raise ValueError('Video chưa đủ thành phẩm hợp lệ để dọn cache')
    output=Path(current['output'])
    indices=job.get('thumbnail',{}).get('shot_indices',[])
    required=[output,output.with_suffix('.txt'),output.with_name(output.stem+'-thumbnail-prompt.txt')]
    required += [output.with_name(output.stem+f'-thumb-ref-{i}.png') for i in range(1,len(indices)+1)]
    recorded={str(Path(item['path'])) for item in current.get('deliverables',[])}
    if not 1<=len(indices)<=3 or any(str(f) not in recorded or not f.is_file() or f.stat().st_size==0 for f in required):
        raise ValueError('Thiếu text/prompt/ảnh tham chiếu; giữ cache video')
    ident=q['id']
    if not ident or Path(ident).name!=ident or ident in {'.','..'}:raise ValueError('Job ID không an toàn')
    # Check lexical ancestors before resolving: never follow junctions/symlinks.
    cache=root/'tool/cache'
    for folder in [cache,cache/'jobs',cache/'jobs'/ident]:
        if linked(folder):raise ValueError('Không dọn cache qua liên kết: '+str(folder))
    target=cache/'jobs'/ident
    if not target.exists():return None
    resolved=target.resolve();jobs_root=(cache/'jobs').resolve()
    if resolved.parent!=jobs_root or not resolved.is_relative_to(root) or resolved==jobs_root:
        raise ValueError('Cache job nằm ngoài phạm vi được xóa')
    for parent,dirs,files in os.walk(resolved,followlinks=False):
        for name in dirs+files:
            if linked(Path(parent)/name):raise ValueError('Cache job chứa liên kết; giữ nguyên')
    return resolved


def cleanup_completed_job(root,q,current,job,state=None):
    """Worker-only: permanently delete caches only after the whole ZIP seals."""
    from batches import completed
    from task_protocol import log
    root=Path(root).resolve()
    if not read(root/'settings.json',{}).get('auto_clean_job_cache',False):return False
    ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
    records=[r for r in ledger.get('packages',{}).values() if q['id'] in r.get('jobs',[])]
    if len(records)!=1:raise ValueError('Không xác định được ZIP duy nhất của video; giữ cache')
    record=records[0]
    if record.get('status')!='completed':return False
    state=state if state is not None else read(root/'tool/cache/run_state.json',{'jobs':{}})
    queue={entry['id']:entry for entry in read(root/'input/000_system/execution.json',{'jobs':[]})['jobs']}
    ids=record.get('jobs',[])
    if not ids or any(ident not in queue or not completed(state.get('jobs',{}).get(ident,{}),queue[ident]) for ident in ids):return False
    # Validate every sibling and every cache path before deleting the first.
    targets=[]
    for ident in ids:
        entry=queue[ident];saved=state['jobs'][ident]
        plan=job if ident==q['id'] else read(root/entry['path'])
        target=completed_cache_target(root,entry,saved,plan)
        if target is not None:targets.append((ident,target,saved))
    for ident,target,saved in targets:
        # Resolve/check again immediately before the irreversible operation.
        if target.resolve().parent!=(root/'tool/cache/jobs').resolve() or linked(target):
            raise ValueError('Cache job thay đổi vị trí; dừng xóa')
        shutil.rmtree(target)
        saved.update(cache_cleaned_at=stamp(),cache_cleanup_mode='permanent_after_zip')
        log(root,'job_cache_deleted',job=ident,package_jobs=ids)
    return bool(targets)
