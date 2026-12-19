"""Crop stitched sources one at a time, without allocating the full stitched page."""
from pathlib import Path
import os
from PIL import Image,ImageOps


def check_memory(pixels):
    try:
        import psutil
        available=psutil.virtual_memory().available
    except (ImportError,OSError):return
    needed=max(128*1024**2,pixels*12)
    if available<needed:raise MemoryError(f'Không đủ RAM để đọc ảnh: còn {available//1024**2} MB, cần khoảng {needed//1024**2} MB. Đóng bớt ứng dụng rồi chạy tiếp; giữ nguyên ZIP nguồn/tác vụ.')


def image_io_path(path):
    """Normalize before Win32 length checks; extended paths need no registry edit."""
    path=Path(path).resolve()
    value=str(path)
    if os.name=='nt' and len(value)>=260 and not value.startswith('\\\\?\\'):
        value='\\\\?\\UNC\\'+value[2:] if value.startswith('\\\\') else '\\\\?\\'+value
    return value


def source_crop(project,recipe,root=None):
    from storage import inside
    project=Path(project).resolve()
    sources=[inside(project/p,root) if root else (project/p).resolve() for p in recipe['sources']]
    if not sources:raise ValueError('Recipe has no source images')
    sizes=[]
    try:
        for path in sources:
            with Image.open(image_io_path(path)) as im:
                im.seek(0)  # Animated sources are authored as still panels from their first frame.
                w,h=im.size
                if im.getexif().get(274) in {5,6,7,8}:w,h=h,w
                sizes.append((w,h))
        x,y,w,h=map(int,recipe['crop'])
        if min(x,y)<0 or min(w,h)<=0 or x+w>max(a for a,b in sizes) or y+h>sum(b for a,b in sizes):raise ValueError('Crop outside source bounds')
        check_memory(w*h+max(a*b for a,b in sizes))
        canvas=Image.new('RGB',(w,h),'white');cursor=0
        try:
            for path,(sw,sh) in zip(sources,sizes):
                left,right=max(0,x),min(sw,x+w);top,bottom=max(cursor,y),min(cursor+sh,y+h)
                if right>left and bottom>top:
                    with Image.open(image_io_path(path)) as im,ImageOps.exif_transpose(im) as oriented:
                        with oriented.crop((left,top-cursor,right,bottom-cursor)) as part:
                            with part.convert('RGB') as rgb:canvas.paste(rgb,(left-x,top-y))
                cursor+=sh
            return canvas
        except BaseException:
            canvas.close();raise
    except FileNotFoundError as exc:
        raise FileNotFoundError(f'Thiếu ảnh nguồn đã giải nén: {path}; giữ nguyên ZIP chap và ZIP tác vụ, kiểm tra cache nguồn trước khi nhập lại') from exc
    except PermissionError as exc:
        raise PermissionError(f'Không có quyền đọc ảnh nguồn: {path}; giữ nguyên ZIP và kiểm tra quyền truy cập file') from exc
    except (OSError,RuntimeError,ValueError) as exc:
        if isinstance(exc,ValueError) and str(exc)=='Crop outside source bounds':raise
        raise RuntimeError(f'Lỗi giải mã ảnh nguồn {path}: {exc}; giữ nguyên ZIP, kiểm tra RAM/bộ giải mã') from exc
