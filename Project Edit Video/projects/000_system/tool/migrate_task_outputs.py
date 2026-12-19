"""Normalize existing deliverables without changing video/image bytes or sealed plans."""
from workspace import workspace_root
import hashlib,json,re,zipfile
from pathlib import Path
from storage import read,write,digest,stamp,inside
from cache_cleanup import linked,recycle,protected_output
from manual_packages import is_task_zip,load_package
from task_protocol import metadata,sync_package
from migrate_task_workspace import platform

def raw_meta(path):
    with zipfile.ZipFile(path) as z:
        m=json.loads(z.read('manifest.json'));jobs=[(json.loads(z.read(v['job'])),json.loads(z.read(v['thumbnail']))) for v in m['videos']]
    return metadata({'manifest':m,'jobs':jobs,'path':path})

def migrate(root):
    root=Path(root).resolve();out=root/'output';sys=root/'projects/000_system';sys.mkdir(parents=True,exist_ok=True)
    journal_path=sys/'migration-outputs.json';journal=read(journal_path,{'operations':[],'errors':[]});errors=[]
    index=read(root/'output-layout.json',{'projects':{},'version':1,'migrations':[]});state=read(root/'tool/cache/run_state.json',{'jobs':{}})
    if not (sys/'output-before-v2.json').exists():write(sys/'output-before-v2.json',{'index':index,'state':state})
    taskmap={};ledger=read(root/'input/000_system/manual-packages.json',{'packages':{}})
    tasks=[]
    for book in out.iterdir():
        if not book.is_dir() or linked(book) or book.name in {'DONE','archive'}:continue
        tasks.extend(p for p in book.glob('*.zip') if is_task_zip(p))
    # Completed historical packages restored from DONE belong in OUTPUT, not INPUT.
    from input_groups import manual_folders
    for folder in manual_folders(root):
        for p in folder.glob('*.zip'):
            if not is_task_zip(p):continue
            with zipfile.ZipFile(p) as z:pid=json.loads(z.read('manifest.json'))['package_id']
            rec=ledger['packages'].get(pid,{})
            history=read(root/'input/000_system/history.json',{})
            archived=any(b.get('archived_to') and b['title']==folder.name for b in history.get('books',{}).values())
            if archived or (rec.get('jobs') and all(state.get('jobs',{}).get(j,{}).get('status')=='completed' for j in rec['jobs'])):tasks.append(p)
    for path in tasks:
        try:
            meta=raw_meta(path);title=meta['title'];g=platform(root,title);source=root/'input'/g/title
            data=load_package(root,path,source,check_policy=False);data=sync_package(root,data,output_folder=out/title);meta=data['task']
            prefix=hashlib.sha256(meta['package_id'].encode()).hexdigest()[:16]
            for n,v in enumerate(data['manifest']['videos'],1):taskmap[prefix+'-'+v['id']]=(meta,n)
            rec=ledger['packages'].get(meta['package_id'])
            if rec:rec.update(path=str(data['path'].relative_to(root)),digest=data['digest'],task=meta,status='completed',source_hashes=data['source_hashes'])
        except Exception as exc:errors.append(str(path)+': '+str(exc))
    write(root/'input/000_system/manual-packages.json',ledger)
    outputs=[]
    for book in out.iterdir():
        if not book.is_dir() or linked(book) or book.name in {'DONE','archive'}:continue
        files=list(book.glob('*.mp4'))
        for d in book.iterdir():
            if d.is_dir() and not linked(d):files.extend(d.glob('*.mp4'))
        for video in files:
            if video.name.endswith('.partial.mp4') or 'thumbnail' in video.name.casefold() or re.search(r'_old\d+\.mp4$',video.name,re.I):continue
            keys=[k for k,v in index['projects'].items() if (out/v).resolve()==video.resolve()]
            runtime_id=next((jid for jid,v in state.get('jobs',{}).items() if v.get('output') and Path(v['output']).resolve()==video.resolve()),None)
            if not runtime_id and keys:
                j=read(root/keys[0]/'execute.json',{});runtime_id=j.get('id')
            match=re.search(r'(?:chap|chapter)\s*([\d.,+\-]+)',video.stem,re.I)
            if not match:
                match=re.search(r'(?:chap|chapter)\s*([\d.,+\-]+)',video.parent.name,re.I)
            if runtime_id in taskmap:
                meta,number=taskmap[runtime_id];base=meta['base']
            else:
                span=match[1].strip('-') if match else None
                if not span and keys:
                    from output_layout import production_stem
                    j=read(root/keys[0]/'execute.json',{});stem=production_stem(root/keys[0],j);m=re.search(r'_Chap (.+)$',stem)
                    if m and m[1]!='chua-ro':span=m[1]
                if not span:errors.append('Không xác định được chap output: '+str(video));continue
                base='chap '+span+'_gen1';number=None
            outputs.append({'video':video,'book':book,'base':base,'number':number,'keys':keys,'job_id':runtime_id})
    # Legacy videos with no task package share a stable sequential group per span.
    used={}
    for row in outputs:
        if row['number']:used.setdefault((row['book'],row['base']),set()).add(row['number'])
    for row in sorted(outputs,key=lambda row:str(row['video'])):
        key=(row['book'],row['base']);numbers=used.setdefault(key,set())
        if row['number'] is None:
            n=1
            while n in numbers:n+=1
            row['number']=n;numbers.add(n)
    for row in outputs:
        video=row['video'];stem=row['base']+f'_{row["number"]:04}';parent=row['book']/stem;target=parent/(stem+'.mp4')
        if video==target:continue
        try:
            if parent.exists() and parent!=video.parent and any(parent.iterdir()):
                proven={op['target']:op['sha256'] for op in journal['operations'] if Path(op['source']).parent==video.parent}
                if any(str(p.resolve()) not in proven or digest(p)!=proven[str(p.resolve())] for p in parent.iterdir()):raise FileExistsError('Trùng tên output, cần sửa gen: '+str(parent))
            if video.parent==row['book']:assets=[p for p in row['book'].glob(video.stem+'*') if p.is_file()]
            else:assets=[p for p in video.parent.iterdir() if p.is_file()]
            mapping={Path(op['source']).name:Path(op['target']).name for op in journal['operations'] if Path(op['source']).parent==video.parent};parent.mkdir(parents=True,exist_ok=True)
            for asset in assets:
                if asset.suffix.lower()=='.zip':continue
                if not protected_output(asset):recycle(asset,root);continue
                suffix=asset.name[len(video.stem):] if asset.name.startswith(video.stem) else '-'+asset.name
                suffix=re.sub(r'-(?:thum|thumb)-ref-0*(\d+)',r'-thumb-ref-\1',suffix)
                dest=parent/(stem+suffix)
                if asset==video:dest=target
                if dest.exists() and dest!=asset:raise FileExistsError(dest)
                sha=digest(asset);mapping[asset.name]=dest.name
                old=str(asset.resolve());asset.rename(dest)
                if digest(dest)!=sha:raise ValueError('Bytes output thay đổi khi đổi tên')
                for runtime in state.get('jobs',{}).values():
                    if runtime.get('output')==old:runtime['output']=str(dest)
                    for d in runtime.get('deliverables',[]):
                        if d['path']==old:d['path']=str(dest)
                journal['operations'].append({'source':old,'target':str(dest),'sha256':sha})
            prompt=target.with_name(stem+'-thumbnail-prompt.txt')
            if prompt.exists():
                text=prompt.read_text(encoding='utf-8-sig')
                for a,b in mapping.items():text=text.replace(a,b)
                prompt.write_text(text,encoding='utf-8-sig')
                for runtime in state.get('jobs',{}).values():
                    for d in runtime.get('deliverables',[]):
                        if d['path']==str(prompt):d.update(size=prompt.stat().st_size,mtime_ns=prompt.stat().st_mtime_ns,digest=digest(prompt))
            for k in row['keys']:index['projects'][k]=str(target.relative_to(out))
            if row['job_id'] in taskmap:
                meta,n=taskmap[row['job_id']]
                for k in row['keys']:write(root/k/'task.json',{**meta,'index':n,'stem':stem})
            if video.parent!=row['book'] and video.parent!=parent and not any(video.parent.iterdir()):video.parent.rmdir()
        except Exception as exc:errors.append(str(exc))
        write(root/'output-layout.json',index);write(root/'tool/cache/run_state.json',state);journal.update(errors=errors,at=stamp());write(journal_path,journal)
    journal.update(errors=errors,at=stamp());write(journal_path,journal)
    return {'renamed_files':len(journal['operations']),'videos':len(outputs),'completed_packages':len(tasks),'errors':errors}

if __name__=='__main__':
    from video_library import idle_worker
    root=workspace_root(__file__)
    with idle_worker(root):print(json.dumps(migrate(root),ensure_ascii=False,indent=2))
