"""Build the portable GUI including Tcl/Tk, no console window."""
from pathlib import Path
import sys
import os
import tkinter
import _tkinter

tool = Path(__file__).resolve().parent
sys.path.insert(0, str(tool / 'cache/build_lib'))
from PyInstaller.__main__ import run

base = Path(_tkinter.__file__).parent
tcl = Path(tkinter.__file__).parents[2] / 'tcl'
hook = tool / 'cache/merge_tk_runtime.py'
hook.write_text("import os,sys\nos.environ['TCL_LIBRARY']=os.path.join(sys._MEIPASS,'_tcl_data')\nos.environ['TK_LIBRARY']=os.path.join(sys._MEIPASS,'_tk_data')\n", encoding='utf-8')
run(['--noconfirm', '--clean', '--onefile',
     '--console' if os.environ.get('MERGE_CONSOLE_BUILD') else '--windowed', '--name', 'Gop ZIP chap',
     '--distpath', str(tool/'cache/merge-debug') if os.environ.get('MERGE_CONSOLE_BUILD') else str(tool.parents[2]), '--workpath', str(tool/'cache/merge-build'),
     '--specpath', str(tool/'cache'), '--paths', str(Path(tkinter.__file__).parents[1]),
     '--paths', str(Path(sys.prefix)/'Lib/site-packages'),
     '--hidden-import', 'PIL.Image', '--hidden-import', 'PIL.JpegImagePlugin',
     '--hidden-import', 'PIL.PngImagePlugin', '--hidden-import', 'PIL.WebPImagePlugin',
     '--hidden-import', 'tkinter', '--hidden-import', '_tkinter',
     '--runtime-hook', str(hook), '--icon', str(tool/'merge_chapters.ico'),
     '--add-data', f'{tool/"merge_chapters.ico"};.',
     '--add-data', f'{Path(tkinter.__file__).parent};tkinter',
     '--add-data', f'{tcl/"tcl8.6"};_tcl_data',
     '--add-data', f'{tcl/"tk8.6"};_tk_data',
     '--add-data', f'{tcl/"tcl8"};tcl8',
     '--add-binary', f'{Path(_tkinter.__file__)};.',
     '--add-binary', f'{base/"tcl86t.dll"};.',
     '--add-binary', f'{base/"tk86t.dll"};.', str(tool/'merge_chapter_zips.py')])
