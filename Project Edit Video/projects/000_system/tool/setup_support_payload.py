"""Setup configuration and guarded uninstall preparation for the Windows app."""
import argparse,json,os,sys
from pathlib import Path
from launch import ROOT,PROJECT,configure
sys.path.insert(0,str(PROJECT/'projects/000_system/tool'))

APP_ID='ManhuaFactory.20261127.1'

def check_running():
    import psutil
    for process in psutil.process_iter(['pid','name']):
        if process.pid==os.getpid():continue
        try:
            executable=Path(process.exe()).resolve()
            if not executable.is_relative_to(ROOT):continue
            name=(process.info['name'] or '').lower()
            args=process.cmdline()
            worker=any(arg.replace('\\','/').rsplit('/',1)[-1].lower() in {'worker.py','app.py','launch.py','installed_launch.py'} for arg in args[1:])
            if name=='manhuafactory.exe' or worker:
                raise RuntimeError('Hãy đóng Manhua Factory và worker trước khi cài hoặc gỡ.')
        except (psutil.NoSuchProcess,psutil.AccessDenied):continue

def configure_install(url=None,font_source=None):
    check_running()
    from windows_font import install_font
    font=install_font(font_source or ROOT/'assets/fonts/Bangers-Regular.ttf')
    (ROOT/'.manhua-font.json').write_text(json.dumps(font,ensure_ascii=False,indent=2),encoding='utf-8')
    from data_locations import recover
    recover(PROJECT)
    from install import junction
    for name in ('Manhuavn','Woacomic','Xalosach'):(PROJECT/'input'/name).mkdir(parents=True,exist_ok=True)
    (PROJECT/'input/000_system').mkdir(exist_ok=True)
    (PROJECT/'output').mkdir(exist_ok=True)
    junction(PROJECT/'tool',PROJECT/'projects/000_system/tool')
    junction(PROJECT/'input/000_SKILLSETS',PROJECT/'000_SKILLSETS')
    settings=configure()
    docs=list((PROJECT/'000_SKILLSETS').glob('*'))+[ROOT/'manhua-video-edit/SKILL.md']
    for doc in docs:
        if not doc.is_file() or doc.suffix.lower() not in ('.md','.txt'):continue
        text=doc.read_text(encoding='utf-8-sig')
        updated=text.replace('__MANHUA_INSTALL_ROOT__',ROOT.as_posix()).replace('__MANHUA_PYTHON_SITE__',(ROOT/'runtime/python/Lib/site-packages').as_posix()).replace('__MANHUA_PYTHON_EXE__',settings['python'])
        if updated!=text:doc.write_text(updated,encoding='utf-8')
    if url:
        from tts_settings import endpoint
        settings['tts_url']=endpoint(url)
        (PROJECT/'projects/000_system/runtime/settings.json').write_text(json.dumps(settings,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'.manhua-install-id').write_text(APP_ID,encoding='ascii')
    print('Cấu hình ứng dụng hoàn tất.')

def prepare_uninstall(purge=False):
    check_running()
    marker=ROOT/'.manhua-install-id'
    if not marker.is_file() or marker.read_text(encoding='ascii').strip()!=APP_ID:
        raise ValueError('Không xác nhận được đúng thư mục cài đặt, dừng gỡ.')
    from data_locations import detach_for_uninstall
    detach_for_uninstall(PROJECT)
    links={PROJECT/'tool':PROJECT/'projects/000_system/tool',PROJECT/'input/000_SKILLSETS':PROJECT/'000_SKILLSETS'}
    for link,target in links.items():
        if link.is_junction() or link.is_symlink():
            if link.resolve()!=target.resolve():raise ValueError('Liên kết đã đổi đích, dừng gỡ: '+str(link))
        elif link.exists():raise ValueError('Đường dẫn liên kết đã bị thay thế: '+str(link))
    data=[PROJECT/'input',PROJECT/'output',PROJECT/'projects']
    private=[ROOT/'runtime',ROOT/'assets',ROOT/'manhua-video-edit',PROJECT/'projects/000_system/tool/cache']
    # Validate every recursive target before changing anything, never follow links.
    for target in private+(data if purge else []):
        if not target.exists():continue
        resolved=target.resolve()
        if not resolved.is_relative_to(ROOT) or resolved==ROOT:raise ValueError('Đích nằm ngoài ứng dụng: '+str(target))
        if target.is_symlink() or target.is_junction():raise ValueError('Không gỡ qua liên kết: '+str(target))
        for current,dirs,files in os.walk(target,followlinks=False):
            for name in dirs[:]:
                path=Path(current)/name
                if path.is_junction() or path.is_symlink():
                    if path in links:dirs.remove(name)
                    else:raise ValueError('Có liên kết lạ, dừng để bảo vệ dữ liệu: '+str(path))
            for name in files:
                if (Path(current)/name).is_symlink():raise ValueError('Có liên kết tệp lạ, dừng gỡ.')
    for link in links:
        if link.is_junction():os.rmdir(link)
        elif link.is_symlink():link.unlink()
    if purge:
        from cache_cleanup import recycle
        for target in data:
            if target.exists():recycle(target,ROOT)
        print('Dữ liệu đã chuyển vào Thùng rác.')
    else:print('Giữ nguyên INPUT, OUTPUT, dự án, cấu hình và lịch sử.')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--check-running',action='store_true')
    parser.add_argument('--prepare-uninstall',action='store_true');parser.add_argument('--purge',action='store_true')
    parser.add_argument('--tts-url');parser.add_argument('--font-source')
    args=parser.parse_args()
    if args.check_running:check_running()
    elif args.prepare_uninstall:prepare_uninstall(args.purge)
    else:configure_install(args.tts_url,args.font_source)

if __name__=='__main__':
    try:main()
    except Exception as exc:
        print(str(exc),file=sys.stderr)
        raise SystemExit(20)
