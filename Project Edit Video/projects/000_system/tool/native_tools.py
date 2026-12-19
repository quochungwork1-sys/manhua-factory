"""Resolve installed media binaries independently of launcher and machine PATH."""
import os,shutil
from pathlib import Path

def environment(project,inherited=None):
    project=Path(project).resolve();owner=project.parent
    result=dict(os.environ if inherited is None else inherited)
    folder=owner/'runtime/bin'
    installed=(owner/'runtime/python/python.exe').is_file() or (owner/'.manhua-install-id').is_file()
    if installed or folder.is_dir():
        missing=[folder/(name+'.exe') for name in ('ffmpeg','ffprobe') if not (folder/(name+'.exe')).is_file()]
        if missing:
            raise FileNotFoundError('Thiếu công cụ đi kèm bộ cài: '+', '.join(str(p) for p in missing)+'. Cài lại bộ cài đầy đủ; giữ INPUT, OUTPUT và checkpoint.')
        # Child Python scripts inherit this PATH even when the GUI was opened
        # directly, from an old shortcut, or relaunched by an old updater.
        old=result.get('PATH',result.get('Path',''))
        result.pop('Path',None)
        result['PATH']=str(folder)+os.pathsep+str(owner/'runtime/python')+(os.pathsep+old if old else '')
    return result
