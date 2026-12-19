"""Hash-verified deliverable naming, with routing updates and resumable moves."""
from workspace import workspace_root
from pathlib import Path
from datetime import datetime
import json,re
from storage import read,write,digest,inside,locked,stamp
from video_library import idle_worker
from output_layout import production_stem,ZONE,companions


def normalize(root):
    root=Path(root).resolve();output=root/'output';cache=root/'tool/cache'
    with idle_worker(root),locked(cache/'batch.lock'),locked(cache/'output-layout.lock'):
        index_file=root/'output-layout.json';index=read(index_file,{'version':1,'projects':{},'migrations':[]})
        state_file=cache/'run_state.json';state=read(state_file,{'jobs':{}})
        journal_file=cache/'output-name-normalization.json';journal=read(journal_file,{'groups':[]})
        if not any(not g.get('done') for g in journal['groups']):
            plans=[]
            for pattern in ['*/runs/*/videos/*/execute.json','*/runs/*/videos/*/job.json']:
                for p in (root/'projects').glob(pattern):
                    j=read(p,{})
                    if j.get('output'):plans.append((p,j))
            reserved=set()
            for book in output.iterdir():
                if not book.is_dir() or book.is_symlink() or book.is_junction() or book.name in {'DONE','archive','000_PROJECTS'}:continue
                for video in sorted(book.glob('*/*.mp4')):
                    if video.name.endswith('.partial.mp4'):continue
                    keys=[key for key,value in index['projects'].items() if (output/value).resolve()==video.resolve()]
                    selected=next(((p,j) for p,j in plans if str(p.parent.relative_to(root)) in keys),None)
                    if selected is None:selected=next(((p,j) for p,j in plans if Path(j['output']).parts[0]==book.name and Path(j['output']).name==video.name),None)
                    if selected:
                        stem=production_stem(selected[0].parent,selected[1]);key=str(selected[0].parent.relative_to(root))
                        if key not in keys:keys.append(key)
                    else:
                        match=re.search(r'(?<![A-Za-z])(?:chapter|chap|ch)[ _-]?(\d+(?:\.\d+)?)',video.stem,re.I)
                        stem=book.name+'_Chap '+(match[1] if match else 'chua-ro')
                    when=re.search(r'_(\d{2}h\d{2}_\d{2}-\d{2}-\d{4})',video.parent.name)
                    timestamp=when[1] if when else datetime.fromtimestamp(getattr(video.stat(),'st_birthtime',video.stat().st_ctime),ZONE).strftime('%Hh%M_%d-%m-%Y')
                    parent=book/(stem+'_'+timestamp);n=1;base=parent.name
                    while (parent.exists() and parent!=video.parent) or str(parent).casefold() in reserved:
                        n+=1;parent=book/(base+f'-{n:02}')
                    reserved.add(str(parent).casefold());target=parent/(stem+'.mp4')
                    if target==video:continue
                    files=[]
                    # Each existing package must contain just this one final video.
                    videos=[p for p in video.parent.glob('*.mp4') if not p.name.endswith('.partial.mp4')]
                    if len(videos)!=1:raise ValueError('Ambiguous multi-video package: '+str(video.parent))
                    for f in video.parent.rglob('*'):
                        if f.is_symlink() or f.is_junction():raise ValueError('Linked output asset')
                        if not f.is_file():continue
                        relative=f.relative_to(video.parent)
                        name=stem+f.name[len(video.stem):] if f.parent==video.parent and f.name.startswith(video.stem) else f.name
                        dest=parent/relative.parent/name
                        files.append({'source':str(f.relative_to(root)),'target':str(dest.relative_to(root)),'digest':digest(f)})
                    if len({op['target'].casefold() for op in files})!=len(files):raise ValueError('Output filename collision')
                    journal['groups'].append({'old_output':str(video.relative_to(output)),'new_output':str(target.relative_to(output)),'old_parent':str(video.parent.relative_to(root)),'files':files,'keys':keys,'status':'planned'})
            write(journal_file,journal)
            backup=cache/'output-naming-before.json'
            if not backup.exists():write(backup,{'index':index,'runtime':state})
        for group in journal['groups']:
            if group.get('done'):continue
            blocked=False
            for op in group['files']:
                source=inside(root/op['source'],output);target=inside(root/op['target'],output)
                if source==target:continue
                if target.exists():
                    if source.exists() or digest(target)!=op['digest']:raise FileExistsError(target)
                else:
                    if not source.is_file() or digest(source)!=op['digest']:raise ValueError('Output changed: '+str(source))
                    target.parent.mkdir(parents=True,exist_ok=True)
                    try:source.rename(target)
                    except PermissionError:
                        op['error']='Windows refused renaming this asset';blocked=True;write(journal_file,journal);continue
                if digest(target)!=op['digest']:raise ValueError('Hash mismatch after output rename')
                op.pop('error',None);op['done']=True;write(journal_file,journal)
            mapping={str((root/op['source']).resolve()):str((root/op['target']).resolve()) for op in group['files'] if op.get('done') or op['source']==op['target']}
            for key,value in index['projects'].items():
                new=mapping.get(str((output/value).resolve()))
                if new:index['projects'][key]=str(Path(new).relative_to(output))
            if not blocked:
                for key in group['keys']:index['projects'][key]=group['new_output']
            for runtime in state.get('jobs',{}).values():
                if runtime.get('output'):runtime['output']=mapping.get(str(Path(runtime['output']).resolve()),runtime['output'])
                for asset in runtime.get('deliverables',[]):asset['path']=mapping.get(str(Path(asset['path']).resolve()),asset['path'])
            write(index_file,index);write(state_file,state)
            old=inside(root/group['old_parent'],output)
            if old.exists():
                for directory in sorted((p for p in old.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True):
                    inside(directory,output)
                    if not any(directory.iterdir()):directory.rmdir()
            if old.exists() and not any(old.iterdir()):old.rmdir()
            group.update(done=not blocked,status='blocked' if blocked else 'done',finished_at=stamp());write(journal_file,journal)
        result={'videos':sum(g.get('done',False) for g in journal['groups']),'files':sum(len(g['files']) for g in journal['groups']),'unknown_chapters':[g['new_output'] for g in journal['groups'] if '_Chap chua-ro_' in g['new_output']]}
        blocked_files=[op['source'] for g in journal['groups'] for op in g['files'] if op.get('error')]
        if blocked_files:result['blocked']=blocked_files
        return result


if __name__=='__main__':print(json.dumps(normalize(workspace_root(__file__)),ensure_ascii=False,indent=2))
