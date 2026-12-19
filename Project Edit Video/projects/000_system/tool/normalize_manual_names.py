"""Explicit, backed-up filename migration; sealed video plans remain byte-identical."""
from workspace import workspace_root
from pathlib import Path
import argparse,json,shutil,uuid,zipfile
from storage import read,write,inside,locked,digest,stamp
from input_groups import manual_story
from video_library import idle_worker
import manual_packages as manual


def normalize(root,folder):
    root=Path(root).resolve();folder=inside(folder,root/'input')
    if not manual_story(folder,root) or folder.is_symlink() or folder.is_junction():raise ValueError('Select one manual story folder')
    inv=manual.bind_inventory(root);title,hint=inv.identity(folder);target=folder.with_name(title)
    with idle_worker(root),locked(root/'tool/cache/manual-import.lock'),locked(root/'tool/cache/batch.lock'):
        if target!=folder and target.exists():raise FileExistsError(target)
        tasks=[p for p in folder.glob('*.zip') if manual.is_task_zip(p)]
        if len(tasks)>1:raise ValueError('Only one active task ZIP per story')
        data=manual.load_package(root,tasks[0]) if tasks else None
        sources=[p for p in folder.glob('*.zip') if p not in tasks]
        mapping={}
        for p in sources:
            _,label=manual.chapter_label(p,title)
            mapping[p.name]=inv.safe_name(label)+'_files.zip'
        if len({v.casefold() for v in mapping.values()})!=len(mapping):raise ValueError('Chapter names would collide')
        task_name=title+'_tac-vu.zip'
        if target==folder and all(a==b for a,b in mapping.items()) and (not tasks or tasks[0].name==task_name):return {'folder':str(folder),'status':'already_normalized'}
        backup=root/'tool/cache/naming-backups'/uuid.uuid4().hex;backup.mkdir(parents=True)
        shutil.copytree(folder,backup/'source')
        write(backup/'history.json',read(inv.HISTORY,{}));ledger_file=root/'input/000_system/manual-packages.json';ledger=read(ledger_file,{'packages':{}});write(backup/'manual-packages.json',ledger)
        plans={str(p):digest(p) for p in (root/'projects').rglob('execute.json')}
        journal={'source':str(folder),'target':str(target),'renames':mapping,'status':'planned','created_at':stamp()};write(backup/'journal.json',journal)
        source_hashes={mapping[p.name]:digest(p) for p in sources}
        for p in sources:
            dest=folder/mapping[p.name]
            if dest!=p:
                if dest.exists():raise FileExistsError(dest)
                p.rename(dest)
        if data:
            task=tasks[0];m=data['manifest']
            for archive in m['source_archives']:archive['filename']=mapping[archive['filename']]
            temp=backup/'normalized-task.zip'
            with zipfile.ZipFile(task) as old,zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as new:
                for info in old.infolist():new.writestr(info,json.dumps(m,ensure_ascii=False,indent=2).encode('utf-8') if info.filename=='manifest.json' else old.read(info.filename))
            dest=folder/task_name
            if dest!=task and dest.exists():raise FileExistsError(dest)
            task.rename(backup/'original-task.zip');shutil.copy2(temp,dest)
        origin=read(folder/'legacy-origin.json',{})
        if origin:origin['requested_videos']=data['manifest']['requested_videos'] if data else hint;write(folder/'legacy-origin.json',origin)
        if folder!=target:folder.rename(target)
        h=read(inv.HISTORY,{'books':{}})
        for book in h['books'].values():
            if book.get('input_folder')!=str(folder.relative_to(root)):continue
            book['input_folder']=str(target.relative_to(root))
            for cid,c in book['chapters'].items():
                old_name=c['name']
                if old_name not in mapping:continue
                c.update(name=mapping[old_name],input_relative=str((target/mapping[old_name]).relative_to(root/'input')),input_fingerprint=inv.source_hash(target/mapping[old_name]))
                meta=root/book['project']/'chapters'/cid/'chapter.json';details=read(meta,{})
                details.update({k:c[k] for k in ['name','input_relative','input_fingerprint']});write(meta,details)
            for key in ['project','book_project']:
                if book.get(key):write(root/book[key]/'story.json',book)
        write(inv.HISTORY,h)
        if data:
            checked=manual.load_package(root,target/task_name);pid=checked['manifest']['package_id']
            if pid in ledger['packages']:
                ledger['packages'][pid].update(path=str((target/task_name).relative_to(root)),digest=checked['digest'],source_hashes=checked['source_hashes']);write(ledger_file,ledger)
        assert all(digest(target/name)==sha for name,sha in source_hashes.items())
        assert all(digest(p)==sha for p,sha in plans.items())
        log=root/'input/000_system/GPT-UPLOAD-LOG.txt'
        if log.exists():
            with locked(str(log)+'.lock'):
                rows=[json.loads(line) for line in log.read_text(encoding='utf-8').splitlines() if line.strip()]
                prior=next((r for r in reversed(rows) if r.get('staged_folder')==str(folder.relative_to(root))),None)
                if prior:
                    event={**prior,'staged_folder':str(target.relative_to(root)),'local_source_renames':mapping,'recorded_at':stamp()}
                    with log.open('a',encoding='utf-8') as stream:stream.write(json.dumps(event,ensure_ascii=False)+'\n')
        journal.update(status='done',finished_at=stamp());write(backup/'journal.json',journal)
        return {'folder':str(target),'renames':mapping,'task':task_name if data else None,'backup':str(backup),'status':'normalized'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('folder',type=Path);a=p.parse_args()
    print(json.dumps(normalize(workspace_root(__file__),a.folder),ensure_ascii=False,indent=2))
