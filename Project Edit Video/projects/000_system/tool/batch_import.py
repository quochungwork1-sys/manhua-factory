"""Keep selected ZIP import failures out of runnable jobs, without changing selection."""
from pathlib import Path
from storage import StorageJSONError

def system_failure(exc):
    import errno
    return isinstance(exc,(MemoryError,ImportError,StorageJSONError,TimeoutError,PermissionError)) or isinstance(exc,OSError) and exc.errno in {errno.ENOSPC,errno.ENOMEM,getattr(errno,'EDQUOT',122)}

def import_selected(root,state,selected,paths,preflight,importer):
    if preflight.get('blocking_errors'):
        raise RuntimeError('; '.join(preflight['blocking_errors']))
    observed={j['id'] for j in preflight.get('jobs',[])}
    blocked=set();errors=[]
    if selected is not None:
        missing=set(selected)-observed
        bad_sources={paths[jid] for jid in missing}
        blocked={jid for jid in selected if paths[jid] in bad_sources}
        errors=[{'path':str(root/source),'error':'; '.join(preflight.get('errors',[])) or 'ZIP mất hoặc không còn đủ video đã chọn'} for source in sorted(bad_sources)]
    else:
        errors=[{'path':str(root/'input'),'error':e} for e in preflight.get('errors',[])]
    safe={**preflight,'errors':[]}
    imported=importer(root,safe,allowed_job_ids=None if selected is None else set(selected)-blocked)
    if imported.get('blocking_errors'):
        raise RuntimeError('; '.join(e['error'] for e in imported['blocking_errors']))
    errors.extend(imported['errors'])
    failed_paths={str(Path(e['path']).resolve()).casefold() for e in errors}
    for jid,source in paths.items():
        if str((root/source).resolve()).casefold() in failed_paths:blocked.add(jid)
    for row in preflight.get('jobs',[]):
        if row.get('task_path') and str((root/row['task_path']).resolve()).casefold() in failed_paths:blocked.add(row['id'])
    for jid in blocked:
        current=state.setdefault('jobs',{}).setdefault(jid,{})
        if current.get('status')!='completed':current.update(status='failed',step='import',error=next((e['error'] for e in errors if str(Path(e['path']).resolve()).casefold()==str((root/paths.get(jid,'')).resolve()).casefold()),'ZIP chưa nhập được'))
    state['skipped_packages']=errors
    return {**imported,'errors':errors},blocked
