"""Single installed entry point shared by EXE, shortcuts and updater."""
import json,os,runpy,sys,traceback,uuid
from pathlib import Path

TOOL=Path(__file__).resolve().parent
PROJECT=TOOL.parents[2]
ROOT=PROJECT.parent

def configure():
    runtime=ROOT/'runtime/python'
    for name in ('python.exe','pythonw.exe','python312.dll','vcruntime140.dll'):
        if not (runtime/name).is_file():
            raise RuntimeError('Thiếu runtime ứng dụng: '+str(runtime/name)+'. Hãy chạy lại bộ cài đầy đủ.')
    os.environ.pop('PYTHONHOME',None);os.environ.pop('PYTHONPATH',None)
    os.environ['PATH']=str(ROOT/'runtime/bin')+os.pathsep+str(runtime)+os.pathsep+os.environ.get('PATH','')
    os.environ['PYTHONUTF8']='1';os.environ['PYTHONNOUSERSITE']='1'
    os.environ['TCL_LIBRARY']=str(runtime/'tcl/tcl8.6')
    os.environ['TK_LIBRARY']=str(runtime/'tcl/tk8.6')
    os.environ.pop('CODEX_FONT_DIR',None)
    sys.path.insert(0,str(TOOL))
    from storage import read,write
    path=PROJECT/'projects/000_system/runtime/settings.json'
    settings=read(path,{})
    settings.update(python=str(runtime/'python.exe'),skill_root=str(ROOT/'manhua-video-edit'),
                    model_dir=str(TOOL/'cache/models'))
    settings['platform_logos']={name:str(ROOT/'assets/logos'/filename) for name,filename in {
        'Manhuavn':'logokienc-fix.png','Woacomic':'LogoW.png','Xalosach':'logo32.png'}.items()}
    if settings!=read(path,{}):write(path,settings)
    from data_locations import install_uninstall_hook
    install_uninstall_hook(PROJECT)
    return settings

def main():
    try:
        configure()
        os.chdir(PROJECT)
        application=TOOL/'app.py'
        sys.argv=[str(application),*sys.argv[1:]]
        runpy.run_path(str(application),run_name='__main__')
    except Exception as exc:
        log=TOOL/'cache/startup-error.log';log.parent.mkdir(parents=True,exist_ok=True)
        log.write_text(traceback.format_exc(),encoding='utf-8')
        if not any(x in sys.argv for x in ('--runtime-check','--smoke')):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None,str(exc)+'\n\nLog: '+str(log),'Manhua Factory — lỗi khởi động',0x10)
        raise

if __name__=='__main__':main()
