"""Atomic JSON storage shared by planner and local renderer; no model API."""
import contextlib,hashlib,json,os,time,tempfile
from pathlib import Path
import msvcrt


def io_path(path):
    """Absolute, normalized Win32 IO path without a machine-wide registry change."""
    value=os.path.abspath(os.fspath(path))
    if os.name=='nt' and len(value)>=248 and not value.startswith('\\\\?\\'):
        value='\\\\?\\UNC\\'+value[2:] if value.startswith('\\\\') else '\\\\?\\'+value
    return Path(value)

def system_path(path):
    path=Path(path)
    for root in [path.parent,*path.parents]:
        marker=root/'projects/000_system/layout.json'
        if not io_path(marker).exists():continue
        try:relative=path.relative_to(root)
        except ValueError:continue
        names={'settings.json','output-layout.json','queue.json','planning-status.json'}
        if len(relative.parts)==1:
            for name in names:
                if relative.name==name or relative.name.startswith(name+'.'):return root/'projects/000_system/runtime'/relative.name
        if relative.parts[:2]==('input','000_system') and len(relative.parts)==3:
            for name in {'history.json','execution.json','manual-packages.json'}:
                if relative.name==name or relative.name.startswith(name+'.'):return root/'projects/000_system/runtime'/relative.name
        break
    return path

class StorageJSONError(OSError):pass


def read(path,default=None):
    path=system_path(path)
    target=io_path(path)
    if not target.exists():return default
    # Coordinate GUI polling and worker replacement, including Windows volumes
    # which reject replacing an open target despite file-sharing flags.
    with locked(str(path)+'.io.lock',interval=.002,timeout=5):
        try:
            with target.open('r',encoding='utf-8-sig') as stream:return json.load(stream)
        except FileNotFoundError:return default
        except (json.JSONDecodeError,UnicodeDecodeError) as exc:
            raise StorageJSONError(f'JSON không hợp lệ: {path}: {exc}') from exc


def write(path,data):
    path=system_path(path);target=io_path(path);target.parent.mkdir(parents=True,exist_ok=True)
    # Same-directory exclusive creation preserves atomic replace. A short random
    # basename does not append PID/UUID to already long user-facing filenames.
    fd,name=tempfile.mkstemp(prefix='.mf-',suffix='.tmp',dir=io_path(path.parent))
    temp=Path(name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        with locked(str(path)+'.io.lock',interval=.002,timeout=5):
            deadline=time.monotonic()+4;delay=.005
            while True:
                try:os.replace(temp,target);break
                except OSError as exc:
                    # Retry short locks from antivirus or the previous GUI build.
                    # Never truncate the live file as a fallback.
                    if getattr(exc,'winerror',None) not in {5,32,33} or time.monotonic()>=deadline:raise
                    time.sleep(delay);delay=min(.15,delay*1.7)
    finally:
        if temp.exists():temp.unlink()

@contextlib.contextmanager
def locked(path,interval=.05,timeout=None):
    path=io_path(system_path(path));path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as f:
        if f.tell()==0:f.write(b'0');f.flush()
        deadline=None if timeout is None else time.monotonic()+timeout
        while True:
            try:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1);break
            except OSError as exc:
                if deadline is not None and time.monotonic()>=deadline:raise TimeoutError('Tệp đang bị khóa quá lâu: '+str(path)) from exc
                time.sleep(interval)
        try:yield
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def update(path,default,fn):
    with locked(str(path)+'.lock',timeout=5):
        value=read(path,default);result=fn(value);write(path,value);return result

def digest(path):
    h=hashlib.sha256()
    with io_path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def inside(path,root):
    from data_locations import logical_inside
    logical=logical_inside(path,root)
    if logical is not None:return logical
    p=Path(path).resolve();r=Path(root).resolve()
    if p==r or not p.is_relative_to(r):raise ValueError(f'Path must be strictly inside {r}: {p}')
    return p

def stamp():
    import datetime
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).isoformat(timespec='seconds')
