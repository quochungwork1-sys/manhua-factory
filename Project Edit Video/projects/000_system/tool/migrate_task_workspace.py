"""One-time task-v2 migration. Verify image bytes before recycling old sources."""
from workspace import workspace_root
import collections,hashlib,json,os,re,shutil,zipfile
from pathlib import Path
from storage import read,write,digest,stamp,inside
from input_groups import GROUPS
from manual_packages import is_task_zip,checked_zip,IMAGES,source_chapter_number
from cache_cleanup import recycle,linked,walk_files

def title_of(name):return re.sub(r'\s*[\[(]\s*\d+\s*(?:videos?|vid)?\s*[\])]\s*$','',name,flags=re.I).strip()

def number_of(path,title):
    name=path.name
    if name.casefold().startswith(title.casefold()):name=name[len(title):].strip(' _-')
    number=source_chapter_number(name)
    if number is None:
        match=re.search(r'(?:chương|ch\.?|tập)\s*[-_. ]?\s*(\d+(?:[.,]\d+)?)',name,re.I)
        if match:number=match[1].replace(',','.')
    return format(number,'f') if number is not None and not isinstance(number,str) else number

def image_entries(source):
    if source.is_file() and source.suffix.lower()=='.zip':
        with checked_zip(source) as z:return [(Path(n).name,z.read(n)) for n in z.namelist() if not n.endswith('/') and Path(n).suffix.lower() in IMAGES]
    if source.is_dir():
        html=source.with_name(source.name.removesuffix('_files')+'.html')
        if html.exists():
            from html.parser import HTMLParser
            from urllib.parse import unquote,urlparse
            class Parser(HTMLParser):
                def __init__(self):super().__init__();self.images=[]
                def handle_starttag(self,tag,attrs):
                    if tag=='img' and dict(attrs).get('data-index'):self.images.append(dict(attrs))
            parser=Parser();parser.feed(html.read_text(encoding='utf-8-sig',errors='replace'));selected=[]
            for image in parser.images:
                for key in ['src','data-src','data-original']:
                    value=unquote(image.get(key,''))
                    if not value or urlparse(value).scheme:continue
                    path=(html.parent/value).resolve()
                    if path.is_file() and path.is_relative_to(source.resolve()):selected.append(path);break
            if parser.images:
                if len(selected)!=len(parser.images):raise ValueError('HTML thiếu ảnh chap đã khai báo: '+str(html))
                return [(p.name,p.read_bytes()) for p in selected]
        return [(p.name,p.read_bytes()) for p in sorted(walk_files(source),key=lambda p:__import__('inventory').natural(p)) if p.suffix.lower() in IMAGES]
    return [(source.name,source.read_bytes())] if source.suffix.lower() in IMAGES else []

def normalize_chapter(root,source,target,journal):
    entries=image_entries(source)
    if not entries:raise ValueError('Không có ảnh chap: '+str(source))
    expected=collections.Counter(hashlib.sha256(b).hexdigest() for _,b in entries)
    if target.exists() and target!=source:
        actual=collections.Counter(hashlib.sha256(b).hexdigest() for _,b in image_entries(target))
        if actual!=expected:raise ValueError('Hai nguồn cùng chap khác nội dung: '+str(source)+' => '+str(target))
        recycle(source,root);journal.append({'duplicate':str(source.relative_to(root)),'target':str(target.relative_to(root))});return
    flat=False
    if source==target:
        with zipfile.ZipFile(source) as z:flat=all('/' not in n and '\\' not in n and Path(n).suffix.lower() in IMAGES for n in z.namelist())
    if flat:return
    target.parent.mkdir(parents=True,exist_ok=True);temp=target.with_suffix('.zip.tmp');used=set()
    try:
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=1) as z:
            for n,(name,raw) in enumerate(entries,1):
                if name.casefold() in used:name=f'{n:05}_'+name
                used.add(name.casefold());z.writestr(name,raw)
        with zipfile.ZipFile(temp) as z:
            actual=collections.Counter(hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist())
            if actual!=expected or z.testzip():raise ValueError('Ảnh thay đổi khi nén chap')
        if source==target:
            backup=root/'projects/000_system/migration-backups'/source.relative_to(root);backup.parent.mkdir(parents=True,exist_ok=True)
            if not backup.exists():shutil.copy2(source,backup)
            os.replace(temp,target)
        else:
            os.replace(temp,target);recycle(source,root)
        journal.append({'source':str(source.relative_to(root)),'target':str(target.relative_to(root)),'images':len(entries)})
    finally:
        if temp.exists():temp.unlink()

def platform(root,title,folder=None):
    matches=[g for g in GROUPS if any(title_of(p.name).casefold()==title.casefold() for p in (root/'input'/g).iterdir() if p.is_dir())]
    if len(matches)==1:return matches[0]
    history=read(root/'input/000_system/history.json',{})
    for b in history.get('books',{}).values():
        if b['title'].casefold()==title.casefold() and b.get('platform') in GROUPS:return b['platform']
    for p in (root/'projects'/title).rglob('story.json'):
        b=read(p,{})
        if b.get('platform') in GROUPS:return b['platform']
    counts=collections.Counter()
    if folder:
        for html in folder.rglob('*.html'):
            text=html.read_text(encoding='utf-8',errors='ignore')[:200000].casefold()
            for g in GROUPS:counts[g]+=text.count(g.casefold())
    if counts and counts.most_common(1)[0][1]:return counts.most_common(1)[0][0]
    raise ValueError('Không xác định được logo/nhánh INPUT cho '+title)

def normalize_story(root,folder,target,journal):
    target.mkdir(parents=True,exist_ok=True);title=target.name;errors=[]
    # Source ZIPs are authoritative; HTML and its resources are converted together.
    entries=sorted(folder.iterdir(),key=lambda p:(p.suffix.lower()!='.zip',p.name))
    for source in entries:
        if linked(source) or not source.exists():continue
        if source.is_file() and source.suffix.lower()=='.zip' and is_task_zip(source):
            if source.parent!=target:
                dest=target/source.name
                if dest.exists():
                    if digest(dest)!=digest(source):errors.append('Trùng ZIP tác vụ: '+str(source));continue
                    recycle(source,root)
                else:source.rename(dest)
            continue
        if source.name.startswith('_'):
            if source.is_dir():errors.extend(normalize_story(root,source,target,journal))
            continue
        if source.suffix.lower() in {'.html','.htm'}:
            images=source.with_name(source.stem+'_files')
            if not images.is_dir():errors.append('HTML thiếu thư mục ảnh: '+str(source));continue
            number=number_of(source,title)
            if number is None:errors.append('Không đọc được số chap: '+str(source));continue
            dest=target/f'{title} chap {number}_files.zip'
            try:
                normalize_chapter(root,images,dest,journal);recycle(source,root)
            except Exception as exc:errors.append(str(exc))
            continue
        if source.is_dir() and source.name.endswith('_files') and source.with_name(source.name[:-6]+'.html').exists():continue
        if source.is_dir() or source.suffix.lower() in IMAGES|{'.zip'}:
            number=number_of(source,title)
            if number is None:
                if source.is_dir() and any(p.suffix.lower()=='.html' or p.is_dir() for p in source.iterdir()):errors.extend(normalize_story(root,source,target,journal))
                continue
            try:normalize_chapter(root,source,target/f'{title} chap {number}_files.zip',journal)
            except Exception as exc:errors.append(str(exc))
    return errors

def migrate_sources(root):
    root=Path(root).resolve();journal_file=root/'projects/000_system/migration-sources.json';journal=read(journal_file,{'operations':[],'errors':[]})
    errors=[]
    for g in GROUPS:
        base=root/'input'/g;base.mkdir(parents=True,exist_ok=True)
        for folder in list(base.iterdir()):
            if not folder.is_dir() or linked(folder):continue
            target=base/title_of(folder.name)
            if target!=folder and not target.exists():folder.rename(target);folder=target
            errors.extend(normalize_story(root,folder,target,journal['operations']))
            journal.update(errors=errors,updated_at=stamp());write(journal_file,journal)
    done=root/'output/DONE'
    if done.exists():
        folders=[]
        for p in done.iterdir():
            if not p.is_dir() or linked(p):continue
            folders.extend(list(p.iterdir()) if p.name.casefold()=='archive' else [p])
        for folder in folders:
            if not folder.is_dir() or linked(folder):continue
            title=title_of(folder.name)
            try:
                g=platform(root,title,folder);errors.extend(normalize_story(root,folder,root/'input'/g/title,journal['operations']))
            except Exception as exc:errors.append(str(exc))
            journal.update(errors=errors,updated_at=stamp());write(journal_file,journal)
    return {'operations':len(journal['operations']),'errors':errors}

if __name__=='__main__':
    from video_library import idle_worker
    root=workspace_root(__file__)
    with idle_worker(root):print(json.dumps(migrate_sources(root),ensure_ascii=False,indent=2))
