"""Cancel invalid task packages; recycle their ZIP only, preserving all media."""
from pathlib import Path
from storage import read,write,locked,stamp,digest
from cache_cleanup import recycle,linked


def reject(root,path,error):
    root=Path(root).resolve();path=Path(path)
    from data_locations import registered_alias
    parents=[path,path.parent,path.parent.parent]+([] if registered_alias(root,'input') else [root/'input'])
    if any(linked(p) for p in parents) or not path.resolve().is_relative_to((root/'input').resolve()):
        raise ValueError('Không bỏ tác vụ qua liên kết/ngoài INPUT')
    relative=str(path.relative_to(root));ids=set()
    with locked(root/'tool/cache/manual-import.lock'),locked(root/'tool/cache/batch.lock'):
        ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}})
        for rec in ledger['packages'].values():
            if rec.get('path')==relative and rec.get('status')!='completed':
                ids.update(rec.get('jobs',[]));rec.update(status='rejected',error=str(error),rejected_at=stamp())
        queue_path=root/'input/000_system/execution.json';queue=read(queue_path,{'jobs':[]})
        for q in queue.get('jobs',[]):
            task=read((root/q['path']).parent/'task.json',{}) if q.get('path') else {}
            if task.get('task_path')==relative:ids.add(q['id'])
        # Persist cancellation before recycling, so failure still prevents execution.
        queue['jobs']=[q for q in queue.get('jobs',[]) if q['id'] not in ids]
        write(ledger_path,ledger);write(queue_path,queue);write(root/'queue.json',queue)
        state_path=root/'tool/cache/run_state.json';state=read(state_path,{'jobs':{}})
        for jid in ids:
            current=state.get('jobs',{}).get(jid,{})
            if current and current.get('status')!='completed':current.update(status='cancelled',error=str(error))
        write(state_path,state)
        record={'at':stamp(),'path':relative,'reason':str(error),'jobs':sorted(ids),'recycled':False}
        try:
            if path.exists():record['digest']=digest(path)
        except OSError as exc:record['digest_error']=str(exc)
        try:recycle(path,root);record['recycled']=not path.exists()
        except Exception as exc:record['recycle_error']=str(exc)
        journal=root/'input/000_system/rejected-tasks.json';data=read(journal,{'items':[]});data['items'].append(record);write(journal,data)
        from task_protocol import log
        log(root,'task_rejected',**record)
    return record


def is_package_error(exc):
    import zipfile
    if isinstance(exc,MemoryError) or any(t in str(exc).casefold() for t in ['could not create decoder object','not enough memory','không đủ ram','cannot allocate memory','decoder unavailable']):return False
    # The contract treats a task whose declared chapter sources are missing or
    # ambiguous as rejected. Windows Trash is reversible; chapter ZIPs are never
    # recycled here. OS/disk/network/resource failures are not package defects.
    return isinstance(exc,(ValueError,KeyError,TypeError,IndexError,zipfile.BadZipFile))


def rejection_message(root,records):
    """Explain actual recorded reasons instead of labelling every error schema."""
    recycled=[r for r in records if r.get('recycled')]
    details=[]
    for record in recycled[:8]:
        name=Path(record.get('path','')).name
        reason=' '.join(str(record.get('reason','Không rõ nguyên nhân')).split())
        details.append('• '+name+'\n  '+reason[:240])
    if len(recycled)>8:details.append(f'… Còn {len(recycled)-8} ZIP khác, xem log đầy đủ.')
    return (f'{len(recycled)} ZIP tác vụ đã được chuyển vào Thùng rác Windows.\n\n'
            +'\n'.join(details)+'\n\nZIP chap và thành phẩm không bị chuyển.'
            +'\nLog chi tiết: '+str(Path(root)/'input/000_system/rejected-tasks.json'))


def notifications(root,report):
    """Keep rejection notice pending until its dialog has actually been shown."""
    pending=[r for r in read(root/'input/000_system/rejected-tasks.json',{'items':[]})['items'] if not r.get('notified_at')]
    records=list(report.get('rejected',[]));errors=list(report.get('errors',[]))
    seen={(r['path'],r['at']) for r in records}
    for r in pending:
        if (r['path'],r['at']) in seen:continue
        records.append(r)
        errors.append(Path(r['path']).name+': '+r['reason']+' • Đã hủy toàn bộ tác vụ; '+('đã đưa ZIP vào Thùng rác' if r['recycled'] else 'chưa đưa được ZIP vào Thùng rác'))
    return {**report,'rejected':records,'errors':errors}


def acknowledge(root,records):
    from storage import update
    keys={(r['path'],r['at']) for r in records}
    def mark(data):
        for r in data['items']:
            if (r['path'],r['at']) in keys:r['notified_at']=stamp()
    update(root/'input/000_system/rejected-tasks.json',{'items':[]},mark)


def reject_render_task(root,job,error,state):
    """Worker-only: retire the whole task after render failure, preserve outputs."""
    from storage import inside
    from batch_session import read_policy,save_policy
    from cache_cleanup import walk_files,protected_output
    root=Path(root).resolve()
    queue=read(root/'input/000_system/execution.json',{'jobs':[]})
    project=inside(root/job['path'],root/'projects').parent
    task=read(project/'task.json',{})
    source=task.get('task_path')
    if not source:raise ValueError('Không xác định được ZIP tác vụ của video lỗi render')
    record=reject(root,root/source,error)
    ids=set(record['jobs'])|{job['id']}
    # reject() persists cancellation. Mirror it into the worker's in-memory
    # state so its next status write cannot resurrect failed/prepared jobs.
    for jid in ids:
        current=state.setdefault('jobs',{}).setdefault(jid,{})
        if current.get('status')!='completed':
            current.update(status='cancelled',step='render',error=str(error))
    policy=read_policy(root)
    selected=set(policy.get('selected_task_ids',()))-ids
    sources=policy.get('selected_task_sources',{})
    save_policy(root,selected,mode=policy.get('mode','current'),
                cancelled=set(policy.get('cancelled_task_ids',()))|ids,
                task_sources={jid:sources[jid] for jid in selected if jid in sources})
    record['cleanup_errors']=[];record['cleaned']=[]
    # Keep job plans if Trash failed, allowing a safe retry of cleanup.
    if record.get('recycled'):
        # Use the real system directory, not the workspace's compatibility
        # tool junction; arbitrary links inside that directory remain blocked.
        cache=root/'projects/000_system/tool/cache' if (root/'projects/000_system/layout.json').is_file() else root/'tool/cache'
        targets=[cache/'jobs'/jid for jid in ids if Path(jid).name==jid]
        for q in queue['jobs']:
            if q['id'] not in ids or state['jobs'][q['id']].get('status')=='completed':continue
            target=inside(root/q['path'],root/'projects').parent
            if target.parent.name!='videos' or target.name!=q['id']:
                record['cleanup_errors'].append('Unsafe job folder: '+str(target));continue
            targets.append(target)
        for target in targets:
            try:
                if not target.exists():continue
                if any(linked(a) for a in [target,*target.parents] if a!=root and a.is_relative_to(root)):
                    raise ValueError('Không dọn qua liên kết: '+str(target))
                if any(linked(x) for x in target.rglob('*')):
                    raise ValueError('Job chứa liên kết: '+str(target))
                if any(protected_output(x) for x in walk_files(target)):
                    raise ValueError('Job chứa file cần bảo vệ: '+str(target))
                recycle(target,root);record['cleaned'].append(str(target.relative_to(root)))
            except Exception as exc:record['cleanup_errors'].append(str(exc))
    from task_protocol import log
    log(root,'render_task_rejected',**record)
    return record
