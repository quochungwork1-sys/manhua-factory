"""Locate the factory independently of the system/tool storage location."""
import sys
from pathlib import Path

def workspace_root(start=None):
    # Frozen modules live in PyInstaller's temporary extraction directory.
    # Even an explicit module __file__ must resolve from the installed EXE.
    starts=[sys.executable,start] if getattr(sys,'frozen',False) else [start or __file__]
    for anchor in starts:
        if anchor is None:continue
        p=Path(anchor).resolve()
        if p.is_file():p=p.parent
        for candidate in [p,*p.parents]:
            if (candidate/'projects/000_system/runtime/data-locations.json').is_file():
                from data_locations import recover
                recover(candidate)
            if (candidate/'input').is_dir() and ((candidate/'projects').exists() or (candidate/'settings.json').exists()):return candidate
    raise RuntimeError('Không tìm thấy workspace có INPUT/projects')
