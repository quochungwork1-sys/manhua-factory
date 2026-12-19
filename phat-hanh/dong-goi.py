"""Đóng gói Update và Recovery từ mã trong repo. Chỉ ghi vào artifacts/, không đưa gì lên mạng.

python phat-hanh/dong-goi.py <thư mục chứa các file khôi phục của bản trước>
"""
import hashlib,json,re,sys,zipfile
from pathlib import Path
R=Path(__file__).resolve().parents[1];T=R/'Project Edit Video/projects/000_system/tool';OUT=R/'artifacts';OUT.mkdir(exist_ok=True)
VERSION=re.search(r'VERSION="([\d.]+)"',(T/'app_version.py').read_text(encoding='utf-8'))[1]
TEST=('test_','retry_','edit_test_workspace')
found=[p for p in T.glob('*.py') if not p.name.startswith(TEST)]
found+=[p for p in (T/'assets').rglob('*') if p.suffix.lower() in {'.ico','.png'}]
found+=[p for p in (R/'manhua-video-edit/scripts').glob('*.py') if not p.name.startswith('test_')]
found+=[R/'Project Edit Video/ManhuaFactory.exe',T/'ManhuaFactory.exe']
files={p.relative_to(R).as_posix():p.read_bytes() for p in sorted(found)}
for name,data in files.items():
    if name.endswith('.py'):compile(data,name,'exec')
update=OUT/'ManhuaFactory-Update.zip'
with zipfile.ZipFile(update,'w',zipfile.ZIP_STORED) as z:
    z.writestr('update-manifest.json',json.dumps({'schema':1,'version':VERSION,'files':{n:hashlib.sha256(v).hexdigest() for n,v in files.items()}}))
    for n,v in files.items():z.writestr(n,v)
digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();result=[update]
if len(sys.argv)>1:
    recovery=OUT/f"ManhuaFactory-Recovery-{''.join(VERSION.split('.')[:3])}.zip"
    with zipfile.ZipFile(recovery,'w',zipfile.ZIP_STORED) as z:
        for p in sorted(Path(sys.argv[1]).iterdir()):
            if p.is_file() and p.name not in (update.name,'UPDATE-SHA256.txt'):z.write(p,p.name)
        z.write(update,update.name);z.writestr('UPDATE-SHA256.txt',digest(update))
    result.append(recovery)
for p in result:
    with zipfile.ZipFile(p) as z:assert z.testzip() is None
    print(p.name,p.stat().st_size,digest(p))
