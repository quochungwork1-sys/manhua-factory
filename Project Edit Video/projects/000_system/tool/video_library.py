"""Batch video listing and explicit deletion. Never deletes source chapters."""
import contextlib,hashlib,re,shutil
from pathlib import Path
import msvcrt
from storage import read,write,inside,locked,stamp,StorageJSONError


def context(root):
    root=Path(root)
    hf=root/'input/000_system/history.json';qf=root/'input/000_system/execution.json'
    history=read(hf,{});queue=read(qf,{'jobs':[]})
    if not queue.get('jobs') and history.get('previous_batch'):
        base=inside(root/'projects/_batches'/history['previous_batch'],root/'projects')
        if (base/'execution.json').exists():hf=base/'history.json';qf=base/'execution.json'
    return hf,qf,read(hf,{}),read(qf,{'jobs':[]})


def listing(root):
    hf,qf,h,q=context(root);runtime=read(Path(root)/'tool/cache/run_state.json',{})
    journal=read(Path(root)/'tool/cache/video-delete.json',{})
    retry=set(journal.get('ids',[])) if journal.get('status')=='deleting' and journal.get('batch_id')==h.get('batch_id') else set()
    books={}
    for entry in q.get('jobs',[]):
        if entry.get('deleted') and entry['id'] not in retry:continue
        book=h.get('books',{}).get(entry['book_id'],{})
        if book.get('videos',{}).get(entry['id'],{}).get('status') in {'superseded','deleted'}:continue
        state=runtime.get('jobs',{}).get(entry['id'],{})
        books.setdefault(entry['book_id'],{'title':book.get('title',entry['book_id']),'videos':[]})['videos'].append({'id':entry['id'],'label':Path(entry['path']).parent.name,'status':state.get('status',book.get('videos',{}).get(entry['id'],{}).get('render_status','prepared'))})
    return {'batch_id':h.get('batch_id'),'books':books}


@contextlib.contextmanager
def idle_worker(root):
    """Nonblocking worker lock prevents deletion racing a render or archive."""
    path=Path(root)/'tool/cache/worker.lock';path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        if f.tell()==0:f.write(b'0');f.flush()
        try:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:raise RuntimeError('Dừng tiến trình trước khi xóa video.')
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)


def cache_keys(project,job):
    tts={hashlib.sha256(p['text'].encode()).hexdigest()[:12]+'-original.mp3' for p in job.get('narration',[])}
    align=set()
    try:rows=read(project/'audio/phrases.json',[])
    except StorageJSONError:
        # Derived audio metadata is being removed; keep shared alignment cache.
        rows=[]
    for row in rows:
        wav=inside(project/row['wav'],project)
        if wav.is_file():align.add(hashlib.sha256(wav.read_bytes()+row['text'].encode()).hexdigest()+'.json')
    return tts,align


def remove_selected(root,batch_id,ids,reset_to_idle=False):
    """Reset only selected tool outputs; retain every planning file and source."""
    root=Path(root).resolve()
    with idle_worker(root),locked(root/'tool/cache/batch.lock'):
        hf,qf,h,q=context(root)
        if batch_id!=h.get('batch_id'):raise ValueError('Batch đã thay đổi. Mở lại danh sách.')
        active=hf==root/'input/000_system/history.json'
        if not active:
            import batches
            if batches.payload(root):raise ValueError('Input đang có mẻ mới. Chỉ chạy lại mẻ cũ khi input trống.')
        journal_file=root/'tool/cache/video-reset.json';old=read(journal_file,{})
        entries={e['id']:e for e in q.get('jobs',[]) if not e.get('deleted') and h.get('books',{}).get(e['book_id'],{}).get('videos',{}).get(e['id'],{}).get('status') not in {'superseded','deleted'}}
        if old.get('status')=='resetting':
            if old['batch_id']!=batch_id or set(old['ids'])!=set(ids):raise ValueError('Cần hoàn tất lượt dọn đang dở trước.')
            journal=old
        else:
            if not ids or not set(ids)<=entries.keys():raise ValueError('Video không còn trong batch.')
            files=set();directories=set();tts=set();align=set();selected=set();outputs=set()
            for ident in ids:
                if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',ident):raise ValueError('Video ID không hợp lệ')
                e=entries[ident];plan=inside(root/e['path'],root/'projects');job=read(plan)
                run=inside(root/h['books'][e['book_id']]['project'],root/'projects')
                if plan.parent.parent!=run/'videos' or job.get('id')!=ident:raise ValueError('Thư mục video không hợp lệ')
                project=plan.parent;selected.add(project)
                directories.add(str(inside(root/'tool/cache/jobs'/ident,root/'tool/cache/jobs')))
                directories.add(str(project/'audio'))
                # Delete only regenerated crops, never a source image supplied by the planner.
                for shot in job.get('shots',[]):
                    if shot.get('recipe'):files.add(str(inside(project/shot['image'],project)))
                from output_layout import resolve as resolve_output, companions
                out=resolve_output(root,project,job,reserve=False)
                if out.resolve().is_relative_to((root/'output/DONE').resolve()):raise ValueError('Không được xóa nguồn DONE')
                outputs.add(out)
                files.update(str(f) for f in [out,out.with_suffix('.txt'),out.with_suffix('.render.log'),out.with_suffix('.probe.json'),out.with_name(out.stem+'.partial.mp4')])
                files.update(str(f) for f in companions(out))
                # Exact files written by materialize/timeline/verify. Planner drafts remain.
                files.update(str(project/f) for f in ['narration.json','profile.json','timeline.json','words.json','motion-audit.json','brand/logo.png','handoff/KICH-BAN.txt','handoff/EDITORIAL.json','handoff/OUTPUT-CHECK.json'])
                a,b=cache_keys(project,job);tts|=a;align|=b
            plans={inside(root/e['path'],root/'projects') for e in q.get('jobs',[]) if e.get('path') and not e.get('deleted')}
            for book in h.get('books',{}).values():
                if book.get('project'):
                    run=inside(root/book['project'],root/'projects')
                    plans.update((run/'videos').glob('*/execute.json'))
            for plan in plans:
                if not plan.is_file():continue
                if plan.parent in selected:continue
                other=read(plan)
                if other.get('output') and resolve_output(root,plan.parent,other,reserve=False) in outputs:raise ValueError('Thành phẩm đang được video khác dùng')
                for shot in other.get('shots',[]):
                    paths=[shot.get('image','')]+shot.get('recipe',{}).get('sources',[])
                    if any(str((plan.parent/f).resolve()) in files for f in paths if f):raise ValueError('Ảnh crop đang được video khác dùng')
                a,b=cache_keys(plan.parent,other);tts-=a;align-=b
            files.update(str(root/'tool/cache/tts'/n) for n in tts)
            files.update(str(root/'tool/cache/alignment'/n) for n in align)
            journal={'batch_id':batch_id,'ids':list(ids),'files':sorted(files),'directories':sorted(directories),'done':[],'status':'resetting','started_at':stamp()}
            write(journal_file,journal)
        # Disable just these jobs until cleanup commits, preserving all planning metadata.
        for e in q.get('jobs',[]):
            if e['id'] in ids:e['ready']=False
        write(qf,q)
        if active:write(root/'queue.json',q)
        for raw in journal['files']+journal['directories']:
            if raw in journal['done']:continue
            path=inside(raw,root)
            if path.resolve().is_relative_to((root/'output/DONE').resolve()) or path.resolve().is_relative_to((root/'input').resolve()):raise ValueError('Không được xóa nguồn')
            if reset_to_idle and path.resolve().is_relative_to((root/'output').resolve()) and path.suffix.lower()=='.mp4' and not path.name.lower().endswith('.partial.mp4'):
                journal['done'].append(raw);write(journal_file,journal);continue
            if path.exists():
                if path.is_dir():
                    for child in path.rglob('*'):
                        if not child.resolve().is_relative_to(path.resolve()):raise ValueError('Không xóa thư mục liên kết ra ngoài')
                    shutil.rmtree(path)
                else:path.unlink()
            journal['done'].append(raw);write(journal_file,journal)
        state=read(root/'tool/cache/run_state.json',{'jobs':{}})
        for ident in ids:state.get('jobs',{}).pop(ident,None)
        state.update(status='idle' if reset_to_idle else 'paused',current_job=None,step=None,worker_pid=None,message='Sẵn sàng chạy mẻ từ đầu.' if reset_to_idle else 'Đã dọn kết quả được chọn. Bấm để chạy lại.')
        state.pop('error',None)
        for book in h.get('books',{}).values():
            for ident in ids:
                if ident in book.get('videos',{}):book['videos'][ident]['render_status']='pending'
            for key in ['project','book_project']:
                if book.get(key):
                    dest=inside(root/book[key]/'story.json',root/'projects')
                    if read(dest,{}).get('batch_id')==batch_id:write(dest,book)
        for e in q.get('jobs',[]):
            obsolete=h.get('books',{}).get(e['book_id'],{}).get('videos',{}).get(e['id'],{}).get('status') in {'superseded','deleted'}
            if obsolete:e['ready']=False
            elif e['id'] in ids:e['ready']=True
        state.update(total=sum(e.get('ready',False) and not e.get('deleted') for e in q.get('jobs',[])),completed=sum(state.get('jobs',{}).get(e['id'],{}).get('status')=='completed' for e in q.get('jobs',[]) if e.get('ready') and not e.get('deleted')))
        write(root/'tool/cache/run_state.json',state);write(hf,h);write(qf,q)
        if read(root/'settings.json',{}).get('workflow')=='task-v2':
            from task_protocol import reactivate
            reactivate(root,set(ids),h)
        if not active:h['batch_state']='open'
        write(root/'input/000_system/history.json',h);write(root/'input/000_system/execution.json',q);write(root/'queue.json',q)
        journal.update(status='done',finished_at=stamp());write(journal_file,journal)
        return len(ids)
