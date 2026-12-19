"""Flatten only the legacy platform/story-hash wrappers below DONE/_nguon-goc."""
from workspace import workspace_root
from pathlib import Path
import json,re,uuid
from storage import read,write,inside,locked,stamp
from batches import content_hash
from video_library import idle_worker
from input_groups import GROUPS


def flatten(root):
    root=Path(root).resolve();done=root/'output/DONE';journal_file=root/'tool/cache/original-layout-migration.json'
    with idle_worker(root),locked(root/'tool/cache/batch.lock'):
        journal=read(journal_file,{'groups':[]})
        if not any(not g.get('done') for g in journal['groups']):
            reserved=set()
            for book in done.iterdir():
                if not book.is_dir() or book.is_symlink() or book.is_junction():continue
                base=book/'_nguon-goc'
                if not base.is_dir():continue
                for group in GROUPS:
                    platform=base/group
                    if not platform.is_dir():continue
                    for source in platform.iterdir():
                        if not source.is_dir() or source.is_symlink() or source.is_junction() or not re.search(r'_[a-f0-9]{12}(?:-\d+)?$',source.name,re.I):continue
                        inside(source,done);items=list(source.iterdir());dest=base
                        while any((dest/item.name).exists() or str(dest/item.name).casefold() in reserved for item in items):dest=base/'_trung-ten'/uuid.uuid4().hex[:12]
                        operations=[]
                        for item in items:
                            inside(item,source)
                            if item.is_dir():
                                for child in item.rglob('*'):inside(child,source)
                            target=dest/item.name;reserved.add(str(target).casefold())
                            operations.append({'source':str(item),'target':str(target),'hash':content_hash(item)})
                        journal['groups'].append({'source':str(source),'platform':str(platform),'operations':operations,'created_at':stamp()})
            write(journal_file,journal)
        for group in journal['groups']:
            if group.get('done'):continue
            for op in group['operations']:
                source=inside(op['source'],done);target=inside(op['target'],done)
                if source.exists():
                    if target.exists():raise FileExistsError(target)
                    if content_hash(source)!=op['hash']:raise ValueError('Original source changed')
                    target.parent.mkdir(parents=True,exist_ok=True);source.rename(target)
                if not target.exists() or content_hash(target)!=op['hash']:raise ValueError('Original verification failed')
                op['done']=True;write(journal_file,journal)
            for raw in [group['source'],group['platform']]:
                path=inside(raw,done)
                if path.exists() and not any(path.iterdir()):path.rmdir()
            group.update(done=True,finished_at=stamp());write(journal_file,journal)
        return {'flattened_groups':sum(g.get('done',False) for g in journal['groups']),'items':sum(len(g['operations']) for g in journal['groups'])}


if __name__=='__main__':print(json.dumps(flatten(workspace_root(__file__)),ensure_ascii=False))
