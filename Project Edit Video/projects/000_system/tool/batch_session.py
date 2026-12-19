"""Durable session decisions, without ever deleting or moving source ZIPs.

The UI and worker share this one policy file, separate from run_state.json.
Missing sources are diagnosed from the task-v2 ledger; a completed package
moved to OUTPUT must never be classified as a missing INPUT file.
"""
from pathlib import Path
from storage import read,write

VERSION=1


def policy_path(root):
    return Path(root)/'tool/cache/batch-session.json'


def read_policy(root):
    value=read(policy_path(root),{})
    return value if isinstance(value,dict) and value.get('version')==VERSION else {}


def selected_sources(root,ids,scan_jobs=()):
    """Bind each selected video ID to one *INPUT* task ZIP, never a new ZIP.

    Preview rows carry task_path. Previously registered rows can be recovered
    from the durable manual-packages ledger, without rewriting its contents.
    """
    root=Path(root).resolve()
    input_root=(root/'input').resolve()
    wanted=set(ids)
    sources={}
    for job in scan_jobs:
        ident=job.get('id')
        path=job.get('task_path')
        if ident in wanted and path:
            target=(root/path).resolve()
            if target.is_relative_to(input_root) and target.suffix.lower()=='.zip':
                sources[ident]=str(Path('input')/target.relative_to(input_root))
    ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
    for record in ledger.get('packages',{}).values():
        path=record.get('path')
        if not path:continue
        target=(root/path).resolve()
        if not target.is_relative_to(input_root) or target.suffix.lower()!='.zip':continue
        for ident in wanted & set(record.get('jobs') or ()):
            sources.setdefault(ident,str(Path('input')/target.relative_to(input_root)))
    prior=read_policy(root)
    old=prior.get('known_task_sources',prior.get('selected_task_sources',{}))
    for ident in wanted-set(sources):
        path=old.get(ident)
        if path:
            target=(root/path).resolve()
            if target.is_relative_to(input_root) and target.suffix.lower()=='.zip':
                sources[ident]=str(Path('input')/target.relative_to(input_root))
    return sources


def save_policy(root,ids,mode='current',cancelled=(),task_sources=None):
    root=Path(root).resolve()
    selected=set(ids)
    sources=task_sources if task_sources is not None else selected_sources(root,selected)
    input_root=(root/'input').resolve()
    verified={}
    for ident in selected:
        raw=sources.get(ident)
        if not raw:continue
        path=(root/raw).resolve()
        if not path.is_relative_to(input_root) or path.suffix.lower()!='.zip':
            raise ValueError('Invalid selected ZIP path: '+str(raw))
        verified[ident]=str(Path('input')/path.relative_to(input_root))
    prior=read_policy(root)
    known=dict(prior.get('known_task_sources',prior.get('selected_task_sources',{})))
    known.update(verified)
    data={'version':VERSION,'selected_task_ids':sorted(selected),
          'selected_task_sources':verified,'known_task_sources':known,
          'cancelled_task_ids':sorted(set(cancelled)),'mode':mode}
    write(policy_path(root),data)
    return data


def pending_from_state(state,execution,root=None):
    """Registered tasks in the previously active batch that still need work.

    This is intentionally conservative: only a matching digest and an actually
    completed job mark an entry done; never clear an interrupted checkpoint.
    """
    jobs={q.get('id'):q for q in execution.get('jobs',[]) if q.get('id')}
    retired_completed=set()
    if root is not None:
        root=Path(root).resolve()
        ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
        for record in ledger.get('packages',{}).values():
            if record.get('status')!='completed' or not record.get('path'):continue
            archived=(root/record['path']).resolve()
            if archived.is_relative_to((root/'output').resolve()) and (archived.is_file() or record.get('task_zip_recycled') is True):
                retired_completed.update(record.get('jobs') or ())
    previous=state.get('active_task_ids') or []
    if not previous and state.get('status') in ('running','initializing','rendering','paused','needs_attention'):
        # Migration from older EXEs: their run_state.json kept checkpoints but
        # had no active_task_ids. execution.json was the current input queue.
        previous=[ident for ident,q in jobs.items() if not q.get('deleted')]
    result=set()
    for ident in previous:
        q=jobs.get(ident)
        if q is not None and q.get('deleted'):continue
        s=state.get('jobs',{}).get(ident,{})
        if q is None:
            if ident in retired_completed:continue
            # A prior queue-refresh may have retired a missing ZIP's row.
            # Keep an unfinished ID so its stored source path can be diagnosed.
            if s.get('status')!='completed':result.add(ident)
            continue
        complete=False
        if s.get('status')=='completed' and s.get('digest')==q.get('digest'):
            try:
                import batches
                complete=bool(batches.completed(s,q))
            except ImportError:
                # Test harness only; production has batches.completed.
                complete=True
        if not complete:result.add(ident)
    return result


def group_new_ids(scan_jobs,old_pending):
    scanned={j['id'] for j in scan_jobs if j.get('id') and not j.get('deleted')}
    return scanned-set(old_pending)


def missing_sources(root,old_pending,execution,scan_jobs=()):
    """Find removed *registered* source task ZIPs; never confuse with archiving.

    Do not use an INPUT directory listing alone: finished task ZIPs are moved to
    OUTPUT by design. Only paths in ledger for unfinished old jobs are checked.
    """
    root=Path(root).resolve()
    ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
    queue={j.get('id'):j for j in execution.get('jobs',[]) if j.get('id')}
    pending=set(old_pending)
    missing=[]
    for pid,rec in ledger.get('packages',{}).items():
        if rec.get('status') in ('completed','cancelled','deleted','superseded'):continue
        affected=sorted(set(rec.get('jobs') or ()) & pending)
        if not affected:continue
        location=rec.get('path')
        if not isinstance(location,str) or not location:continue
        path=(root/location).resolve()
        if not path.is_relative_to(root/'input'):
            # A package already in OUTPUT is not a missing input.
            continue
        if path.exists():continue
        # Crash can occur between a successful INPUT->OUTPUT rename and the
        # ledger update. If the expected OUTPUT ZIP is present and byte-identical,
        # it is already archived rather than missing.
        task=rec.get('task') or {}
        if task.get('title') and task.get('filename') and rec.get('digest'):
            target=(root/'output'/task['title']/task['filename']).resolve()
            if target.is_relative_to(root/'output') and target.exists():
                try:
                    from storage import digest
                    if digest(target)==rec['digest']:continue
                except (OSError,ValueError):pass
        missing.append({'package_id':pid,'path':location,'jobs':affected})
    # Include preview-only selections that have not reached the ledger yet.
    # A package already moved into OUTPUT is excluded by selected_sources().
    known=selected_sources(root,pending,scan_jobs)
    affected_by_path={}
    for ident,path in known.items():
        source=(root/path).resolve()
        if source.is_relative_to((root/'input').resolve()) and not source.is_file():
            affected_by_path.setdefault(path,set()).add(ident)
    by_path={rec['path']:rec for rec in missing}
    for path,ids in affected_by_path.items():
        if path in by_path:
            by_path[path]['jobs']=sorted(set(by_path[path]['jobs'])|ids)
        else:
            missing.append({'package_id':None,'path':path,'jobs':sorted(ids)})
    return missing


def is_interrupted(state,worker_active):
    return (not worker_active and state.get('status') in ('running','initializing','rendering')
            and bool(state.get('active_task_ids') or state.get('current_job')
                     or state.get('jobs')))


def checked_selected(root,discovered_ids):
    """Return a frozen membership when the user made a batch decision.

    A frozen policy prevents worker from rendering new ZIPs discovered after
    the user's decision. None means an unrestricted normal batch.
    """
    data=read_policy(root)
    if not data:return None
    return set(data.get('selected_task_ids',())) & set(discovered_ids)
