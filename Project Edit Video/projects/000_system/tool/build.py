"""Build the one-button UI, explicitly carrying Tcl/Tk for this Windows install."""
from pathlib import Path
import os,sys,runpy
TOOL=Path(__file__).resolve().parent
sys.path.insert(0,str(TOOL/'cache/build_lib'))
import tkinter,_tkinter
runpy.run_path(str(TOOL/'design_assets.py'))
from PyInstaller.__main__ import run
base=Path(_tkinter.__file__).parent
tcl=Path(tkinter.__file__).parents[2]/'tcl'
hook=TOOL/'cache/tk_runtime.py'
hook.write_text("import os,sys,runpy\nos.environ['TCL_LIBRARY']=os.path.join(sys._MEIPASS,'_tcl_data')\nos.environ['TK_LIBRARY']=os.path.join(sys._MEIPASS,'_tk_data')\n",encoding='utf-8')
args=['--noconfirm','--clean','--onefile','--windowed','--name','ManhuaFactory','--distpath',os.environ.get('MANHUA_BUILD_DIST',str(TOOL)),'--workpath',str(TOOL/'cache/build'),'--specpath',str(TOOL/'cache'),'--paths',str(TOOL),'--paths',str(Path(tkinter.__file__).parents[1]),'--hidden-import','_tkinter','--hidden-import','tkinter','--runtime-hook',str(hook),'--add-data',f'{Path(tkinter.__file__).parent};tkinter','--add-data',f'{tcl/"tcl8.6"};_tcl_data','--add-data',f'{tcl/"tk8.6"};_tk_data','--add-data',f'{tcl/"tcl8"};tcl8','--add-binary',f'{Path(_tkinter.__file__)};.','--add-binary',f'{base/"tcl86t.dll"};.','--add-binary',f'{base/"tk86t.dll"};.','--icon',str(TOOL/'icon.ico'),'--runtime-tmpdir',str(TOOL/'cache/_bundle'),str(TOOL/'app.py')]
args[0:0]=['--add-data',f'{TOOL/"assets"};assets']
if os.environ.get("MANHUA_PORTABLE_BUILD")=="1":
    index=args.index("--runtime-tmpdir")
    del args[index:index+2]
if os.environ.get("MANHUA_CONSOLE_BUILD")=="1":
    args[args.index("--windowed")]="--console"
run(args)
