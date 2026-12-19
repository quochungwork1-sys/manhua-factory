"""Bounded vertical joining of consecutive chapter images."""
from pathlib import Path
from PIL import Image


def image_info(path):
    try:
        with Image.open(path) as image:
            w, h = image.size
            if (image.format not in {'JPEG', 'PNG', 'WEBP'}
                    or getattr(image, 'is_animated', False)
                    or image.getexif().get(274, 1) != 1
                    or not (0 < w <= 8192 and 0 < h <= 1500)
                    or w * h > 16_000_000):
                return None
            return w, h, image.format
    except Exception:
        return None


def can_append(group, info):
    if not info or not group or len(group) >= 3:
        return False
    first = group[0][1]
    height = sum(item[1][1] for item in group) + info[1]
    return (info[0] == first[0] and info[2] == first[2]
            and height <= 3000 and info[0] * height <= 16_000_000)


def join_group(group, target):
    """Only publish a fully encoded, decoded and size-checked result."""
    width = group[0][1][0]
    height = sum(info[1] for _, info in group)
    fmt = group[0][1][2]
    mode = 'RGB' if fmt == 'JPEG' else 'RGBA'
    try:
        with Image.new(mode, (width, height)) as canvas:
            y = 0
            for path, info in group:
                with Image.open(path) as image:
                    image.load()
                    with image.convert(mode) as converted:
                        canvas.paste(converted, (0, y))
                y += info[1]
            options = {'quality': 98} if fmt in {'JPEG', 'WEBP'} else {}
            canvas.save(target, format=fmt, **options)
        with Image.open(target) as check:
            check.load()
            if check.size != (width, height) or check.format != fmt:
                raise ValueError('Joined image verification failed')
    except Exception:
        target.unlink(missing_ok=True)
        raise


def stitch_chapter(paths, workdir, progress=lambda message: None):
    """Greedy groups, at most three. Failure returns every original in order."""
    results = []
    group = []

    def flush():
        if not group:
            return
        if len(group) == 1:
            results.append(group[0][0])
        else:
            ext = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}[group[0][1][2]]
            target = Path(workdir) / f'joined-{len(results):06d}{ext}'
            try:
                join_group(group, target)
                results.append(target)
            except Exception as exc:
                progress(f'Không ghép được nhóm ảnh, giữ đủ ảnh gốc: {exc}')
                results.extend(path for path, _ in group)
        group.clear()

    for path in paths:
        info = image_info(path)
        if not info:
            flush()
            results.append(path)
        else:
            if group and not can_append(group, info):
                flush()
            group.append((path, info))
    flush()
    return results
