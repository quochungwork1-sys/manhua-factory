"""Run from a copied helper after the UI exits; transactional application updates."""
import argparse,hashlib,json,os,shutil,stat,subprocess,sys,time,zipfile,zlib
from pathlib import Path,PurePosixPath

def allowed(name):
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:return False
    if name in {'Project Edit Video/ManhuaFactory.exe','Project Edit Video/projects/000_system/tool/ManhuaFactory.exe'}:return True
    if p.parent==PurePosixPath('Project Edit Video/projects/000_system/tool') and p.suffix=='.py':return True
    if p.parts[:2]==('manhua-video-edit','scripts') and p.suffix=='.py':return True
    if name.startswith('Project Edit Video/projects/000_system/tool/assets/') and p.suffix.lower() in {'.png','.ico'}:return True
    return False

def unpack(package,stage):
    with zipfile.ZipFile(package) as archive:
        infos=archive.infolist();names=[item.filename for item in infos]
        if len(names)!=len(set(n.casefold() for n in names)):raise ValueError('Duplicate update paths')
        manifest=json.loads(archive.read('update-manifest.json'))
        if manifest.get('schema')!=1 or not isinstance(manifest.get('files'),dict) or not manifest['files']:raise ValueError('Invalid update manifest')
        if set(names)!=set(manifest['files'])|{'update-manifest.json'}:raise ValueError('Unexpected update member')
        if sum(i.file_size for i in infos)>500*1024*1024:raise ValueError('Update too large')
        for name,expected in manifest['files'].items():
            if not allowed(name):raise ValueError('Protected update target: '+name)
            info=archive.getinfo(name)
            if stat.S_ISLNK(info.external_attr>>16):raise ValueError('Update symlink')
            data=archive.read(name)
            if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('Invalid update hash: '+name)
            output=stage/name;output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(data)
    return manifest

def verify(package):
    """Read and hash every member before closing the UI or changing files."""
    try:
        with zipfile.ZipFile(package) as archive:
            infos=archive.infolist();names=[item.filename for item in infos]
            if len(names)!=len(set(n.casefold() for n in names)):raise ValueError('Duplicate update paths')
            manifest=json.loads(archive.read('update-manifest.json'))
            if manifest.get('schema')!=1 or not isinstance(manifest.get('files'),dict) or not manifest['files']:raise ValueError('Invalid update manifest')
            if set(names)!=set(manifest['files'])|{'update-manifest.json'}:raise ValueError('Unexpected update member')
            if sum(i.file_size for i in infos)>500*1024*1024:raise ValueError('Update too large')
            for name,expected in manifest['files'].items():
                if not allowed(name) or stat.S_ISLNK(archive.getinfo(name).external_attr>>16):raise ValueError('Protected update target: '+name)
                if hashlib.sha256(archive.read(name)).hexdigest()!=expected:raise ValueError('Invalid update hash: '+name)
        return manifest
    except (zipfile.BadZipFile,zlib.error,EOFError) as exc:
        raise ValueError('Gói cập nhật bị hỏng khi giải nén. Hãy tải lại bản phát hành mới; chưa thay file chương trình nào.') from exc

def apply(package,root,work,check=None):
    root=Path(root).resolve();work=Path(work).resolve();stage=work/'staged';backup=work/'rollback'
    if stage.exists() or backup.exists():raise ValueError('Update transaction already exists')
    verify(package)
    manifest=unpack(package,stage);changed=[]
    try:
        for name in manifest['files']:
            target=root/name
            if not target.resolve().is_relative_to(root):raise ValueError('Update target escapes installation')
            for parent in [target.parent,*target.parent.parents]:
                if parent==root:break
                if parent.is_symlink() or parent.is_junction():raise ValueError('Update target crosses directory link')
            old=backup/name
            if target.exists():old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(target,old)
            changed.append((target,old,old.exists()))
            target.parent.mkdir(parents=True,exist_ok=True)
            temporary=target.with_name(target.name+'.update-tmp')
            shutil.copy2(stage/name,temporary);os.replace(temporary,target)
        if check:check()
        else:
            project=root/'Project Edit Video'
            mode=root/'.manhua-ui-mode.json'
            source=mode.exists() and json.loads(mode.read_text(encoding='utf-8')).get('mode')=='source'
            command=[str(root/'runtime/python/python.exe'),str(project/'projects/000_system/tool/installed_launch.py')]
            subprocess.run([*command,'--runtime-check'],cwd=project,timeout=45,check=True)
            report=json.loads((project/'tool/cache/runtime-check.json').read_text(encoding='utf-8'))
            if report.get('status')!='PASS':raise ValueError('Updated runtime check failed')
        return manifest
    except Exception:
        for target,old,existed in reversed(changed):
            if existed:shutil.copy2(old,target)
            elif target.exists():target.unlink()
        raise

def wait_for_ui_exit(root,pid,created,timeout=60):
    """Wait for both the GUI and its onefile wrapper, without terminating either."""
    import psutil
    root=Path(root).resolve()
    binaries={(root/'Project Edit Video/ManhuaFactory.exe').resolve(),(root/'Project Edit Video/projects/000_system/tool/ManhuaFactory.exe').resolve()}
    scripts={(root/'launch.py').resolve(),(root/'Project Edit Video/projects/000_system/tool/app.py').resolve(),(root/'Project Edit Video/projects/000_system/tool/installed_launch.py').resolve()}
    deadline=time.monotonic()+timeout
    while True:
        running=False
        try:running=abs(psutil.Process(pid).create_time()-created)<=.01
        except psutil.NoSuchProcess:pass
        for process in psutil.process_iter(['exe','cmdline']):
            try:
                exe=process.info.get('exe');args=process.info.get('cmdline') or []
                if exe and Path(exe).resolve() in binaries:running=True
                if exe and Path(exe).resolve().is_relative_to(root) and len(args)>1 and Path(args[1]).resolve() in scripts:running=True
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
        if not running:return
        if time.monotonic()>=deadline:raise TimeoutError('Tool cũ chưa thoát hẳn; chưa cập nhật và không mở thêm tool mới.')
        time.sleep(.2)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True);parser.add_argument('--package',type=Path,required=True);parser.add_argument('--pid',type=int,required=True);parser.add_argument('--created',type=float,required=True);args=parser.parse_args()
    root=args.root.resolve();tool=root/'Project Edit Video/projects/000_system/tool'
    # Source installations may use a minimal venv. Resolve the dependencies
    # already shipped locally before importing the helper's runtime modules.
    for folder in (root/'manhua-video-edit/.runtime',tool/'cache/build_lib',tool):
        if folder.is_dir():sys.path.insert(0,str(folder))
    import psutil
    from video_library import idle_worker
    from storage import write
    work=args.package.parent;result=work/'result.json'
    try:
        wait_for_ui_exit(root,args.pid,args.created)
        with idle_worker(root/'Project Edit Video'):
            manifest=apply(args.package,root,work)
        write(result,{'status':'PASS','version':manifest['version']})
        try:
            from shortcut_theme import refresh_existing
            refresh_existing(root)
        except Exception as exc:
            write(work/'shortcut-warning.json',{'warning':str(exc)})
    except Exception as exc:
        write(result,{'status':'FAIL','error':str(exc)})
        import ctypes
        ctypes.windll.user32.MessageBoxW(None,str(exc),'Manhua Factory — cập nhật chưa hoàn tất',0x10)
        return
    try:wait_for_ui_exit(root,args.pid,args.created,timeout=0)
    except TimeoutError:
        write(work/'relaunch-skipped.json',{'reason':'Một cửa sổ tool đã được mở; không mở thêm bản thứ hai.'})
        return
    launcher=tool/'installed_launch.py'
    subprocess.Popen([str(root/'runtime/python/pythonw.exe'),str(launcher)],cwd=root)

if __name__=='__main__':main()
