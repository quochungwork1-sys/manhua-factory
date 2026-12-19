"""Verified relocation behind stable INPUT/OUTPUT aliases; no plan rewriting."""
import hashlib,json,os,shutil,subprocess,tempfile,uuid
from pathlib import Path

KINDS=('input','output')

def manifest(root):return Path(root)/'projects/000_system/runtime/data-locations.json'

def load(root):
    path=manifest(root)
    if not path.exists():return {'schema':1,'locations':{}}
    value=json.loads(path.read_text(encoding='utf-8'))
    if value.get('schema')!=1:raise ValueError('Cấu hình thư mục không hợp lệ')
    return value

def save(root,data):
    path=manifest(root);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.locations-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)

def linked(path):return path.is_symlink() or path.is_junction()

def junction(alias,target):
    # User paths are arguments, never interpreted as cmd/batch source text.
    import ctypes
    target=Path(target).resolve();alias=Path(alias)
    alias.mkdir()
    try:
        import struct
        substitute=('\\??\\'+str(target)).encode('utf-16le');display=str(target).encode('utf-16le')
        buf=substitute+b'\0\0'+display+b'\0\0'
        payload=struct.pack('<HHHH',0,len(substitute),len(substitute)+2,len(display))+buf
        data=struct.pack('<LHH',0xA0000003,len(payload),0)+payload
        k=ctypes.WinDLL('kernel32',use_last_error=True)
        k.CreateFileW.restype=ctypes.c_void_p
        h=k.CreateFileW(str(alias),0x40000000,0,None,3,0x02200000,None)
        if h==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
        try:
            count=ctypes.c_ulong()
            if not k.DeviceIoControl(ctypes.c_void_p(h),0x000900A4,data,len(data),None,0,ctypes.byref(count),None):raise ctypes.WinError(ctypes.get_last_error())
        finally:k.CloseHandle(ctypes.c_void_p(h))
    except BaseException:
        if alias.exists() and not linked(alias):alias.rmdir()
        raise

def recover(root):
    root=Path(root);data=load(root);changed=False
    for kind,entry in list(data['locations'].items()):
        if kind not in KINDS:raise ValueError('Loại thư mục không hợp lệ')
        alias=root/kind;target=Path(entry['target'])
        if entry.get('phase')=='switching':
            backup=Path(entry['backup'])
            if backup.parent!=root or not backup.name.startswith('.'+kind+'-previous-'):raise ValueError('Backup thư mục không hợp lệ')
            if linked(alias) and alias.resolve()==target.resolve():entry['phase']='active';changed=True
            elif not alias.exists() and backup.is_dir() and not linked(backup):
                backup.rename(alias);entry['phase']='rolled_back';changed=True
            elif alias.is_dir() and not linked(alias) and not backup.exists():
                if entry.get('old'):data['locations'][kind]=entry['old']
                else:data['locations'].pop(kind,None)
                changed=True;continue
            elif linked(alias) and alias.resolve()==Path(entry['previous_target']).resolve() and entry.get('old'):
                data['locations'][kind]=entry['old'];changed=True;continue
            elif not alias.exists() and (entry.get('old') or {}).get('phase')=='active':
                junction(alias,Path(entry['previous_target']));data['locations'][kind]=entry['old'];changed=True
            else:raise RuntimeError('Cần kiểm tra chuyển thư mục còn dở: '+kind)
        if entry.get('phase')=='active' and not alias.exists() and target.is_dir():junction(alias,target)
        if entry.get('phase')=='active' and (not linked(alias) or alias.resolve()!=target.resolve()):raise RuntimeError('Liên kết '+kind.upper()+' đã đổi hoặc ổ đĩa chưa sẵn sàng')
    if changed:save(root,data)

def registered_alias(root,kind):
    alias=Path(root)/kind;entry=load(root)['locations'].get(kind,{})
    return bool(entry.get('phase')=='active' and linked(alias) and alias.resolve()==Path(entry['target']).resolve())

def logical_inside(path,base):
    """Return lexical aliases only for explicitly registered, verified mappings."""
    path=Path(os.path.abspath(path));base=Path(os.path.abspath(base))
    for root in [base,*base.parents]:
        if not manifest(root).is_file():continue
        for kind in KINDS:
            alias=root/kind
            if path!=alias and path.is_relative_to(alias) and path.is_relative_to(base) and path!=base:
                if not registered_alias(root,kind):raise ValueError('Thư mục dữ liệu chưa được xác nhận')
                if not path.resolve().is_relative_to(base.resolve()):
                    # A broader installation root contains a registered data alias.
                    if not alias.is_relative_to(base) or not path.resolve().is_relative_to(alias.resolve()):raise ValueError('Đường dẫn vượt thư mục dữ liệu')
                return path
        break
    return None

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def inventory(folder,root,kind):
    files={};directories=[];skills=None
    for parent,dirs,names in os.walk(folder,followlinks=False):
        for name in dirs[:]:
            p=Path(parent)/name
            if linked(p):
                if kind=='input' and p==folder/'000_SKILLSETS' and p.resolve()==(root/'000_SKILLSETS').resolve():skills=p.resolve();dirs.remove(name)
                else:raise ValueError('Không chuyển thư mục có liên kết lạ: '+str(p))
            else:directories.append(p.relative_to(folder))
        for name in names:
            p=Path(parent)/name
            if linked(p):raise ValueError('Không chuyển liên kết tệp: '+str(p))
            files[p.relative_to(folder)]=(p.stat().st_size,digest(p))
    return files,directories,skills

def move(root,kind,destination,progress=lambda message:None):
    from video_library import idle_worker
    from storage import locked
    root=Path(root).resolve()
    if kind not in KINDS:raise ValueError('Chỉ được đổi INPUT hoặc OUTPUT')
    with idle_worker(root),locked(root/'tool/cache/batch.lock'),locked(root/'tool/cache/manual-import.lock'):
        recover(root)
        install_uninstall_hook(root)
        alias=root/kind;source=alias.resolve();dest=Path(destination).absolute()
        if str(dest).startswith('\\\\'):raise ValueError('Chọn thư mục trên ổ đĩa cục bộ')
        if dest==source:return {'target':str(source),'unchanged':True,'shortcut_warnings':[]}
        for p in [dest,*dest.parents]:
            if linked(p):raise ValueError('Thư mục mới không được đi qua liên kết')
        dest=dest.resolve()
        other=(root/('output' if kind=='input' else 'input')).resolve()
        protected=[root,source,other]
        if any(dest==p or dest.is_relative_to(p) or p.is_relative_to(dest) for p in protected):raise ValueError('Chọn thư mục riêng ngoài thư mục cài và các thư mục dữ liệu hiện tại')
        if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):raise ValueError('Thư mục đích phải trống để tránh trộn hoặc ghi đè dữ liệu')
        progress('Đang kiểm tra dữ liệu và dung lượng…')
        files,dirs,skills=inventory(source,root,kind)
        ancestor=dest.parent
        while not ancestor.exists():ancestor=ancestor.parent
        needed=sum(size for size,_ in files.values())
        if shutil.disk_usage(ancestor).free<needed+64*1024**2:raise OSError('Ổ đích không đủ dung lượng để chuyển an toàn')
        existed=dest.exists();dest.mkdir(parents=True,exist_ok=True)
        # A destination marker distinguishes app-owned data from unrelated folders.
        marker=dest/'.manhua-data-owner.json'
        marker.write_text(json.dumps({'root':str(root),'kind':kind}),encoding='utf-8')
        try:
            for relative in dirs:(dest/relative).mkdir(parents=True,exist_ok=True)
            for n,(relative,(size,sha)) in enumerate(files.items(),1):
                progress(f'Đang chuyển {n}/{len(files)} tệp…')
                target=dest/relative;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source/relative,target)
                if target.stat().st_size!=size or digest(target)!=sha:raise OSError('Xác minh tệp không khớp: '+str(relative))
            # The first relocation may contain the read-only process shortcut.
            if skills:junction(dest/'000_SKILLSETS',skills)
            if inventory(source,root,kind)[0]!=files:raise OSError('Dữ liệu nguồn vừa thay đổi; chưa chuyển thư mục')
            data=load(root);old=data['locations'].get(kind)
            backup=root/('.'+kind+'-previous-'+uuid.uuid4().hex)
            entry={'target':str(dest),'phase':'switching','backup':str(backup),'previous_target':str(source),'old':old}
            data['locations'][kind]=entry;save(root,data)
            if linked(alias):os.rmdir(alias)
            else:alias.rename(backup)
            try:junction(alias,dest)
            except BaseException:
                if backup.exists():backup.rename(alias)
                else:junction(alias,source)
                if old:data['locations'][kind]=old
                else:data['locations'].pop(kind,None)
                save(root,data);raise
            entry['phase']='active';entry.pop('old',None);save(root,data)
        except BaseException:
            # Retain both original and incomplete destination for safe inspection.
            raise
        warnings=[]
        try:refresh_shortcuts(root,kind,source,dest)
        except Exception as exc:warnings.append('Đã chuyển dữ liệu, chưa cập nhật được shortcut: '+str(exc))
        # Originals are retained under a named backup until explicit cleanup;
        # external previous destinations are never deleted by relocation.
        return {'target':str(dest),'unchanged':False,'backup':str(backup) if backup.exists() else str(source),'shortcut_warnings':warnings}

def refresh_shortcuts(root,kind,old,dest):
    script=r'''
$c=[Console]::In.ReadToEnd() | ConvertFrom-Json
$s=New-Object -ComObject WScript.Shell
$folders=@([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('CommonDesktopDirectory'),(Join-Path ([Environment]::GetFolderPath('Programs')) 'Manhua Factory'))
foreach($folder in $folders){
 if(!(Test-Path -LiteralPath $folder)){continue}
 foreach($f in (Get-ChildItem -LiteralPath $folder -Filter '*.lnk' -File)){
  $l=$s.CreateShortcut($f.FullName)
  if($l.TargetPath.TrimEnd('\') -ieq $c.alias -or ($l.TargetPath.TrimEnd('\') -ieq $c.old -and $f.BaseName -like ('*'+$c.kind+'*'))){
   $l.TargetPath=$c.dest;$l.WorkingDirectory=$c.dest;$l.Save()
  }
 }
}
'''
    import base64
    ps=Path(os.environ['WINDIR'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
    subprocess.run([str(ps),'-NoProfile','-NonInteractive','-EncodedCommand',base64.b64encode(script.encode('utf-16le')).decode()],input=json.dumps({'alias':str(root/kind),'old':str(old),'dest':str(dest),'kind':kind}),text=True,capture_output=True,check=True,timeout=30,creationflags=0x08000000)


def detach_for_uninstall(root):
    root=Path(root);data=load(root)
    for kind,entry in list(data['locations'].items()):
        if kind not in KINDS or entry.get('phase')!='active':continue
        alias=root/kind
        if not registered_alias(root,kind):raise ValueError('Không xác nhận được thư mục ngoài ứng dụng')
        if kind=='input':
            skill=alias/'000_SKILLSETS'
            if linked(skill):
                if skill.resolve()!=(root/'000_SKILLSETS').resolve():raise ValueError('Liên kết skill không đúng')
                os.rmdir(skill)
        os.rmdir(alias)


def install_uninstall_hook(root):
    owner=Path(root).parent
    marker=owner/'.manhua-install-id'
    if not marker.exists():return
    if marker.read_text(encoding='ascii').strip()!='ManhuaFactory.20261127.1':raise ValueError('Không xác nhận được bộ cài để bảo vệ dữ liệu ngoài ứng dụng')
    source=Path(root)/'projects/000_system/tool/setup_support_payload.py'
    target=owner/'setup_support.py'
    if not source.is_file() or not target.is_file():raise FileNotFoundError('Thiếu helper gỡ cài đặt; chưa đổi thư mục')
    data=source.read_bytes()
    if target.read_bytes()==data:return
    backup=Path(root)/'tool/cache/setup-support-before-relocation.py'
    if not backup.exists():backup.write_bytes(target.read_bytes())
    fd,name=tempfile.mkstemp(prefix='.mf-setup-',suffix='.tmp',dir=owner)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,target)
    finally:
        if os.path.exists(name):os.unlink(name)
