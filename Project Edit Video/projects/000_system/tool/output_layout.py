"""Per-video deliverable folders, with durable routing independent of immutable plans."""
from workspace import workspace_root
from datetime import datetime, timezone, timedelta
from pathlib import Path
import re
from storage import read, write, inside, locked, digest

ZONE = timezone(timedelta(hours=7))


def folder_name(stem, when):
    match=re.search(r'video[-_ ]?(\d+)',stem,re.I)
    label=f'Video-{int(match.group(1)):02}' if match else re.sub(r'[<>:"/\\|?*]','-',stem).strip(' .')[:40] or 'Video'
    return f'{label}_{when.astimezone(ZONE):%Hh%M_%d-%m-%Y}'


def production_stem(project,job):
    """Name from actual image chapter lineage, not the editorial video title."""
    from decimal import Decimal
    project=Path(project);book=Path(job['output']).parts[0];used=set()
    for shot in job.get('shots',[]):
        paths=shot.get('recipe',{}).get('sources',[])
        if not paths and shot.get('image'):paths=[shot['image']]
        for raw in paths:
            parts=(project/raw).resolve().parts
            if 'chapters' in parts:
                i=parts.index('chapters')
                if i+1<len(parts):used.add(parts[i+1])
    if not used:used={s['chapter_id'] for s in job.get('sources',[]) if s.get('chapter_id')}
    numbers=set()
    for cid in used:
        c=read(project.parent.parent/'chapters'/cid/'chapter.json',{})
        label=c.get('name',c.get('title',''))
        if label.casefold().startswith(book.casefold()):label=label[len(book):]
        match=re.search(r'(?<!\w)(?:chapter|chap)\s*[-_. ]?\s*(\d+(?:[.,]\d+)?)',label,re.I)
        if not match:match=re.fullmatch(r'(\d+(?:[.,]\d+)?)(?:_files)?',Path(label).stem,re.I)
        if match:numbers.add(Decimal(match[1].replace(',','.')))
    ordered=sorted(numbers)
    if ordered and all(n==int(n) for n in ordered) and len(ordered)>1 and ordered==[Decimal(n) for n in range(int(ordered[0]),int(ordered[-1])+1)]:
        chapter=f'{ordered[0]}-{ordered[-1]}'
    else:chapter='+'.join(str(n.normalize()) if n!=int(n) else str(int(n)) for n in ordered) or 'chua-ro'
    return f'{book}_Chap {chapter}'


def production_folder_name(project,job,when):
    return f'{production_stem(project,job)}_{when.astimezone(ZONE):%Hh%M_%d-%m-%Y}'


def resolve(root, project, job, reserve=True):
    root, project = Path(root).resolve(), Path(project).resolve()
    key = str(inside(project, root/'projects').relative_to(root))
    index_file = root/'output-layout.json'
    with locked(root/'tool/cache/output-layout.lock'):
        index = read(index_file, {'version': 1, 'projects': {}, 'migrations': []})
        task=read(project/'task.json',{})
        if task:
            target=root/'output'/task['title']/task['stem']/(task['stem']+'.mp4')
            value=str(target.relative_to(root/'output'))
            if key in index['projects']:
                if index['projects'][key]!=value:
                    old=inside(root/'output'/index['projects'][key],root/'output')
                    occupied={v.casefold() for k,v in index['projects'].items() if k!=key}
                    if old.exists() or target.parent.exists() or value.casefold() in occupied:raise ValueError('Output routing conflicts with task name')
                    index['projects'][key]=value;write(index_file,index)
                return target
            if not reserve:return target
            if target.parent.exists() or value.casefold() in {v.casefold() for v in index['projects'].values()}:raise FileExistsError('Tên video đã có; đổi tên tác vụ: '+str(target.parent))
            index['projects'][key]=value;write(index_file,index);return target
        if key in index['projects']:
            return inside(root/'output'/index['projects'][key], root/'output')
        original = inside(root/'output'/job['output'], root/'output')
        if not reserve:
            return original
        # Nested paths authored by newer planners are already isolated.
        book = Path(job['output']).parts[0]
        base = production_folder_name(project,job,datetime.now(ZONE))
        parent = root/'output'/book/base
        used = {str(v).casefold() for v in index['projects'].values()}
        filename=production_stem(project,job)+'.mp4'
        target = parent/filename
        suffix = 1
        while parent.exists() or str(target.relative_to(root/'output')).casefold() in used:
            suffix += 1; parent = parent.with_name(base+f'-{suffix:02}'); target = parent/filename
        index['projects'][key] = str(target.relative_to(root/'output'))
        write(index_file, index)
        return target


def companions(output):
    """Exact deliverables belonging to this stem; no prefix-based cross-video moves."""
    output = Path(output)
    suffixes = ['.mp4', '.txt', '-thumbnail-prompt.txt', '.render.log', '.probe.json', '.partial.mp4']
    suffixes += [f'-thumb-ref-{i:02}.png' for i in range(1,4)]+[f'-thumb-ref-{i}.png' for i in range(1,4)]+['-thumbnail.png','-thumbnail.jpg','-thumbnail.jpeg']
    return [output.with_name(output.stem+s) for s in suffixes]


def normalize_folders(root):
    """Rename only package folders; retain filenames, plans and verified assets."""
    root=Path(root).resolve();output=root/'output'
    index_file=root/'output-layout.json';state_file=root/'tool/cache/run_state.json'
    with locked(root/'tool/cache/output-layout.lock'):
        index=read(index_file,{'version':1,'projects':{},'migrations':[]})
        state=read(state_file,{'jobs':{}})
        journal_file=root/'tool/cache/output-folder-renames.json'
        journal=read(journal_file,{'operations':[]})
        if not any(not op.get('done') for op in journal['operations']):
            for book in output.iterdir():
                if not book.is_dir() or book.is_symlink() or book.is_junction() or book.name in {'DONE','archive','000_PROJECTS'}:continue
                for folder in book.iterdir():
                    if not folder.is_dir() or folder.is_symlink() or folder.is_junction():continue
                    match=re.fullmatch(r'(.+)_(\d{2}h\d{2}_\d{2}-\d{2}-\d{4})(-\d+)?',folder.name)
                    if not match or not re.search(r'video[-_ ]?\d+',match[1],re.I):continue
                    number=int(re.search(r'video[-_ ]?(\d+)',match[1],re.I)[1])
                    target=book/(f'Video-{number:02}_'+match[2]+(match[3] or ''))
                    if target==folder:continue
                    n=1;base=target.name
                    while target.exists() or any(op['target']==str(target.relative_to(root)) for op in journal['operations']):
                        n+=1;target=book/(base+f'-{n:02}')
                    files={str(f.relative_to(folder)):digest(f) for f in folder.rglob('*') if f.is_file()}
                    journal['operations'].append({'source':str(folder.relative_to(root)),'target':str(target.relative_to(root)),'files':files})
            write(journal_file,journal)
        for op in journal['operations']:
            if op.get('done'):continue
            source=inside(root/op['source'],output);target=inside(root/op['target'],output)
            if source.exists():
                if target.exists():raise FileExistsError(target)
                if any(digest(source/f)!=h for f,h in op['files'].items()):raise ValueError('Output changed before rename')
                source.rename(target)
            if not target.is_dir() or any(digest(target/f)!=h for f,h in op['files'].items()):raise ValueError('Renamed output verification failed')
            def remap(value):
                path=Path(value)
                return str(target/path.relative_to(source)) if path.is_relative_to(source) else value
            for key,value in index['projects'].items():
                index['projects'][key]=str(Path(remap(str(output/value))).relative_to(output))
            for runtime in state.get('jobs',{}).values():
                if runtime.get('output'):runtime['output']=remap(runtime['output'])
                for asset in runtime.get('deliverables',[]):asset['path']=remap(asset['path'])
            write(index_file,index);write(state_file,state)
            op['done']=True;write(journal_file,journal)
        return {'renamed':sum(op.get('done',False) for op in journal['operations'])}


def reorganize(root):
    """Journal every move, verify hashes, resume safely; caller holds idle/batch locks."""
    root = Path(root).resolve(); index_file = root/'output-layout.json'
    with locked(root/'tool/cache/output-layout.lock'):
        index = read(index_file, {'version': 1, 'projects': {}, 'migrations': []})
        state_file = root/'tool/cache/run_state.json'; state = read(state_file, {'jobs': {}})
        plans = []
        for p in (root/'projects').rglob('execute.json'):
            j = read(p, {}); plans.append((p,j))
        if not any(m.get('status')!='done' for m in index['migrations']):
            for book in (root/'output').iterdir():
                if not book.is_dir() or book.is_symlink() or book.is_junction() or book.name in {'DONE','archive','000_PROJECTS'}: continue
                for video in sorted(book.glob('*.mp4')):
                    if video.name.endswith('.partial.mp4'):continue
                    info = video.stat(); when = datetime.fromtimestamp(getattr(info,'st_birthtime',info.st_ctime),ZONE)
                    parent = book/folder_name(video.stem,when); suffix=1; base=parent.name
                    while parent.exists():
                        suffix+=1;parent=book/(base+f'-{suffix:02}')
                    dest=parent/video.name
                    matching=[]
                    for p,j in plans:
                        if (root/'output'/j.get('output','')).resolve()!=video.resolve():continue
                        runtime=state.get('jobs',{}).get(j.get('id'),{})
                        if runtime.get('status')=='completed' and runtime.get('digest')==digest(p):matching.append(str(p.parent.relative_to(root)))
                    ops=[{'source':str(f.relative_to(root)), 'target':str((parent/f.name).relative_to(root)), 'digest':digest(f)} for f in companions(video) if f.is_file()]
                    index['migrations'].append({'source':str(video.relative_to(root)), 'output':str(dest.relative_to(root/'output')), 'projects':matching, 'operations':ops,'status':'planned'})
            write(index_file,index)
        for item in index['migrations']:
            if item['status']=='done':continue
            for op in item['operations']:
                source=inside(root/op['source'],root/'output');target=inside(root/op['target'],root/'output')
                if source.is_relative_to(root/'output/DONE') or source.is_relative_to(root/'output/archive'):raise ValueError('Cannot move source/archive')
                if target.exists():
                    if source.exists() or digest(target)!=op['digest']:raise FileExistsError(target)
                else:
                    if not source.is_file() or digest(source)!=op['digest']:raise ValueError('Output changed during migration: '+str(source))
                    target.parent.mkdir(parents=True,exist_ok=True)
                    try:source.rename(target)
                    except PermissionError:
                        item['error']='Windows denied moving this file (permissions or an open handle): '+str(source)
                        write(index_file,index)
                        break
                if digest(target)!=op['digest']:raise ValueError('Output verification failed')
                op['done']=True;write(index_file,index)
            if not all(op.get('done') for op in item['operations']):continue
            item.pop('error',None)
            for key in item['projects']:index['projects'][key]=item['output']
            for runtime in state.get('jobs',{}).values():
                if runtime.get('output') and Path(runtime['output']).resolve()==(root/item['source']).resolve():
                    target=root/'output'/item['output'];runtime.update(output=str(target),output_mtime_ns=target.stat().st_mtime_ns)
            write(state_file,state)
            item['status']='done';write(index_file,index)
        return {'videos':sum(m['status']=='done' for m in index['migrations']), 'files':sum(len(m['operations']) for m in index['migrations'] if m['status']=='done'), 'blocked':[m.get('error',m['source']) for m in index['migrations'] if m['status']!='done']}


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser();p.add_argument('action',choices=['reorganize']);a=p.parse_args()
    from video_library import idle_worker
    root=workspace_root(__file__)
    with idle_worker(root),locked(root/'tool/cache/batch.lock'):
        print(json.dumps(reorganize(root)))
