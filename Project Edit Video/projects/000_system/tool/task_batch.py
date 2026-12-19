"""Read-only startup discovery of current manual tasks, separate from history."""
import hashlib,zipfile
from pathlib import Path
from manual_packages import is_task_zip,validate_task_structure,InvalidTaskPackage
from input_groups import manual_folders


def reject_bad_task(root,path,exc,rejected,warnings,errors):
    """Recycle a proven defective task ZIP without touching chapter ZIPs.

    A successfully recycled package is a warning, not a Batch blocker. A
    failed recycle remains a blocking error; never silently delete instead.
    """
    message=path.name+': '+str(exc)
    from rejected_tasks import reject
    try:
        record=reject(root,path,exc)
    except Exception as recycle_error:
        errors.append(message+' • Không chuyển được ZIP vào Thùng rác: '+str(recycle_error))
        return False
    rejected.append(record)
    if record.get('recycled'):
        warnings.append(message+' • Đã chuyển ZIP tác vụ lỗi vào Thùng rác Windows.')
        return True
    errors.append(message+' • Chưa chuyển được ZIP vào Thùng rác: '+record.get('recycle_error','không rõ lỗi'))
    return False


def recycled_selected_ids(records,selected_paths):
    """Map rejected ZIPs to frozen video IDs, even before first import.

    The worker may not know video IDs in a structurally broken ZIP; its frozen
    task_sources map is the authoritative job-to-ZIP binding.
    """
    paths={str(Path(r['path'])).replace('\\','/').casefold()
           for r in records if r.get('recycled') and r.get('path')}
    return {jid for jid,source in selected_paths.items()
            if str(Path(source)).replace('\\','/').casefold() in paths}


def discover(root,reject_invalid=False,allowed_paths=None,sync=True):
    """Discover task ZIPs. A frozen worker sees ONLY explicitly selected paths.

    sync=False is used by the idle UI scan: do not rewrite a ZIP just because
    it was detected, before the user makes a batch decision. A worker uses
    sync=True only for selected packages immediately before importing them.
    """
    root=Path(root).resolve()
    input_root=(root/'input').resolve()
    # Import/bind shared runtime before examining individual ZIPs. A broken
    # installation/workspace is a system error, never seven broken packages.
    from manual_packages import bind_inventory
    bind_inventory(root)
    chosen=None
    if allowed_paths is not None:
        chosen={(root/path).resolve() for path in allowed_paths}
        if any(not path.is_relative_to(input_root) for path in chosen):
            raise ValueError('Selected task ZIP path must be inside INPUT')
    jobs=[];errors=[];warnings=[];prepared=[];names={};packages={};rejected=[];input_warnings=[];blocking_errors=[];package_errors=[]
    def record_error(path,exc):
        message=path.name+': '+str(exc);errors.append(message)
        from batch_import import system_failure
        if system_failure(exc):blocking_errors.append(message)
        else:package_errors.append(message)
    if chosen is None:
        from input_groups import GROUPS
        for group in GROUPS:
            folder=root/'input'/group
            if folder.is_dir():
                misplaced=[p.name for p in folder.glob('*.zip') if p.is_file()]
                if misplaced:input_warnings.append(f'input/{group}: {len(misplaced)} ZIP đang nằm ngoài thư mục truyện. Tạo thư mục tên truyện trong {group} rồi chuyển ZIP vào đó. '+', '.join(misplaced[:5]))
    for folder in manual_folders(root):
        # Test inclusion before is_task_zip: opening an unrelated new ZIP is
        # forbidden during a worker's frozen batch startup.
        tasks=[p for p in folder.glob('*.zip')
               if chosen is None or p.resolve() in chosen]
        for path in tasks:
            try:
                if not is_task_zip(path):continue
                if reject_invalid:validate_task_structure(path)
                if not is_task_zip(path):
                    raise InvalidTaskPackage('ZIP không có manifest tác vụ hợp lệ')
                from manual_packages import load_package
                from task_protocol import metadata
                # Structural JSON errors and deterministic chapter/source-plan
                # mismatches can reject a task; transient OS failures cannot.
                data=load_package(root,path);meta=metadata(data)
                key=(meta['title'].casefold(),meta['base'].casefold());names.setdefault(key,[]).append(path);packages.setdefault(meta['package_id'],[]).append(path)
                prepared.append((data,meta,key))
            except Exception as exc:
                import traceback
                from task_protocol import log
                log(root,'task_validation_failed',path=str(path),error=str(exc),exception=type(exc).__name__,traceback=traceback.format_exc())
                if reject_invalid and isinstance(exc,InvalidTaskPackage):
                    before=len(errors)
                    reject_bad_task(root,path,exc,rejected,warnings,errors)
                    blocking_errors.extend(errors[before:])
                else:
                    record_error(path,exc)
    for data,meta,key in prepared:
        if len(packages[meta['package_id']])>1:
            exc=ValueError('Trùng package_id; mỗi tác vụ cần ID riêng')
            from task_protocol import log
            log(root,'task_duplicate_id',path=str(data['path']),error=str(exc))
            record_error(data['path'],exc)
            continue
        try:
            from task_protocol import sync_package
            # Reconcile the registered binding; scan errors reject this task only.
            from storage import read,write
            ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}});old=ledger['packages'].get(meta['package_id']);before=data['digest']
            if sync:
                data=sync_package(root,data);meta=data['task']
            if sync and old and old['digest']==before:
                old.update(digest=data['digest'],path=str(data['path'].relative_to(root)),source_hashes=data['source_hashes']);write(ledger_path,ledger)
            prefix=hashlib.sha256(meta['package_id'].encode()).hexdigest()[:16]
            jobs.extend({'id':prefix+'-'+v['id'],'ready':True,'preview':True,'book_id':prefix,'book_title':meta['title'],'label':meta['base']+f'_{n:04}','task_path':str(data['path'].relative_to(root))} for n,v in enumerate(data['manifest']['videos'],1))
        except Exception as exc:
            from task_protocol import log
            log(root,'task_preparation_failed',path=str(data['path']),error=str(exc),exception=type(exc).__name__)
            if reject_invalid and isinstance(exc,InvalidTaskPackage):
                before=len(errors)
                reject_bad_task(root,data['path'],exc,rejected,warnings,errors)
                blocking_errors.extend(errors[before:])
            else:
                record_error(data['path'],exc)
    if len({j['id'] for j in jobs})!=len(jobs):raise ValueError('Duplicate task/video identity across stories')
    report={'jobs':jobs,'errors':errors,'blocking_errors':blocking_errors,'package_errors':package_errors,'warnings':warnings+input_warnings,'input_warnings':input_warnings,'rejected':rejected}
    from storage import write
    write(root/'input/000_system/task-scan.json',report)
    return report


def scan_blocking_errors(report):
    return report.get('blocking_errors',report.get('errors',[]))

def current_queue(discovered,queue):
    actual={j['id']:j for j in queue.get('jobs',[])}
    return {**queue,'jobs':[{**j,**actual[j['id']],'preview':False} if j['id'] in actual else j for j in discovered['jobs']]}

def refresh_queue(root,discovered):
    """Retire unrelated entries without changing plans, history or checkpoints."""
    from storage import read,write,locked
    import time
    with locked(root/'tool/cache/batch.lock'):
        path=root/'input/000_system/execution.json'
        queue=read(path,{'jobs':[]})
        ids={j['id'] for j in discovered['jobs']}
        selected=[j for j in queue.get('jobs',[]) if j['id'] in ids and (not j.get('path') or (root/j['path']).is_file())]
        if selected!=queue.get('jobs',[]):
            write(root/'tool/cache/queue-backups'/f'{time.time_ns()}.json',queue)
            queue={**queue,'jobs':selected};write(path,queue);write(root/'queue.json',queue)
        return queue


def unfinished(discovered,queue,state):
    """Fresh UI session counts only unfinished videos; worker queue stays intact."""
    from batches import completed
    actual={j['id']:j for j in queue.get('jobs',[])}
    return {**discovered,'jobs':[j for j in discovered['jobs'] if j['id'] not in actual or not completed(state.get('jobs',{}).get(j['id'],{}),actual[j['id']])]}


def session_discovery(previous,discovered):
    removed={r['path'] for r in discovered.get('rejected',[]) if r.get('recycled')}
    cancelled={jid for r in discovered.get('rejected',[]) if r.get('recycled') for jid in r.get('jobs',[])}
    jobs={j['id']:j for j in (previous or {}).get('jobs',[]) if j.get('task_path') not in removed and j['id'] not in cancelled}
    jobs.update({j['id']:j for j in discovered['jobs']})
    return {**discovered,'jobs':list(jobs.values())}


def session_queue(discovered,actual,previous):
    # Keep registered rows after retry retires completed tasks from worker queue.
    saved={j['id']:j for j in previous.get('jobs',[]) if not j.get('preview')}
    saved.update({j['id']:j for j in actual.get('jobs',[])})
    return current_queue(discovered,{**actual,'jobs':list(saved.values())})


def session_listing(root,queue,state):
    from storage import read
    from batches import completed
    history=read(root/'input/000_system/history.json',{});books={}
    for j in queue.get('jobs',[]):
        runtime=state.get('jobs',{}).get(j['id'],{})
        status='done' if not j.get('preview') and completed(runtime,j) else runtime.get('status','chờ nhập' if j.get('preview') else 'prepared')
        book=history.get('books',{}).get(j['book_id'],{})
        books.setdefault(j['book_id'],{'title':j.get('book_title') or book.get('title',j['book_id']),'videos':[]})['videos'].append({'id':j['id'],'label':j.get('label',j['id']),'status':status})
    return {'batch_id':history.get('batch_id'),'books':books}
