"""Data-only manual handoff. Imports into the existing pipeline; never renders."""
from workspace import workspace_root
import argparse,copy,hashlib,io,json,os,re,stat,zipfile,uuid
from pathlib import Path,PurePosixPath
from datetime import datetime
from PIL import Image,ImageOps
from storage import read,write,digest,inside,locked,stamp
from input_groups import GROUPS,MANUAL,manual_folders,manual_story,platform_for

FORMAT='manhua-manual-package'
IMAGES={'.jpg','.jpeg','.png','.webp','.gif','.bmp','.tif','.tiff'}

def is_task_zip(path):
    if path.suffix.lower()!='.zip':return False
    named=bool(re.search(r'(?:^|[\s_-]+)(?:tác[\s_-]*vụ|tac[\s_-]*vu)$',path.stem,re.I))
    images=False
    try:
        with zipfile.ZipFile(path) as z:
            images=any(PurePosixPath(n).suffix.lower() in IMAGES for n in z.namelist())
            if 'manifest.json' in z.namelist():
                if not images:return True
                # A crawler/source ZIP can also contain a web manifest. Only
                # an explicit task format authorizes treating its images as a
                # package defect, rather than recycling a chapter source.
                if z.getinfo('manifest.json').file_size<=8*1024**2:
                    try:
                        m=json.loads(z.read('manifest.json').decode('utf-8-sig'))
                        return isinstance(m,dict) and m.get('format')==FORMAT
                    except (ValueError,UnicodeError):return False
                return False
            if images:return False
            return named
    except zipfile.BadZipFile:return named and not images

def member_name(name):
    p=PurePosixPath(name)
    if not name or '\\' in name or ':' in name or p.is_absolute() or '..' in p.parts or str(p)!=name:raise ValueError('Unsafe ZIP path: '+name)
    return name

def checked_zip(path,data_only=False):
    z=zipfile.ZipFile(path);seen=set();size=0
    try:
        for item in z.infolist():
            name=item.filename.rstrip('/') if item.is_dir() else item.filename
            member_name(name)
            if stat.S_ISLNK(item.external_attr>>16):raise ValueError('ZIP symlink rejected')
            if name.casefold() in seen:raise ValueError('Duplicate ZIP member: '+name)
            seen.add(name.casefold());size+=item.file_size
            if data_only and not item.is_dir() and (PurePosixPath(name).suffix.lower() not in {'.json','.txt'} or item.file_size>8*1024**2):raise ValueError('Task ZIP accepts small JSON/TXT only')
            if size>(64*1024**2 if data_only else 2*1024**3) or len(seen)>20000:raise ValueError('ZIP exceeds import limits')
        return z
    except Exception:z.close();raise

def json_member(z,name):
    member_name(name)
    return json.loads(z.read(name).decode('utf-8-sig'))

def unique(items,key):
    result={}
    for item in items:
        value=item[key]
        if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',value) or value in result:raise ValueError('Duplicate/invalid '+key)
        result[value]=item
    return result

def bind_inventory(root):
    import inventory as inv
    inv.ROOT=root;inv.HISTORY=root/'input/000_system/history.json';inv.QUEUE=root/'queue.json';inv.SETTINGS=root/'settings.json'
    return inv


def manifest_quota(manifest):
    quota=manifest.get('requested_videos')
    if type(quota) is not int or quota<1:raise ValueError('requested_videos must be a positive integer')
    if not isinstance(manifest.get('videos'),list) or len(manifest['videos'])!=quota:raise ValueError('Manifest video count differs from requested_videos')
    return quota


class InvalidTaskPackage(ValueError):
    """A proven source-independent corruption of the TASK ZIP itself.

    Source ZIP availability, filename mapping, image bytes/hashes and rendering
    policy MUST NOT raise this class. Only this class authorizes recycling.
    """


def validate_task_structure(path):
    """Inspect the task ZIP ONLY, without touching its chapter ZIP sources.

    The caller may recycle the task on InvalidTaskPackage. A source archive
    being absent, renamed, repacked or hash-incompatible is never grounds for
    automatic deletion of the task package.
    """
    try:
        with checked_zip(path,True) as z:
            manifest=json_member(z,'manifest.json')
            if not isinstance(manifest,dict):raise ValueError('manifest.json must contain an object')
            if manifest.get('format')!=FORMAT or manifest.get('version')!=1:
                raise ValueError('Unsupported task ZIP format/version')
            package_id=manifest.get('package_id')
            if not isinstance(package_id,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',package_id):
                raise ValueError('Invalid task package_id')
            if not isinstance(manifest.get('book_title'),str) or not manifest['book_title'].strip():
                raise ValueError('Missing task book_title')
            manifest_quota(manifest)
            groups={}
            for key in ('source_archives','source_images','chapters','videos'):
                items=manifest.get(key)
                if not isinstance(items,list) or not items or any(not isinstance(item,dict) or 'id' not in item for item in items):
                    raise ValueError('Invalid task manifest array: '+key)
                groups[key]=unique(items,'id')
            archives=groups['source_archives'];images=groups['source_images']
            chapters=groups['chapters'];videos=groups['videos']
            if len(archives)!=len(chapters):raise ValueError('Expected one archive per chapter')
            names=[]
            for archive in archives.values():
                filename=archive.get('filename')
                if (not isinstance(filename,str) or not filename or
                        Path(filename).name!=filename or not filename.casefold().endswith('.zip')):
                    raise ValueError('Invalid source archive filename in task manifest')
                names.append(filename.casefold())
                sha=archive.get('sha256')
                if sha is not None and (not isinstance(sha,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',sha)):
                    raise ValueError('Invalid archive SHA-256 in task manifest')
            if len(set(names))!=len(names):raise ValueError('Duplicate source filenames in task manifest')
            for image in images.values():
                if image.get('archive_id') not in archives or image.get('chapter_id') not in chapters:
                    raise ValueError('Unknown image/archive/chapter ID in task manifest')
                member=image.get('member')
                if not isinstance(member,str):raise ValueError('Invalid source image member')
                member_name(member)
                if PurePosixPath(member).suffix.lower() not in IMAGES:
                    raise ValueError('Unsupported image member in task manifest')
                if (type(image.get('width')) is not int or image['width']<=0 or
                        type(image.get('height')) is not int or image['height']<=0 or
                        type(image.get('reading_order')) is not int or image['reading_order']<0):
                    raise ValueError('Invalid image geometry/order in task manifest')
                sha=image.get('sha256')
                if sha is not None and (not isinstance(sha,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',sha)):
                    raise ValueError('Invalid image SHA-256 in task manifest')
            all_ids=[]
            for chapter in chapters.values():
                source_ids=chapter.get('source_ids')
                if not isinstance(source_ids,list) or not source_ids or any(not isinstance(s,str) or s not in images for s in source_ids):
                    raise ValueError('Invalid chapter source IDs in task manifest')
                if any(images[s]['chapter_id']!=chapter['id'] for s in source_ids):
                    raise ValueError('Chapter/image mapping broken in task manifest')
                if len({images[s]['archive_id'] for s in source_ids})!=1:
                    raise ValueError('Chapter must refer to one archive')
                all_ids.extend(source_ids)
            if len(all_ids)!=len(images) or set(all_ids)!=set(images):
                raise ValueError('Missing/duplicate image membership in task manifest')
            if {i['archive_id'] for i in images.values()}!=set(archives):
                raise ValueError('Unreferenced archive in task manifest')
            summary_member=manifest.get('summary')
            if not isinstance(summary_member,str) or not summary_member.endswith('.json'):
                raise ValueError('Invalid task summary reference')
            summary=json_member(z,summary_member)
            if not isinstance(summary,dict) or not isinstance(summary.get('chapters'),list):
                raise ValueError('Invalid task summary JSON')
            if not isinstance(summary.get('book_title'),str) or summary['book_title'].casefold()!=manifest['book_title'].casefold():
                raise ValueError('Task summary title does not match manifest')
            ids=[c.get('chapter_id') for c in summary['chapters'] if isinstance(c,dict)]
            if len(ids)!=len(chapters) or set(ids)!=set(chapters):
                raise ValueError('Task summary chapter mapping broken')
            for video in videos.values():
                for field in ('job','thumbnail'):
                    name=video.get(field)
                    if not isinstance(name,str) or not name.endswith('.json'):
                        raise ValueError('Invalid task '+field+' reference')
                    item=json_member(z,name)
                    if not isinstance(item,dict):raise ValueError('Task '+field+' JSON must contain an object')
                    if field=='job':
                        if item.get('id')!=video['id'] or item.get('schema')!=1:
                            raise ValueError('Task job ID/schema differs from manifest')
                        if (not isinstance(item.get('source_ids'),list) or
                            any(not isinstance(s,str) or s not in images for s in item['source_ids']) or
                            not isinstance(item.get('narration'),list) or
                            not isinstance(item.get('shots'),list) or
                            not isinstance(item.get('editorial'),dict)):
                            raise ValueError('Task job structure incomplete')
                        # KEYFRAME_PACKAGE_REJECT_V2: this defect is inside the task,
                        # independent of source ZIP availability, names and hashes.
                        for number, shot in enumerate(item['shots'],1):
                            if not isinstance(shot,dict):
                                raise ValueError(f'Shot {number}: invalid shot object')
                            frames=shot.get('keyframes')
                            if not isinstance(frames,list) or not 2<=len(frames)<=3:
                                raise ValueError(f'Shot {number}: invalid keyframe count/structure')
                            for before,after in zip(frames,frames[1:]):
                                if not isinstance(before,dict) or not isinstance(after,dict):
                                    raise ValueError(f'Shot {number}: invalid keyframe entry')
                                fields=('scale','x','y')
                                if all(type(before.get(k)) in (int,float) and type(after.get(k)) in (int,float) for k in fields):
                                    if all(abs(before[k]-after[k])<=1e-7 for k in fields):
                                        raise ValueError(f'Shot {number}: keyframe trùng tạo đoạn đứng im')
                        # Reuse the installed plan-policy detector for borderline
                        # duplicates. Ignore unrelated policy/source errors at this
                        # early stage: only the duplicate-keyframe verdict recycles.
                        try:
                            from production_policy import validate_new_plan
                        except ImportError:
                            validate_new_plan=None
                        if validate_new_plan is not None:
                            try:
                                validate_new_plan(item)
                            except (ValueError,TypeError) as policy_error:
                                detail=str(policy_error).casefold()
                                if 'keyframe trùng' in detail and 'đứng im' in detail:
                                    raise ValueError(str(policy_error)) from policy_error
            return manifest
    except (ValueError,KeyError,TypeError,IndexError,zipfile.BadZipFile,
            zipfile.LargeZipFile,UnicodeError) as exc:
        raise InvalidTaskPackage('ZIP tác vụ sai cấu trúc/JSON: '+str(exc)) from exc


def task_quota(folder):
    """Once a task exists, its manifest replaces the pre-planning folder quota."""
    tasks=[p for p in folder.glob('*.zip') if is_task_zip(p)]
    if not tasks:return None
    total=0
    for path in tasks:
        with checked_zip(path,True) as z:
            m=json_member(z,'manifest.json')
            if m.get('format')!=FORMAT or m.get('version')!=1:raise ValueError('Unsupported manual package format/version')
            total+=manifest_quota(m)
    return total

def source_chapter_number(filename):
    """Recognize explicit chap/chapter or a bare legacy numeric ZIP name."""
    from decimal import Decimal
    stem=re.sub(r'_files$', '', Path(filename).stem, flags=re.I).strip()
    matches=list(re.finditer(r'(?<!\w)(?:chapter|chap)\s*[-_. ]?\s*(\d+(?:[.,]\d+)?)(?!\d)',stem,re.I))
    if len(matches)==1:
        match=matches[0]
        if re.match(r'\s*[-+–]\s*\d',stem[match.end():]):return None
        return Decimal(match[1].replace(',','.'))
    if not matches and re.fullmatch(r'\d+(?:[.,]\d+)?',stem):return Decimal(stem.replace(',','.'))
    return None

def resolve_source_archive(folder,filename):
    exact=inside(folder/filename,folder)
    if exact.is_file():
        return inside(next(p for p in folder.iterdir() if p.is_file() and p.name.casefold()==filename.casefold()),folder)
    number=source_chapter_number(filename)
    candidates=[] if number is None else [p for p in folder.iterdir() if p.is_file() and p.suffix.lower()=='.zip' and source_chapter_number(p.name)==number and not is_task_zip(p)]
    if len(candidates)>1:raise ValueError('Ambiguous chapter ZIP for '+filename+': '+', '.join(sorted(p.name for p in candidates)))
    if not candidates:raise ValueError('Missing chapter ZIP: '+filename)
    return inside(candidates[0],folder)

def source_index(root,source,sha):
    cache=root/'projects/000_system/source-index'/(sha+'.json')
    records=read(cache)
    if records is not None:
        # Older indexes skipped GIF members; rebuild only when newly supported sources are absent.
        with checked_zip(source) as z:
            expected={n for n in z.namelist() if PurePosixPath(n).suffix.lower() in IMAGES}
        if expected==set(records):return records
    records={}
    with checked_zip(source) as z:
        for name in z.namelist():
            if PurePosixPath(name).suffix.lower() not in IMAGES:continue
            raw=z.read(name)
            with Image.open(io.BytesIO(raw)) as im:
                width,height=im.size
                if im.getexif().get(274) in {5,6,7,8}:width,height=height,width
            records[name]={'sha256':hashlib.sha256(raw).hexdigest(),'width':width,'height':height}
    write(cache,records);return records

def pair_source_images(source,images,repacked=False,index=None):
    """Reconcile renamed members using verified bytes, never reading order alone."""
    names={x.filename for x in source.infolist() if not x.is_dir()}
    needs_hashes=repacked or any(i['member'] not in names for i in images)
    if not needs_hashes:return
    if any(not re.fullmatch(r'[0-9a-f]{64}',i.get('sha256') or '') for i in images):
        raise ValueError('Renamed/repacked source requires SHA-256 for every image')
    by_hash={}
    for name in names:
        if PurePosixPath(name).suffix.lower() in IMAGES:
            by_hash.setdefault(index[name]['sha256'] if index is not None else hashlib.sha256(source.read(name)).hexdigest(),[]).append(name)
    used=set()
    for image in images:
        candidates=by_hash.get(image['sha256'],[])
        name=image['member'] if image['member'] in candidates else candidates[0] if len(candidates)==1 else None
        if name is None or name in used:raise ValueError('Missing/ambiguous source image hash: '+image['member'])
        used.add(name);image['member']=name
    if repacked and used!={n for group in by_hash.values() for n in group}:
        raise ValueError('Repacked source image set differs from manifest')

def load_package(root,path,source_folder=None,check_policy=True):
    """Preflight all sources/jobs before touching queue or chapter read status."""
    root=Path(root).resolve();path=inside(path,root if source_folder is not None else root/'input'/MANUAL);folder=inside(source_folder,root/'input') if source_folder is not None else path.parent
    if not manual_story(folder,root):raise ValueError('Put task ZIP inside platform / story folder')
    import inventory
    title,quota=inventory.identity(folder)
    with checked_zip(path,True) as z:
        m=json_member(z,'manifest.json')
        if m.get('format')!=FORMAT or m.get('version')!=1:raise ValueError('Unsupported manual package format/version')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,120}',m.get('package_id','')):raise ValueError('Invalid package_id')
        quota=manifest_quota(m)
        if not isinstance(m.get('book_title'),str) or not m['book_title'].strip():raise ValueError('Missing book_title for narration')
        archives=unique(m['source_archives'],'id');images=unique(m['source_images'],'id');chapters=unique(m['chapters'],'id');videos=unique(m['videos'],'id')
        if not archives or not images or not chapters or len(videos)!=quota:raise ValueError('Missing sources/chapters or wrong video count')
        if len(chapters)!=len(archives):raise ValueError('Expected one source ZIP per chapter')
        if len({a['filename'].casefold() for a in archives.values()})!=len(archives):raise ValueError('Duplicate source filename')
        source_hashes={};seen_members=set();orders=set();resolved_sources=set()
        for aid,a in archives.items():
            if Path(a['filename']).name!=a['filename'] or not a['filename'].lower().endswith('.zip'):raise ValueError('Source must be a chapter ZIP filename')
            src=resolve_source_archive(folder,a['filename'])
            if src in resolved_sources:raise ValueError('Multiple archives map to the same chapter ZIP: '+src.name)
            resolved_sources.add(src)
            a['filename']=src.name
            if src==path or is_task_zip(src):raise ValueError('Task ZIP cannot be an image source')
            sha=digest(src);source_hashes[a['filename']]=sha
            repacked=bool(a.get('sha256') and a['sha256']!=sha)
            index=source_index(root,src,sha)
            with checked_zip(src) as source:
                archive_images=[i for i in images.values() if i['archive_id']==aid]
                pair_source_images(source,archive_images,repacked,index)
                for image in archive_images:
                    key=(aid,image['member']);order=(image['chapter_id'],image['reading_order'])
                    if key in seen_members or order in orders:raise ValueError('Duplicate image/order')
                    seen_members.add(key);orders.add(order);member_name(image['member'])
                    if PurePosixPath(image['member']).suffix.lower() not in IMAGES:raise ValueError('Unsupported source image')
                    record=index[image['member']]
                    if image.get('sha256') and record['sha256']!=image['sha256']:raise ValueError('Source image hash mismatch')
                    if [record['width'],record['height']]!=[image['width'],image['height']]:raise ValueError('Source image dimensions mismatch')
        listed=[]
        for cid,c in chapters.items():
            if not c['source_ids']:raise ValueError('Empty chapter')
            if any(images[s]['chapter_id']!=cid for s in c['source_ids']):raise ValueError('Chapter/image mismatch')
            if len({images[s]['archive_id'] for s in c['source_ids']})!=1:raise ValueError('One chapter must map to one source ZIP')
            listed+=c['source_ids']
        if set(listed)!=set(images) or len(listed)!=len(images):raise ValueError('Chapter membership must cover every image once')
        if {i['archive_id'] for i in images.values()}!=set(archives):raise ValueError('Unknown/unused source ZIP')
        summary=json_member(z,m['summary'])
        if summary['book_title'].casefold()!=m['book_title'].casefold():raise ValueError('Summary title mismatch with manifest')
        summaries={c['chapter_id']:c for c in summary['chapters']}
        if len(summaries)!=len(summary['chapters']) or set(summaries)!=set(chapters):raise ValueError('Summary chapter list mismatch')
        for c in summaries.values():
            if not c.get('summary') or not c.get('highlights'):raise ValueError('Chapter summary/highlights required')
        jobs=[]
        for vid,v in videos.items():
            j=json_member(z,v['job']);thumb=json_member(z,v['thumbnail'])
            if j.get('id')!=vid or j.get('schema')!=1 or j.get('bgm_enabled') is not False:raise ValueError('Invalid job id/schema/BGM')
            if j['editorial'].get('camera_contract') not in {'portrait_safe_fill_v1','portrait_full_frame_v1'} or j['editorial'].get('image_anchor_mode')!='word_cues':raise ValueError('Missing camera/word-cue contract')
            if set(j)-{'schema','id','title','narration','editorial','source_ids','shots','bgm_enabled'}:raise ValueError('Unsupported job fields')
            expected_ending=f'Tên truyện là "{m["book_title"]}".'
            if j['narration'][-1]!={'text':expected_ending,'role':'ending_title'}:raise ValueError(f'Incorrect story title ending: expected {expected_ending!r}, role=ending_title')
            if not set(j['source_ids'])<=set(images):raise ValueError('Unknown job sources')
            for shot in j['shots']:
                if set(shot)-{'recipe','from_phrase','to_phrase','from_cue','to_cue','fit','motion','easing','purpose','subject','keyframes','transition_in','protected_region','composition','transition_frames'}:raise ValueError('Unsupported shot fields')
                refs=shot['recipe']['source_ids']
                if not refs or not set(refs)<=set(j['source_ids']):raise ValueError('Unknown shot sources')
                crop=shot['recipe']['crop']
                if len(crop)!=4 or any(type(n)!=int for n in crop):raise ValueError('Crop requires four integer pixels')
                x,y,w,h=crop
                if min(x,y)<0 or min(w,h)<=0 or x+w>max(images[s]['width'] for s in refs) or y+h>sum(images[s]['height'] for s in refs):raise ValueError('Crop outside sources')
                if len({images[s]['chapter_id'] for s in refs})!=1:raise ValueError('Cannot stitch across chapters')
                if any(images[b]['reading_order']!=images[a]['reading_order']+1 for a,b in zip(refs,refs[1:])):raise ValueError('Stitched sources must be consecutive and ordered')
                if not 2<=len(shot.get('keyframes',[]))<=3 or shot.get('easing') not in {'linear','smooth','speed_ramp'}:raise ValueError('Use 2–3 explicit keys with linear, smooth or speed_ramp easing')
            from production_policy import validate_new_plan
            if check_policy:validate_new_plan(j)
            prior=0
            for shot in j['shots']:
                start=cue_anchor(shot['from_phrase'],shot.get('from_cue'),j['narration']);end=cue_anchor(shot['to_phrase'],shot.get('to_cue'),j['narration'])
                if abs(start-prior)>1e-7 or end<=start:raise ValueError('Shot anchors must be contiguous, ordered and nonempty')
                prior=end
            if prior!=len(j['narration']):raise ValueError('Shots do not cover all narration')
            indices=thumb.get('shot_indices',[])
            if not thumb.get('reviewed') or not 1<=len(indices)<=3 or len(set(indices))!=len(indices) or any(type(n)!=int or not 0<=n<len(j['shots']) for n in indices):raise ValueError('Invalid reviewed thumbnail plan')
            jobs.append((j,thumb))
        return {'manifest':m,'jobs':jobs,'summary':summaries,'source_hashes':source_hashes,'digest':digest(path),'path':path,'folder':folder}

def cue_anchor(value,cue,narration):
    if type(value)!=int or not 0<=value<=len(narration):raise ValueError('Package phrase anchors must be integer indices')
    if not cue:return value
    if value==len(narration):raise ValueError('Cue after last phrase')
    words=re.findall(r'\w+',narration[value]['text'].casefold());needle=re.findall(r'\w+',cue.casefold())
    matches=[i for i in range(len(words)-len(needle)+1) if needle and words[i:i+len(needle)]==needle]
    if len(matches)!=1:raise ValueError('Cue must match exactly one span')
    # Ordering coordinate only. The worker still times the real cue by alignment.
    return value+matches[0]/max(1,len(words))

def import_one(root,data):
    inv=bind_inventory(root);m=data['manifest'];folder=data['folder'];package_id=m['package_id']
    ledger_file=root/'input/000_system/manual-packages.json';ledger=read(ledger_file,{'packages':{}})
    old=ledger['packages'].get(package_id)
    if old and old['digest']!=data['digest']:raise ValueError('package_id already reserved for different content')
    if old and old.get('source_hashes')!=data['source_hashes']:raise ValueError('Original chapter ZIP changed after package import')
    if old and old.get('status')=='importing':
        # A retry must adopt immutable registrations, never regenerate them.
        queue={q['id']:q for q in read(root/'input/000_system/execution.json',{'jobs':[]})['jobs']}
        expected=[hashlib.sha256(package_id.encode()).hexdigest()[:16]+'-'+v['id'] for v in m['videos']]
        if old.get('jobs')==expected and all(j in queue and queue[j].get('book_id')==old.get('book_id') and (root/queue[j]['path']).is_file() and digest(root/queue[j]['path'])==queue[j]['digest'] for j in expected):
            old['status']='prepared';write(ledger_file,ledger)
    if old and old.get('status')=='prepared':
        if old.get('path')!=str(data['path'].relative_to(root)) and (root/old['path']).parent!=folder:
            previous=root/old['path'];previous_folder=previous.parent
            if previous_folder.exists() or previous_folder.parent!=folder.parent or inv.identity(previous_folder)[0]!=inv.identity(folder)[0]:raise ValueError('Registered package moved to a different story')
            with locked(root/'tool/cache/batch.lock'):
                history=read(inv.HISTORY);book=history['books'][old['book_id']]
                if book['input_folder']!=str(previous_folder.relative_to(root)):raise ValueError('Registered source binding differs')
                book.update(input_folder=str(folder.relative_to(root)),target_videos=m['requested_videos'])
                for chapter in book['chapters'].values():
                    prior=root/'input'/chapter['input_relative']
                    if prior.is_relative_to(previous_folder):chapter['input_relative']=str((folder/prior.relative_to(previous_folder)).relative_to(root/'input'))
                write(inv.HISTORY,history)
                for key in ['project','book_project']:
                    if book.get(key):write(root/book[key]/'story.json',book)
                old['path']=str(data['path'].relative_to(root));write(ledger_file,ledger)
        if old.get('path')!=str(data['path'].relative_to(root)):
            old['path']=str(data['path'].relative_to(root));write(ledger_file,ledger)
        return {'package':package_id,'status':'already_prepared'}
    report=inv.scan(folders=[folder],source_paths=[folder/a['filename'] for a in m['source_archives']])
    book_id=next((k for k,b in read(inv.HISTORY)['books'].items() if b['input_folder']==str(folder.relative_to(root))),None)
    if not book_id:raise ValueError('Story not found in inventory')
    history=read(inv.HISTORY);book=history['books'][book_id];project=root/book['project']
    archives={a['id']:a for a in m['source_archives']};external_chapters={c['id']:c for c in m['chapters']};image_map={};chapter_map={}
    for cid,c in external_chapters.items():
        first=next(i for i in m['source_images'] if i['id']==c['source_ids'][0]);filename=archives[first['archive_id']]['filename']
        actual=next(x for x in book['chapters'].values() if Path(x['input_relative']).name==filename)
        chapter_map[cid]=actual
        imported=project/actual['import'];records=read(imported/'source/panels.json')
        records=restore_gif_members(imported,folder/filename,records,[i['member'] for i in m['source_images'] if i['chapter_id']==cid])
        members={Path(r['source']).relative_to(imported/'source/extracted').as_posix():imported/r['path'] for r in records}
        for image in [i for i in m['source_images'] if i['chapter_id']==cid]:image_map[image['id']]=members[image['member']]
    book['task_chapter_ids']=[c['id'] for c in chapter_map.values()]
    book['manual_source_snapshot']={p.name:inv.source_hash(p) for p in inv.chapter_sources(folder)}
    write(inv.HISTORY,history)
    # No ready queue entries until every planned job has passed local validation.
    from production_policy import VERSION,validate_new_plan
    for raw,_ in data['jobs']:validate_new_plan(raw)
    prefix=hashlib.sha256(package_id.encode()).hexdigest()[:16];plans=[]
    for raw,thumb in data['jobs']:
        j=copy.deepcopy(raw);vid=prefix+'-'+raw['id'];video=project/'videos'/vid
        if (video/'execute.json').exists() and not old:raise ValueError('Video folder already reserved')
        j.update(id=vid,book_id=book_id,platform=platform_for(folder,root),output=f'{inv.safe_name(book["title"])}/{inv.safe_name(raw["title"])}.mp4')
        j['production_policy']=VERSION
        j['sources']=[{'chapter_id':c['id'],'fingerprint':c['fingerprint']} for c in chapter_map.values()]
        j.pop('source_ids',None)
        for index,s in enumerate(j['shots']):
            s['image']=f'crops/{index+1:03}.png'
            s['recipe']={'sources':[os.path.relpath(image_map[sid],video) for sid in s['recipe']['source_ids']],'crop':s['recipe']['crop']}
            for boundary in ['from','to']:s[boundary+'_phrase']=cue_anchor(s[boundary+'_phrase'],s.get(boundary+'_cue'),j['narration'])
        write(video/'job.json',j);write(video/'thumbnail.json',thumb);plans.append(video/'job.json')
        if m.get('edit'):
            from edit_zip import import_seed
            with checked_zip(data['path'],True) as z:import_seed(z,m,raw['id'],video,lambda sid:os.path.relpath(image_map[sid],video))
    for cid,actual in chapter_map.items():
        cp=project/'chapters'/actual['id']/'chapter.json';chapter=read(cp);s=data['summary'][cid]
        chapter.update({k:s.get(k,[]) for k in ['highlights','characters','causal_links','uncertainties']});chapter['summary']=s['summary'];write(cp,chapter);inv.summarize(cp)
    from thumbnail_package import validate_plan
    from review_plan import review
    for plan in plans:
        try:
            j=inv.validate_job(plan);validate_plan(plan.parent,j);result=review(plan)
            audit=read(plan.parent/'review/camera-review.json')
            if any(sample['warnings'] for shot in audit['shots'] for sample in shot['samples']):
                raise ValueError('Camera leaves protected region; inspect '+str(plan.parent/'review'))
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            raise InvalidTaskPackage('Kế hoạch/thumbnail/camera của ZIP tác vụ không hợp lệ: '+str(exc)) from exc
    # Reserve package identity before register so interruption/retry is idempotent.
    ledger['packages'][package_id]={'digest':data['digest'],'status':'importing','path':str(data['path'].relative_to(root)),'source_hashes':data['source_hashes'],'jobs':[read(p)['id'] for p in plans],'book_id':book_id,'updated_at':stamp()};write(ledger_file,ledger)
    for plan in plans:inv.register(plan)
    ledger['packages'][package_id]['status']='prepared';write(ledger_file,ledger)
    return {'package':package_id,'status':'prepared','videos':len(plans)}

def restore_gif_members(imported,archive,records,required):
    """Extend old cached inventories without renumbering existing panel paths."""
    known={Path(r['source']).relative_to(imported/'source/extracted').as_posix() for r in records}
    missing=set(required)-known
    if not missing:return records
    updated=list(records)
    with checked_zip(archive) as z:
        for name in sorted(missing):
            if Path(name).suffix.lower()!='.gif':raise ValueError('Ảnh chưa được nhập từ ZIP nguồn: '+name)
            member_name(name)
            raw=z.read(name);source=imported/'source/extracted'/name
            source.parent.mkdir(parents=True,exist_ok=True);source.write_bytes(raw)
            dest=imported/'panels'/('gif-'+hashlib.sha256(name.encode()).hexdigest()[:16]+'.png')
            with Image.open(io.BytesIO(raw)) as im:
                im.seek(0)
                with ImageOps.exif_transpose(im).convert('RGBA') as frame:
                    size=frame.size;frame.save(dest)
            updated.append({'index':max((r['index'] for r in updated),default=0)+1,'path':dest.relative_to(imported).as_posix(),'source':str(source),'width':size[0],'height':size[1]})
    write(imported/'source/panels.json',updated)
    return updated


def import_all(root,preflight=None,allowed_job_ids=None):
    """Import only explicitly selected jobs when running a frozen batch.

    CLI import still has its old unrestricted behavior. Passing selected IDs
    without a preflight snapshot is rejected rather than scanning everything.
    """
    root=Path(root).resolve();results=[];errors=[]
    if allowed_job_ids is not None and preflight is None:
        raise ValueError('Selected import requires an explicit preflight scan')
    from task_batch import discover
    preflight=preflight if preflight is not None else discover(root,reject_invalid=True)
    if allowed_job_ids is not None:
        selected=set(allowed_job_ids)
        observed={j['id'] for j in preflight['jobs']}
        if selected-observed:
            raise ValueError('Missing selected video IDs: '+', '.join(sorted(selected-observed)))
        allowed={j['task_path'] for j in preflight['jobs'] if j['id'] in selected}
    else:
        allowed={j['task_path'] for j in preflight['jobs']}
    errors=[{'path':str(root/'input'),'error':e} for e in preflight['errors']]
    reject_candidates=[]
    # Serialize imports, while inventory/register retain their own batch locks.
    with locked(root/'tool/cache/manual-import.lock'):
        for folder in manual_folders(root):
            # Check the explicit path allowlist BEFORE inspecting ZIP content.
            tasks=[p for p in sorted(folder.glob('*.zip'))
                   if str(p.relative_to(root)) in allowed and is_task_zip(p)]
            for path in tasks:
                phase='validate'
                try:
                    from task_protocol import sync_package,attach,metadata
                    data=load_package(root,path);before=data['digest']
                    phase='sync'
                    data=sync_package(root,data)
                    ledger_path=root/'input/000_system/manual-packages.json';ledger=read(ledger_path,{'packages':{}});old=ledger['packages'].get(data['manifest']['package_id'])
                    if old and old['digest']==before:
                        old.update(digest=data['digest'],path=str(data['path'].relative_to(root)),source_hashes=data['source_hashes'])
                        h=read(root/'input/000_system/history.json',{});book=h.get('books',{}).get(old.get('book_id'))
                        if book:book['input_folder']=str(folder.relative_to(root));write(root/'input/000_system/history.json',h)
                        write(ledger_path,ledger)
                    phase='import'
                    result=import_one(root,data)
                    phase='attach'
                    prefix=hashlib.sha256(data['manifest']['package_id'].encode()).hexdigest()[:16]
                    attach(root,data,[prefix+'-'+v['id'] for v in data['manifest']['videos']]);results.append(result)
                except Exception as exc:
                    from task_protocol import log
                    log(root,'task_import_failed',path=str(path),phase=phase,error=str(exc),exception=type(exc).__name__)
                    conflict=phase=='import' and isinstance(exc,ValueError) and str(exc).startswith(('package_id already reserved for different content','Original chapter ZIP changed after package import','Registered package moved to a different story','Registered source binding differs','Video folder already reserved'))
                    if isinstance(exc,InvalidTaskPackage) or conflict:
                        # Do NOT recycle under manual-import.lock: reject()
                        # needs that lock to atomically retire affected jobs.
                        reject_candidates.append((path,exc))
                    else:
                        errors.append({'path':str(path),'error':str(exc),'system':__import__('batch_import').system_failure(exc)})
    rejected=[]
    for path,exc in reject_candidates:
        try:
            from rejected_tasks import reject
            record=reject(root,path,exc)
            rejected.append(record)
            if not record.get('recycled'):
                errors.append({'path':str(path),'error':str(exc)+' • Không đưa được ZIP vào Thùng rác: '+record.get('recycle_error','không rõ lỗi')})
        except Exception as recycle_error:
            errors.append({'path':str(path),'error':str(exc)+' • Không đưa được ZIP vào Thùng rác: '+str(recycle_error)})
    report={'packages':results,'errors':errors,'blocking_errors':[e for e in errors if e.get('system')],'rejected':rejected,'updated_at':stamp()}
    write(root/'tool/cache/manual-import-report.json',report)
    return report

def task_name(archives,title):
    stems=[re.sub(r'_files$','',Path(a).stem,flags=re.I) for a in archives]
    matches=[re.fullmatch(r'(.*?)(\d+)',s) for s in stems]
    if matches and all(matches) and len({m[1] for m in matches})==1:
        nums=sorted({int(m[2]) for m in matches});tail=str(nums[0]) if len(nums)==1 else f'{nums[0]}-{nums[-1]}' if nums==list(range(nums[0],nums[-1]+1)) else '+'.join(map(str,nums))
        stem=matches[0][1]+tail
    else:stem='+'.join(stems)
    if len(stem)>150:stem=title+f'_{len(stems)}chap'
    stem=re.sub(r'^\d{6}_','',stem)  # Only one current-date prefix on new exports.
    return datetime.now().strftime('%d%m%y')+'_'+stem+'_tac-vu.zip'

def chapter_label(source,title):
    """Folder supplies the story; chap/chapter supplies its chapter number."""
    stem=source.stem if source.is_file() else source.name
    stem=re.sub(r'_files$','',stem,flags=re.I).strip()
    if stem.casefold().startswith(title.casefold()):
        tail=stem[len(title):]
        if not tail or not tail[0].isalnum():stem=tail.strip(' -_')
    match=re.search(r'(?<!\w)(?:chapter|chap)\s*[-_. ]?\s*(\d+(?:[.,]\d+)?)',stem,re.I)
    if match:
        number=match[1].replace(',','.')
        tail=stem[match.end():].strip(' -_')
        label=f'{title} chap {number}'+(' '+tail if tail else '')
        return number,label
    return None,f'{title} {stem}'.strip()


def chapter_zip_name(source,title):
    if source.is_file() and source.suffix.lower()=='.zip':return source.name
    _,label=chapter_label(source,title)
    label=re.sub(r'[<>:"/\\|?*]','-',label).rstrip(' .')[:200]
    return label+'_files.zip'


def stage_legacy(root,story=None):
    """Copy/compress legacy sources. Keep originals until the tool archives them."""
    from batches import content_hash
    from input_groups import payload
    inv=bind_inventory(root);result=[];skipped=[]
    folders=payload(root)
    if story is not None:
        selected=inside(story,root/'input')
        folders=[folder for folder in folders if folder.resolve()==selected]
        if len(folders)!=1 or not selected.is_dir() or manual_story(selected,root) or not platform_for(selected,root):raise ValueError('Select one existing original input story')
    for folder in folders:
        if not folder.is_dir() or manual_story(folder,root):continue
        platform=platform_for(folder,root)
        if not platform:continue
        existing=next((b for b in read(inv.HISTORY,{'books':{}})['books'].values() if b.get('input_folder')==str(folder.relative_to(root)) and b.get('videos')),None)
        if existing:
            skipped.append({'source':str(folder),'reason':'Legacy jobs already registered; preserve immutable plans'});continue
        title,quota=inv.identity(folder);target=root/'input'/MANUAL/platform/title
        origin={'source':str(folder.relative_to(root)),'hash':content_hash(folder),'requested_videos':quota}
        if target.exists():
            old=read(target/'legacy-origin.json',{})
            if old.get('source')!=origin['source'] or old.get('hash')!=origin['hash'] or old.get('requested_videos',quota)!=quota:raise ValueError('Staging folder exists with different sources: '+str(target))
            result.append(str(target));continue
        def order(source):
            number,_=chapter_label(source,title)
            return (0,float(number),inv.natural(source)) if number is not None else (1,0,inv.natural(source))
        sources=sorted(inv.chapter_sources(folder),key=order)
        if not sources:continue
        final_target=target
        target=root/'tool/cache/staging'/('package-'+uuid.uuid4().hex)
        target.mkdir(parents=True)
        try:
            for source in sources:
                dest=target/chapter_zip_name(source,title)
                if dest.exists():raise ValueError('Duplicate chapter ZIP name: '+dest.name)
                if source.suffix.lower()=='.zip':
                    with checked_zip(source):pass
                    import shutil;shutil.copy2(source,dest)
                else:
                    if source.suffix.lower() in {'.html','.htm'}:
                        # Shared importer preserves the HTML's reading order and filters UI assets.
                        import contextlib
                        temp=root/'tool/cache/staging'/uuid.uuid4().hex
                        with contextlib.redirect_stdout(io.StringIO()):inv.load_workflow().initialize(source,temp,'','',None,track_latest=False)
                        entries=[(temp/r['path'],Path(r['path']).name) for r in read(temp/'source/panels.json')]
                    elif source.is_dir():
                        images=[p for p in sorted(source.rglob('*'),key=inv.natural) if p.is_file() and p.suffix.lower() in IMAGES]
                        entries=[(p,f'{i:03}{p.suffix.lower()}') for i,p in enumerate(images,1)]
                    else:entries=[(source,source.name)]
                    if not entries:raise ValueError('No chapter images: '+str(source))
                    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
                        for p,name in entries:z.write(p,name)
            write(target/'legacy-origin.json',origin)
            final_target.parent.mkdir(parents=True,exist_ok=True)
            if content_hash(folder)!=origin['hash']:raise ValueError('Source changed during compression; originals kept')
            target.rename(final_target);result.append(str(final_target))
        except Exception:
            # Leave evidence for inspection; never remove or overwrite original inputs.
            raise
    return {'staged':result,'skipped':skipped}

def export_book(root,book_id):
    """Convert authored native draft plans to the same portable, image-free package."""
    inv=bind_inventory(root);h=read(inv.HISTORY);book=h['books'][book_id];folder=root/book['input_folder']
    if not manual_story(folder,root):raise ValueError('Run stage-legacy then scan before planning')
    project=root/book['project'];m={'format':FORMAT,'version':1,'package_id':'local-'+uuid.uuid4().hex,'book_title':book['title'],'requested_videos':book['target_videos'],'source_archives':[],'source_images':[],'chapters':[],'videos':[],'summary':'story-summary.json'};summary={'book_title':book['title'],'chapters':[]};lookup={}
    for n,c in enumerate(book['chapters'].values(),1):
        aid=f'archive-{n:03}';cid=f'chapter-{n:03}';source=folder/Path(c['input_relative']).name;imported=project/c['import'];records=read(imported/'source/panels.json');ids=[]
        m['source_archives'].append({'id':aid,'filename':source.name,'sha256':digest(source)})
        with zipfile.ZipFile(source) as z:
            for order,r in enumerate(records):
                sid=f'image-{n:03}-{order:04}';member=Path(r['source']).relative_to(imported/'source/extracted').as_posix();lookup[(imported/r['path']).resolve()]=sid;ids.append(sid)
                m['source_images'].append({'id':sid,'archive_id':aid,'member':member,'width':r['width'],'height':r['height'],'sha256':hashlib.sha256(z.read(member)).hexdigest(),'chapter_id':cid,'reading_order':order})
        m['chapters'].append({'id':cid,'title':c['name'],'source_ids':ids})
        s=read(project/'chapters'/c['id']/'chapter.json')
        if s.get('status')!='read':raise ValueError('Read/summarize every chapter before export')
        summary['chapters'].append({'chapter_id':cid,**{k:s.get(k,[]) for k in ['summary','characters','highlights','causal_links','uncertainties']}})
    if any(is_task_zip(p) for p in folder.glob('*.zip')):raise ValueError('This story already has a task ZIP; preserve the existing package')
    plans=[p for p in sorted((project/'videos').glob('*/job.json')) if not (p.parent/'execute.json').exists()]
    if len(plans)!=book['target_videos']:raise ValueError('Draft count must equal quota; keep one final draft per video')
    files={'story-summary.json':summary}
    for index,p in enumerate(plans,1):
        raw=inv.validate_job(p);j={k:copy.deepcopy(raw[k]) for k in ['schema','title','narration','editorial','shots'] if k in raw};vid=f'video-{index:03}';j.update(schema=1,id=vid,bgm_enabled=False);refs=set()
        for s in j['shots']:
            s.pop('image',None);s['recipe']={'source_ids':[lookup[(p.parent/x).resolve()] for x in s['recipe']['sources']],'crop':s['recipe']['crop']};refs.update(s['recipe']['source_ids'])
            for boundary in ['from','to']:
                value=s[boundary+'_phrase']
                if value!=int(value) and not s.get(boundary+'_cue'):raise ValueError('Export requires cue for intra-phrase boundary')
                s[boundary+'_phrase']=int(value)
        j['source_ids']=sorted(refs);base=f'videos/{vid}';m['videos'].append({'id':vid,'job':base+'/job.json','thumbnail':base+'/thumbnail.json'});files[base+'/job.json']=j
        files[base+'/thumbnail.json']=raw.get('thumbnail') or read(p.parent/'thumbnail.json')
    files['manifest.json']=m;target=folder/task_name([a['filename'] for a in m['source_archives']],book['title'])
    if target.exists():raise FileExistsError('Keep existing task package; do not overwrite: '+str(target))
    temp=target.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in files.items():z.writestr(name,json.dumps(value,ensure_ascii=False,indent=2))
    # Validate the final portable package before exposing it to the worker.
    os.replace(temp,target)
    try:load_package(root,target)
    except Exception:
        failed=root/'tool/cache/manual-export-errors';failed.mkdir(parents=True,exist_ok=True)
        target.rename(failed/(m['package_id']+'.zip'));raise
    return {'package':str(target),'videos':len(plans)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['stage-legacy','import','check','export']);p.add_argument('value',nargs='?');p.add_argument('--root',type=Path,default=workspace_root(__file__));p.add_argument('--story',type=Path,help='Stage only this original input story');a=p.parse_args();root=a.root.resolve()
    if a.story and a.action!='stage-legacy':p.error('--story is only supported by stage-legacy')
    if a.action=='stage-legacy':result=stage_legacy(root,a.story)
    elif a.action=='import':result=import_all(root)
    elif a.action=='export':result=export_book(root,a.value)
    else:
        d=load_package(root,Path(a.value));result={'valid':True,'package':d['manifest']['package_id'],'videos':len(d['jobs'])}
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
