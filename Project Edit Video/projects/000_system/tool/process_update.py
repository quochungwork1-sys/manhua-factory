"""Versioned process documents, with local backups and a strict file contract."""
import base64,hashlib,io,json,os,shutil,stat,time,zipfile
from pathlib import Path,PurePosixPath
from app_version import VERSION

TOP={'STYLE.md','SKILL.md','Project-Guide.txt','PACKAGE-CONTRACT.md','CAMERA.md','PROMPTS'}
DOCS=TOP-{'PROMPTS'}

def version(value):return tuple(int(x) for x in value.lstrip('v').split('.'))

def inspect_bundle(data):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        infos=archive.infolist();names=[i.filename for i in infos]
        if len(names)!=len(set(n.casefold() for n in names)):raise ValueError('Gói quy trình có đường dẫn trùng')
        manifest=json.loads(archive.read('process-manifest.json'))
        if manifest.get('schema')!=1 or not isinstance(manifest.get('files'),dict):raise ValueError('Sai hợp đồng quy trình; cần cập nhật tool')
        if version(manifest.get('minimum_tool','9999.1.1.1'))>version(VERSION):raise ValueError('Quy trình mới yêu cầu cập nhật tool trước')
        files=manifest['files']
        if set(names)!=set(files)|{'process-manifest.json'}:raise ValueError('Gói quy trình chứa file ngoài manifest')
        if sum(i.file_size for i in infos)>64*1024*1024:raise ValueError('Gói quy trình quá lớn')
        if not DOCS<=set(files):raise ValueError('Gói quy trình thiếu tài liệu bắt buộc')
        payload={}
        for name,digest in files.items():
            p=PurePosixPath(name)
            if not p.parts or p.parts[0] not in TOP:raise ValueError('Có file quy trình mới ngoài danh sách hiện tại; cần cập nhật tool trước')
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name or (p.parts[0]!='PROMPTS' and len(p.parts)!=1):raise ValueError('Đường dẫn quy trình không hợp lệ')
            info=archive.getinfo(name)
            if stat.S_ISLNK(info.external_attr>>16):raise ValueError('Không nhận liên kết trong quy trình')
            value=archive.read(name)
            if hashlib.sha256(value).hexdigest()!=digest:raise ValueError('SHA-256 quy trình không khớp: '+name)
            payload[name]=value
    return manifest,payload

def install(project,data):
    project=Path(project).resolve();target=project/'000_SKILLSETS'
    manifest,files=inspect_bundle(data)
    settings_file=project/'projects/000_system/runtime/settings.json'
    settings=json.loads(settings_file.read_text(encoding='utf-8')) if settings_file.exists() else {}
    install_root=project.parent
    replacements={'__MANHUA_INSTALL_ROOT__':install_root.as_posix(),
                  '__MANHUA_PYTHON_EXE__':str(settings.get('python',install_root/'runtime/python/python.exe')),
                  '__MANHUA_PYTHON_SITE__':(install_root/'runtime/python/Lib/site-packages').as_posix()}
    localized={}
    for name,value in files.items():
        if Path(name).suffix.lower() in {'.md','.txt'}:
            text=value.decode('utf-8-sig')
            for before,after in replacements.items():text=text.replace(before,after)
            value=text.encode('utf-8')
        localized[name]=value
    files=localized
    signature=hashlib.sha256(data).hexdigest()
    marker=target/'.process-version.json'
    if marker.exists():
        previous=json.loads(marker.read_text(encoding='utf-8'))
        if version(previous.get('version','0.0.0.0'))>version(manifest['version']):return {'version':previous['version'],'unchanged':True}
        if previous.get('sha256')==signature and all((target/n).is_file() and (target/n).read_bytes()==value for n,value in files.items()):return {'version':manifest['version'],'unchanged':True}
    target.mkdir(parents=True,exist_ok=True)
    # BACKUPS is managed history, deliberately excluded from subsequent snapshots.
    originals=[p for p in target.iterdir() if p.name!='BACKUPS']
    for p in [target,*target.rglob('*')]:
        if p.is_symlink() or p.is_junction():raise ValueError('Thư mục quy trình có liên kết; giữ nguyên để kiểm tra')
    backup=target/'BACKUPS'/str(time.time_ns());backup.mkdir(parents=True)
    for item in originals:
        if item.is_dir():shutil.copytree(item,backup/item.name)
        else:shutil.copy2(item,backup/item.name)
    changed=[]
    try:
        # Replace the PROMPTS tree so removed prompts do not remain active.
        prompts=target/'PROMPTS'
        if prompts.exists():shutil.rmtree(prompts)
        for name,value in files.items():
            dest=target/name;dest.parent.mkdir(parents=True,exist_ok=True)
            temp=dest.with_name(dest.name+'.process-tmp');temp.write_bytes(value);os.replace(temp,dest);changed.append(dest)
        marker.write_text(json.dumps({'version':manifest['version'],'sha256':signature},indent=2),encoding='utf-8')
    except Exception:
        for item in list(target.iterdir()):
            if item.name in TOP or item.name=='.process-version.json':
                if item.is_dir():shutil.rmtree(item)
                else:item.unlink()
        for item in backup.iterdir():
            if item.is_dir():shutil.copytree(item,target/item.name,dirs_exist_ok=True)
            else:shutil.copy2(item,target/item.name)
        raise
    return {'version':manifest['version'],'backup':str(backup),'unchanged':False}

def install_embedded(project):
    from process_payload import PAYLOAD
    return install(project,base64.b64decode(PAYLOAD))

def latest_bundle():
    from software_update import request,REPOSITORY
    with request(f'https://api.github.com/repos/{REPOSITORY}/releases?per_page=30') as response:releases=json.load(response)
    if not isinstance(releases,list):raise ValueError('Không đọc được danh sách phát hành quy trình')
    releases=sorted((r for r in releases if not r.get('draft') and not r.get('prerelease')),key=lambda r:r.get('published_at') or '',reverse=True)
    asset=next((a for release in releases for a in release.get('assets',[]) if a['name']=='ManhuaFactory-Process.zip'),None)
    if not asset:raise ValueError('Bản phát hành chưa có gói quy trình')
    digest=asset.get('digest','')
    if not digest.startswith('sha256:'):raise ValueError('Chưa có SHA-256 gói quy trình')
    if not asset['browser_download_url'].startswith(f'https://github.com/{REPOSITORY}/releases/download/'):raise ValueError('Sai kho quy trình')
    with request(asset['browser_download_url']) as response:data=response.read(64*1024*1024+1)
    if len(data)>64*1024*1024 or hashlib.sha256(data).hexdigest()!=digest[7:]:raise ValueError('Gói quy trình tải về không khớp')
    inspect_bundle(data)
    return data
