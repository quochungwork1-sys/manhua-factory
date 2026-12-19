"""Publish a rendered video through Windows long-path-aware filesystem calls."""
import os
from pathlib import Path

def io_path(path):
    value=os.path.abspath(os.fspath(path))
    if os.name=='nt' and not value.startswith('\\\\?\\'):
        return '\\\\?\\UNC\\'+value[2:] if value.startswith('\\\\') else '\\\\?\\'+value
    return value

def publish(temporary,output):
    temporary=Path(temporary);output=Path(output)
    if not os.path.isfile(io_path(temporary)):
        raise FileNotFoundError('FFmpeg chưa tạo MP4 tạm: '+str(temporary))
    os.makedirs(io_path(output.parent),exist_ok=True)
    os.replace(io_path(temporary),io_path(output))
