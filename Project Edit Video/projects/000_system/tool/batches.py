"""Input batches: additive plans while active, reset only at an empty boundary."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import shutil,uuid,hashlib
from storage import read,write,digest,inside,stamp
from input_groups import payload as grouped_payload

MANAGED={'000_system','history.json','execution.json','history.json.lock','execution.json.lock'}

def payload(root):
    return grouped_payload(root)

def new_id():return datetime.now(timezone(timedelta(hours=7))).strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]

def completed(runtime,q):
    if runtime.get('status')!='completed' or runtime.get('digest')!=q['digest']:return False
    output=Path(runtime.get('output',''))
    if not output.is_file() or not output.with_suffix('.txt').is_file():return False
    for entry in runtime.get('deliverables',[]):
        file=Path(entry['path'])
        if not file.is_file() or file.stat().st_size!=entry['size']:return False
        if file.stat().st_mtime_ns!=entry['mtime_ns'] and digest(file)!=entry['digest']:return False
    info=output.stat()
    if runtime.get('output_size') is not None and info.st_size!=runtime['output_size']:return False
    if runtime.get('output_digest') and info.st_mtime_ns!=runtime.get('output_mtime_ns'):
        return digest(output)==runtime['output_digest']
    return True

def pending(root,queue):
    states=read(root/'tool/cache/run_state.json',{'jobs':{}}).get('jobs',{})
    return [q for q in queue.get('jobs',[]) if q.get('ready') and not completed(states.get(q['id'],{}),q)]

def ensure(root):
    """Caller holds tool/cache/batch.lock. No input content is imported here."""
    root=Path(root);history_file=root/'input/000_system/history.json';execution=root/'input/000_system/execution.json';closed_batch=None
    history=read(history_file,{'version':2,'books':{}})
    queue=read(execution,read(root/'queue.json',{'version':2,'jobs':[]}))
    if read(root/'settings.json',{}).get('workflow')=='task-v2':
        if not history.get('batch_id'):history.update(version=2,batch_id=new_id(),batch_state='open',started_at=stamp())
        queue.update(version=2,batch_id=history['batch_id'])
        write(history_file,history);write(execution,queue);write(root/'queue.json',queue)
        return history,queue
    has_input=bool(payload(root))
    if not history.get('batch_id'):
        history.update(version=2,batch_id=new_id(),batch_state='open' if has_input else 'awaiting_input',started_at=stamp())
        queue.update(version=2,batch_id=history['batch_id'])
    if history.get('batch_state')=='awaiting_input' and has_input:
        history['batch_state']='open';history['started_at']=stamp()
    expected={job_id for b in history.get('books',{}).values() for job_id,v in b.get('videos',{}).items() if v.get('status') not in {'superseded','deleted'}}
    listed={q['id'] for q in queue.get('jobs',[]) if q.get('ready')}
    # No overwrite while any source or unrendered execution plan remains.
    if history.get('batch_state')=='open' and not has_input and not (expected-listed) and not pending(root,queue) and read(root/'tool/cache/archive_state.json',{}).get('status')!='moving':
        archive=inside(root/'projects/_batches'/history['batch_id'],root/'projects');archive.mkdir(parents=True,exist_ok=True)
        history['finished_at']=stamp();write(archive/'history.json',history);write(archive/'execution.json',queue)
        closed_batch=history['batch_id']
        history={'version':2,'batch_id':new_id(),'batch_state':'awaiting_input','books':{},'previous_batch':history['batch_id']}
        queue={'version':2,'batch_id':history['batch_id'],'jobs':[]}
    queue['batch_id']=history['batch_id']
    write(history_file,history);write(execution,queue);write(root/'queue.json',queue)
    if closed_batch:clear_upload_log(root,closed_batch)
    return history,queue


def clear_upload_log(root,finished_batch):
    """Only Factory's verified, archived, empty batch boundary resets dispatches."""
    from storage import locked
    root=Path(root);log=root/'input/000_system/GPT-UPLOAD-LOG.txt'
    if not log.exists():return False
    with locked(str(log)+'.lock'):
        archive=read(root/'tool/cache/archive_state.json',{})
        queue=read(root/'input/000_system/execution.json',{'jobs':[]})
        if archive.get('batch_id')!=finished_batch or archive.get('status')!='completed' or payload(root) or pending(root,queue):return False
        with log.open('w',encoding='utf-8') as stream:
            stream.flush()
            import os
            os.fsync(stream.fileno())
        return True

def content_hash(path):
    path=Path(path);h=hashlib.sha256(b'D' if path.is_dir() else b'F')
    files=sorted(f for f in path.rglob('*') if f.is_file()) if path.is_dir() else [path]
    for f in files:
        h.update(str(f.relative_to(path)).encode() if path.is_dir() else b'')
        h.update(bytes.fromhex(digest(f)))
    return h.hexdigest()

def status(root,batch,stage,**extra):
    value={'batch_id':batch,'status':stage,'updated_at':stamp(),**extra}
    write(root/'tool/cache/archive_state.json',value);return value

def archive_finished(root,state):
    """Manual stories finalize independently of raw inventory and other stories."""
    from input_groups import manual_story
    root=Path(root);history=read(root/'input/000_system/history.json',{'books':{}})
    batch=history.get('batch_id');moved=[];results=[]
    manual=[bid for bid,b in history['books'].items() if not b.get('archived_to') and b.get('videos') and manual_story(root/b['input_folder'],root)]
    for bid in manual:
        moved+=_archive_group(root,state,[bid])
        result=read(root/'tool/cache/archive_state.json',{})
        if result.get('status')=='waiting_plan':result.update(status='blocked')
        results.append(result)
    legacy=[b for b in history['books'].values() if not b.get('archived_to') and b.get('videos') and not manual_story(root/b['input_folder'],root)]
    if legacy:
        moved+=_archive_group(root,state)
        results.append(read(root/'tool/cache/archive_state.json',{}))
    priority={'blocked':5,'moving':4,'awaiting_choices':3,'waiting_render':2,'waiting_plan':1}
    blocked=max(results,key=lambda r:priority.get(r.get('status'),0),default={})
    if priority.get(blocked.get('status'),0):write(root/'tool/cache/archive_state.json',blocked)
    else:status(root,batch,'completed' if moved or results else 'idle',moved=moved)
    return moved


def _archive_group(root,state,book_ids=None):
    """Global final phase: verify whole batch, collect choices, then execute moves."""
    import inventory
    root=Path(root);history=read(root/'input/000_system/history.json',{'books':{}})
    queue=read(root/'input/000_system/execution.json',read(root/'queue.json',{'jobs':[]}))
    batch=history.get('batch_id');cache=root/'tool/cache'
    suffix='-book-'+book_ids[0] if book_ids else ''
    journal_file=cache/f'archive-journal-{batch}{suffix}.json'
    if book_ids:queue['jobs']=[q for q in queue['jobs'] if q['book_id'] in book_ids]
    journal=read(journal_file,{})
    if journal.get('status')=='moving':
        if any(not completed(state.get('jobs',{}).get(q['id'],{}),q) for q in queue['jobs'] if q.get('ready')):
            status(root,batch,'waiting_render',reason='Cần khôi phục thành phẩm trước khi tiếp tục chuyển');return []
        return execute_moves(root,history,journal,journal_file)
    queued={q['id']:q for q in queue['jobs'] if q.get('ready')};books=history.get('books',{})
    if book_ids:books={bid:b for bid,b in books.items() if bid in book_ids}
    inputs=[root/b['input_folder'] for b in books.values() if not b.get('archived_to')] if book_ids else payload(root)
    if not inputs:status(root,batch,'idle');return []
    if not books:status(root,batch,'waiting_plan',reason='Input còn nguyên liệu chưa sơ chế đủ');return []
    expected={job_id for b in books.values() for job_id,v in b.get('videos',{}).items() if v.get('status') not in {'superseded','deleted'}}
    if expected-set(queued):status(root,batch,'blocked',reason='Thiếu JSON thực thi của video đã sơ chế');return []
    # No story moves before every job AND every story quota in this batch is done.
    if any(not completed(state.get('jobs',{}).get(q['id'],{}),q) for q in queued.values()):
        status(root,batch,'waiting_render',reason='Còn video chưa xuất/kiểm tra thành công');return []
    if any(not b.get('planning_done') or inventory.prepared_count(b)<b['target_videos'] for b in books.values()):
        status(root,batch,'waiting_plan',reason='Còn bộ chưa đủ kế hoạch');return []
    expected_folders={inside(root/b['input_folder'],root/'input') for b in books.values() if not b.get('archived_to')}
    if any(p.resolve() not in expected_folders for p in inputs):
        status(root,batch,'waiting_plan',reason='Input có bộ/file mới chưa có trong lịch sử');return []
    for q in queued.values():
        plan=inside(root/q['path'],root/'projects')
        if not plan.is_file() or digest(plan)!=q['digest']:
            status(root,batch,'blocked',reason='JSON thực thi bị thay đổi sau khi chốt');return []
    choices=read(cache/'archive_choices.json',{});conflicts=[];bundles=[];destinations={}
    for book_id,book in books.items():
        if book.get('archived_to'):continue
        source=inside(root/book['input_folder'],root/'input')
        from input_groups import manual_story
        is_manual=manual_story(source,root)
        destination=inside(root/'output/DONE'/inventory.safe_name(book['title']),root/'output/DONE')
        if not source.is_dir():status(root,batch,'blocked',reason=f'Thiếu nguồn: {source}');return []
        actual=inventory.chapter_sources(source);known={Path(c['input_relative']).name:c for c in book['chapters'].values()}
        if any(f.is_file() and f.suffix.lower() not in inventory.SUPPORTED|{'.txt','.md','.json','.lock'} for f in source.iterdir()):
            status(root,batch,'waiting_plan',reason='Có file chap chưa được hỗ trợ/đọc trong input');return []
        expected_sources=book.get('manual_source_snapshot') if is_manual else None
        changed=({f.name:inventory.source_hash(f) for f in actual}!=expected_sources) if expected_sources is not None else any(f.name not in known or inventory.source_hash(f)!=known[f.name].get('input_fingerprint',known[f.name]['fingerprint']) for f in actual)
        if changed:
            status(root,batch,'waiting_plan',reason='Nguồn mới/thay đổi sau sơ chế');return []
        if any(not (source/name).exists() for name in known):
            status(root,batch,'blocked',reason='Có chap bị lấy khỏi input trước khi hoàn tất');return []
        if is_manual:
            from manual_packages import is_task_zip
            packages=read(root/'input/000_system/manual-packages.json',{'packages':{}})['packages']
            tasks=[p for p in source.glob('*.zip') if is_task_zip(p)]
            if not tasks:
                status(root,batch,'waiting_plan',reason='Bộ thủ công chưa có ZIP tác vụ');return []
            for task in tasks:
                record=next((v for v in packages.values() if v.get('path')==str(task.relative_to(root)) and v.get('digest')==digest(task) and v.get('status')=='prepared'),None)
                if not record or any(j not in queued for j in record['jobs']):
                    status(root,batch,'waiting_plan',reason='Có ZIP tác vụ mới/thay đổi chưa thực thi');return []
            origin=read(source/'legacy-origin.json',{})
            if origin:
                legacy=inside(root/origin['source'],root/'input')
                if not legacy.is_dir() or content_hash(legacy)!=origin['hash']:
                    status(root,batch,'waiting_plan',reason='Nguồn gốc thay đổi sau khi nén; giữ nguyên để sơ chế bổ sung');return []
                originals=sorted(legacy.iterdir());base=destination/'_nguon-goc';targets=[base/p.name for p in originals]
                attempt=0
                while any(p.exists() for p in targets):
                    attempt+=1;extra=base/'_trung-ten'/(batch+'-'+book_id+(f'-{attempt}' if attempt>1 else ''));targets=[extra/p.name for p in originals]
                bundles.append({'sources':originals,'targets':targets,'hashes':[content_hash(p) for p in originals],'target_hashes':[None]*len(originals),'collision':False,'id':'legacy-'+book_id,'choice':None,'origin_folder':str(legacy)})
        seen=set();destinations[book_id]={'source':str(source),'destination':str(destination)}
        for entry in sorted(source.iterdir()):
            if entry.name in seen:continue
            if entry.is_dir() and entry.name.endswith('_files') and any((source/(entry.name[:-6]+suffix)).exists() for suffix in ['.html','.htm']):continue
            group=[entry]
            if entry.is_file() and entry.suffix.lower() in {'.html','.htm'}:
                resources=entry.with_name(entry.stem+'_files')
                if resources.is_dir():group.append(resources)
            seen.update(f.name for f in group)
            targets=[inside(destination/f.name,root/'output/DONE') for f in group]
            for item in group:
                inside(item,root/'input')
                if item.is_dir():
                    for child in item.rglob('*'):inside(child,root/'input')
            hashes=[content_hash(f) for f in group]
            target_hashes=[content_hash(f) if f.exists() else None for f in targets]
            collision=any(f.exists() for f in targets)
            if collision and is_manual:
                # The manual workflow authorizes automatic, lossless accumulation.
                # Keep both versions (even equal bytes), never overwrite DONE.
                extra=destination/'_trung-ten'/batch
                targets=[inside(extra/f.name,root/'output/DONE') for f in group]
                attempt=1
                while any(f.exists() for f in targets):
                    attempt+=1;targets=[inside(extra/str(attempt)/f.name,root/'output/DONE') for f in group]
                target_hashes=[None for f in targets];collision=False
            cid=hashlib.sha256((batch+'|'+str(entry)+'|'+repr(hashes)+repr(target_hashes)).encode()).hexdigest()[:18]
            choice=choices.get(cid)
            if collision:
                conflicts.append({'id':cid,'title':book['title'],'name':entry.name,'input':str(entry),'done':str(targets[0]),'batch_id':batch,'status':'resolved' if choice in ['keep_input','keep_done'] else 'pending','identical':hashes==target_hashes,'done_complete':all(f.exists() for f in targets)})
            bundles.append({'sources':group,'targets':targets,'hashes':hashes,'target_hashes':target_hashes,'collision':collision,'id':cid,'choice':choice})
    write(cache/'archive_conflicts.json',{'batch_id':batch,'items':conflicts})
    if any(c['status']=='pending' for c in conflicts):
        status(root,batch,'awaiting_choices',reason='Chốt lựa chọn file trùng trước khi chuyển cả mẻ');return []
    operations=[]
    for group in bundles:
        backup=inside(cache/'duplicate-backup'/group['id'],cache)
        if group['collision'] and group['choice']=='keep_done':
            for src,sha in zip(group['sources'],group['hashes']):operations.append({'source':str(src),'target':str(backup/('input-'+src.name)),'hash':sha,'done':False})
            continue
        if group['collision']:
            for dst,sha in zip(group['targets'],group['target_hashes']):
                if sha:operations.append({'source':str(dst),'target':str(backup/('done-'+dst.name)),'hash':sha,'done':False})
        for src,dst,sha in zip(group['sources'],group['targets'],group['hashes']):operations.append({'source':str(src),'target':str(dst),'hash':sha,'done':False})
    journal={'batch_id':batch,'status':'moving','operations':operations,'books':destinations,'origin_folders':[g['origin_folder'] for g in bundles if g.get('origin_folder')],'created_at':stamp()}
    write(journal_file,journal);return execute_moves(root,history,journal,journal_file)

def execute_moves(root,history,journal,path):
    cache=root/'tool/cache';batch=journal['batch_id'];status(root,batch,'moving')
    for operation in journal['operations']:
        control=read(cache/'control.json',{})
        if control.get('stop') or control.get('paused'):
            status(root,batch,'moving',paused=True,reason='Đã lưu tiến độ chuyển nguồn');return []
        if operation['done']:continue
        src=Path(operation['source']).resolve();dst=Path(operation['target']).resolve()
        if not any(src!=r.resolve() and src.is_relative_to(r.resolve()) for r in [root/'input',root/'output/DONE']):raise ValueError('Archive source outside allowed roots')
        if not any(dst!=r.resolve() and dst.is_relative_to(r.resolve()) for r in [root/'output/DONE',cache/'duplicate-backup']):raise ValueError('Archive destination outside allowed roots')
        if src.exists():
            if content_hash(src)!=operation['hash']:raise ValueError(f'File changed while moving: {src}')
            if dst.exists():raise FileExistsError(f'Không ghi đè khi khôi phục: {dst}')
            dst.parent.mkdir(parents=True,exist_ok=True)
            if src.is_dir():
                for item in src.rglob('*'):
                    resolved=item.resolve()
                    if not resolved.is_relative_to(src):raise ValueError('Nested archive path escapes source')
            shutil.move(str(src),str(dst))
        elif not dst.exists() or content_hash(dst)!=operation['hash']:
            raise FileNotFoundError(f'Không xác định được tiến độ chuyển: {src}')
        operation['done']=True;write(path,journal)
    for raw in journal.get('origin_folders',[]):
        original=inside(raw,root/'input')
        if original.exists() and not any(original.iterdir()):original.rmdir()
    moved=[]
    for book_id,folders in journal['books'].items():
        source=inside(folders['source'],root/'input')
        if source.exists():
            if any(source.iterdir()):continue # Preserve late additions; next scan handles them.
            source.rmdir()
        book=history['books'][book_id];book['archived_to']=str(Path(folders['destination']).relative_to(root));book['archived_at']=stamp()
        write(root/book['project']/'story.json',book)
        if book.get('book_project'):write(root/book['book_project']/'story.json',book)
        moved.append(book['archived_to'])
    write(root/'input/000_system/history.json',history)
    journal['status']='completed';journal['finished_at']=stamp();write(path,journal)
    status(root,batch,'completed',moved=moved)
    return moved

