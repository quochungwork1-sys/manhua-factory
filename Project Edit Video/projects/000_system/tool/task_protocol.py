"""Canonical task naming, synchronized data and per-task completion. No rendering."""
import copy,hashlib,json,os,re,zipfile
from decimal import Decimal
from pathlib import Path
from storage import read,write,digest,inside,stamp

def chapter_span(numbers):
    ordered=sorted({Decimal(str(n)) for n in numbers})
    if not ordered:raise ValueError('Không xác định được chap dùng trong tác vụ')
    label=lambda n:format(n.normalize(),'f')
    if len(ordered)>1 and all(n==int(n) for n in ordered) and ordered==list(map(Decimal,range(int(ordered[0]),int(ordered[-1])+1))):return label(ordered[0])+'-'+label(ordered[-1])
    return '+'.join(map(label,ordered))

def task_base(path):
    stem=Path(path).stem
    stem=re.sub(r'(?:^|[\s_-]+)(?:tác[\s_-]*vụ|tac[\s_-]*vu)$','',stem,flags=re.I).strip(' ._-')
    if not stem:raise ValueError('Tên tác vụ cần có phần tên ngoài hậu tố tác vụ')
    return stem


def metadata(data,generation=None):
    from manual_packages import source_chapter_number
    m=data['manifest'];images={i['id']:i for i in m['source_images']};archives={a['id']:a for a in m['source_archives']}
    used={sid for job,_ in data['jobs'] for shot in job['shots'] for sid in shot['recipe']['source_ids']}
    numbers=[source_chapter_number(archives[images[s]['archive_id']]['filename']) for s in used]
    if any(n is None for n in numbers):raise ValueError('Tên ZIP nguồn cần có số chap rõ ràng')
    generation=generation if generation is not None else m.get('generation',1)
    if type(generation) is not int or generation<1:raise ValueError('generation phải là số nguyên từ 1')
    title=data.get('folder',data['path'].parent).name;span=chapter_span(numbers);base=task_base(data['path'])
    return {'package_id':m['package_id'],'title':title,'chapters':span,'generation':generation,'base':base,'filename':data['path'].name,'videos':[v['id'] for v in m['videos']]}

def reserve_name(root,data,meta):
    """Reserve a stable task suffix across scans, retries and restarts."""
    from storage import locked
    file=root/'projects/000_system/runtime/task-names.json'
    with locked(str(file)+'.lock'):
        table=read(file,{'packages':{}});pid=meta['package_id']
        old=table['packages'].get(pid)
        ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
        if old:
            return {**meta,**old}
        prior=ledger['packages'].get(pid,{}).get('task')
        if prior:
            chosen={k:prior[k] for k in ['title','base','filename']}
        else:
            used=list(table['packages'].values())+[r['task'] for r in ledger['packages'].values() if r.get('task')]
            folder=root/'output'/meta['title'];original=meta['base'];tail=data['path'].stem[len(original):]
            number=1
            while True:
                base=original if number==1 else original+f'_{number}'
                filename=data['path'].name if number==1 else base+tail+data['path'].suffix
                same=lambda r:r.get('title','').casefold()==meta['title'].casefold() and (r.get('base','').casefold()==base.casefold() or r.get('filename','').casefold()==filename.casefold())
                occupied=any(same(r) for r in used) or (folder/filename).exists()
                if folder.exists():occupied=occupied or any(p.is_dir() and re.fullmatch(re.escape(base)+r'_\d{4}',p.name,re.I) for p in folder.iterdir())
                if not occupied:break
                number+=1
            chosen={'title':meta['title'],'base':base,'filename':filename}
        table['packages'][pid]=chosen;write(file,table)
        return {**meta,**chosen}


def sync_package(root,data,generation=None,output_folder=None):
    """Preflight source hashes first, then atomically persist canonical references."""
    meta=reserve_name(root,data,metadata(data,generation));path=data['path'];folder=output_folder or path.parent
    target=folder/path.name
    if target!=path and target.exists():raise FileExistsError('Tên tác vụ đã có, đổi tên trước khi chạy: '+str(target))
    m=copy.deepcopy(data['manifest']);m['generation']=meta['generation']
    for a in m['source_archives']:a['sha256']=data['source_hashes'][a['filename']]
    from manual_packages import source_chapter_number,checked_zip
    image_lookup={i['id']:i for i in m['source_images']}
    for c in m['chapters']:
        aid=image_lookup[c['source_ids'][0]]['archive_id'];a=next(a for a in m['source_archives'] if a['id']==aid)
        c['title']='Chap '+format(source_chapter_number(a['filename']),'f')
    with checked_zip(path,True) as z:files={n:z.read(n) for n in z.namelist() if not n.endswith('/')}
    files['manifest.json']=json.dumps(m,ensure_ascii=False,indent=2).encode('utf-8')
    summary=json.loads(files[m['summary']].decode('utf-8-sig'));summary['book_title']=m['book_title'];files[m['summary']]=json.dumps(summary,ensure_ascii=False,indent=2).encode('utf-8')
    changed=target!=path
    with zipfile.ZipFile(path) as z:changed=changed or z.read('manifest.json')!=files['manifest.json'] or z.read(m['summary'])!=files[m['summary']]
    if changed:
        backup=root/'projects/000_system/package-backups'/f'{m["package_id"]}-{digest(path)[:12]}.zip';backup.parent.mkdir(parents=True,exist_ok=True)
        if not backup.exists():
            import shutil;shutil.copy2(path,backup)
        folder.mkdir(parents=True,exist_ok=True);temp=target.with_suffix('.zip.tmp')
        try:
            with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
                for n,v in files.items():z.writestr(n,v)
            with zipfile.ZipFile(temp) as z:
                if z.testzip():raise ValueError('ZIP đồng bộ không toàn vẹn')
            os.replace(temp,target)
            if target!=path:path.unlink()
        finally:
            if temp.exists():temp.unlink()
    data.update(manifest=m,path=target,folder=target.parent,digest=digest(target),task=meta)
    return data

def attach(root,data,job_ids):
    meta=data.get('task') or metadata(data);m=data['manifest']
    ledger_file=root/'input/000_system/manual-packages.json';ledger=read(ledger_file,{'packages':{}})
    record=ledger['packages'].get(m['package_id'],{})
    record.update(task=meta,path=str(data['path'].relative_to(root)),digest=data['digest'],source_hashes=data['source_hashes'],jobs=job_ids)
    ledger['packages'][m['package_id']]=record;write(ledger_file,ledger)
    prefix=hashlib.sha256(m['package_id'].encode()).hexdigest()[:16]
    queue=read(root/'input/000_system/execution.json',{'jobs':[]})
    for n,vid in enumerate(m['videos'],1):
        jid=prefix+'-'+vid['id'];entry=next((q for q in queue['jobs'] if q['id']==jid),None)
        if entry:
            project=(root/entry['path']).parent
            previous=read(project/'task.json',{})
            if previous and previous.get('package_id')==meta['package_id']:
                continue
            write(project/'task.json',{**meta,'index':n,'stem':meta['base']+f'_{n:04}','task_path':str(data['path'].relative_to(root))})
    return meta

def finish(root,state):
    """Only the ZIP whose every video verifies moves; chapter ZIPs never move."""
    import batches
    root=Path(root).resolve()
    ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}})
    queue={q['id']:q for q in read(root/'input/000_system/execution.json',{'jobs':[]})['jobs']};moved=[]
    for pid,rec in ledger['packages'].items():
        if not rec.get('task') or rec.get('status') not in {'prepared','completed'}:continue
        source=inside(root/rec['path'],root)
        if not source.is_relative_to(root/'input'):continue
        ids=rec['jobs']
        if not ids or not all(j in queue and batches.completed(state.get('jobs',{}).get(j,{}),queue[j]) for j in ids):continue
        target=root/'output'/rec['task']['title']/rec['task']['filename']
        if not source.exists():
            if target.exists() and digest(target)==rec['digest']:
                rec.update(path=str(target.relative_to(root)),status='completed');continue
            raise FileNotFoundError('Thiếu ZIP tác vụ cần chốt: '+str(source))
        if digest(source)!=rec['digest']:raise ValueError('ZIP tác vụ thay đổi sau khi nhập: '+source.name)
        if target.exists() and digest(target)==rec['digest']:
            source.unlink()
            rec.update(path=str(target.relative_to(root)),status='completed',finished_at=stamp())
            write(ledger_path,ledger);continue
        if target.exists():
            original=target;number=2
            while target.exists():
                target=original.with_name(original.stem+f'_{number}'+original.suffix);number+=1
            rec['task']['filename']=target.name
            write(ledger_path,ledger)
        target.parent.mkdir(parents=True,exist_ok=True)
        from file_transfer import move_verified
        move_verified(source,target,rec['digest'])
        rec.update(path=str(target.relative_to(root)),status='completed',finished_at=stamp());moved.append(str(target.relative_to(root)))
        write(ledger_path,ledger)
        log(root,'task_completed',package_id=pid,path=str(target.relative_to(root)),videos=len(ids))
    write(ledger_path,ledger)
    return moved

def log(root,event,**fields):
    from storage import locked
    path=root/'input/000_system/execution-log.jsonl'
    with locked(str(path)+'.lock'):
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('a',encoding='utf-8') as f:f.write(json.dumps({'time':stamp(),'event':event,**fields},ensure_ascii=False)+'\n')

def reactivate(root,ids,history):
    """Explicit redo returns only the selected task ZIP to its source story."""
    from input_groups import GROUPS
    ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}})
    for rec in ledger['packages'].values():
        if rec.get('status')!='completed' or not set(rec.get('jobs',[]))&set(ids):continue
        book=history.get('books',{}).get(rec.get('book_id'),{});group=book.get('platform')
        if group not in GROUPS:raise ValueError('Không xác định được logo để chạy lại tác vụ')
        source=inside(root/rec['path'],root/'output');target=root/'input'/group/rec['task']['title']/rec['task']['filename']
        if target.exists():raise FileExistsError('INPUT đã có tác vụ cùng tên: '+target.name)
        if digest(source)!=rec['digest']:raise ValueError('Tác vụ OUTPUT đã thay đổi')
        target.parent.mkdir(parents=True,exist_ok=True)
        from file_transfer import move_verified
        move_verified(source,target,rec['digest']);rec.update(path=str(target.relative_to(root)),status='prepared');write(ledger_path,ledger)
