"""Compact planning context: summaries, source checkpoints and used angles; no render."""
from workspace import workspace_root
import argparse,json
from pathlib import Path
from storage import read,inside


def context(root, book_id):
    root=Path(root).resolve();history=read(root/'input/000_system/history.json',{})
    book=history.get('books',{}).get(book_id)
    if not book:raise ValueError('Unknown current book_id; scan first')
    project=inside(root/book['project'],root/'projects')
    chapters=[]
    for ident,chapter in book.get('chapters',{}).items():
        file=project/'chapters'/ident/'chapter.json';data=read(file,{})
        chapters.append({'id':ident,'name':chapter.get('name'),'status':chapter.get('status'),
                         'file':str(file.relative_to(root)),
                         **{k:data[k] for k in ['summary','highlights','characters','causal_links'] if data.get(k)}})
    angles=[]
    # All runs in this story, not the whole project library; avoid repeated scripts.
    story=root/book.get('book_project',str(project.parent.parent.relative_to(root)))
    for p in story.rglob('execute.json'):
        job=read(p,{});ed=job.get('editorial',{})
        angles.append({'id':job.get('id'),'path':str(p.relative_to(root)),
                       **{k:ed[k] for k in ['angle','hook','causal_thread','cliffhanger','distinctness'] if ed.get(k)}})
    return {'book_id':book_id,'title':book['title'],'project':str(project.relative_to(root)),
            'target_videos':book.get('target_videos'),'planning_done':book.get('planning_done'),
            'chapters':chapters,'used_angles':angles,
            'next':'Read pending chapter contact sheets and important source panels; open full previous script only if overlap is unclear.'}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('book_id');a=p.parse_args()
    print(json.dumps(context(workspace_root(__file__),a.book_id),ensure_ascii=False,indent=2))
