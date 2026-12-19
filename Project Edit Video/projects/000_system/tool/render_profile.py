"""Freeze render defaults at registration instead of adopting later global changes."""
import copy
from pathlib import Path
from storage import read,write

def pin(project,settings,contract=None):
    path=Path(project)/'render-profile.json'
    saved=read(path,None)
    if saved is not None:return copy.deepcopy(saved)
    # A pre-snapshot task may already have its original materialized profile.
    profile=read(Path(project)/'profile.json',None)
    if profile is None:profile=read(Path(settings['skill_root'])/'profiles/default.json')
    profile['foreground_fit']='full_frame' if contract=='portrait_full_frame_v1' else 'framed'
    write(path,profile)
    return copy.deepcopy(profile)

def load(project,settings,job=None):
    return pin(project,settings,contract=(job or {}).get('editorial',{}).get('camera_contract'))
