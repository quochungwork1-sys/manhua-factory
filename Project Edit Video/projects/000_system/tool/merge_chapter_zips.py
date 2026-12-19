"""Join chapter images vertically using bounded TabPack-style groups."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import sys
import tempfile
import threading
import zipfile
from chapter_stitch import stitch_chapter

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.avif'}


def natural_key(value):
    return tuple((1, int(p)) if p.isdigit() else (0, p.casefold())
                 for p in re.split(r'(\d+)', str(value)))


def chapter_key(path):
    name = Path(path).stem
    match = re.search(r'(?:chap(?:ter)?|chương)\s*[_ -]*(\d+(?:[.,]\d+)?)', name, re.I)
    if match:
        return (0, float(match[1].replace(',', '.')), natural_key(name))
    return (1, 0, natural_key(name))


def default_output_name(paths):
    first = sorted((Path(p) for p in paths), key=chapter_key)[0]
    stem = re.sub(r'\s+gộp\s+(?=chap(?:ter)?\b|chương\b)', ' ', first.stem, flags=re.I)
    match = re.search(r'(?:chap(?:ter)?|chương)\s*[_ -]*\d+(?:[.,]\d+)?', stem, re.I)
    if match:
        stem = stem[:match.start()].rstrip() + ' gộp ' + stem[match.start():]
    else:
        stem += ' gộp'
    return stem + '.zip'


def merge_archives(paths, output, progress=lambda message: None):
    sources = sorted((Path(p).resolve() for p in paths), key=chapter_key)
    output = Path(output).resolve()
    if not sources:
        raise ValueError('Chưa chọn ZIP chap.')
    if len(set(sources)) != len(sources):
        raise ValueError('Danh sách có ZIP trùng nhau.')
    if output in sources or output.exists():
        raise ValueError('File đầu ra đã tồn tại. Hãy chọn tên mới.')
    plans = []
    for source in sources:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if any(Path(i.filename).name.casefold() in {'manifest.json', 'execute.json'} for i in entries):
                raise ValueError(f'{source.name}: đây là ZIP tác vụ, không phải ZIP chap.')
            images = sorted((i for i in entries if not i.is_dir()
                             and Path(i.filename).suffix.lower() in IMAGE_EXTS
                             and '__MACOSX' not in i.filename.split('/')
                             and not Path(i.filename).name.startswith('._')),
                            key=lambda i: natural_key(i.filename))
            if not images:
                raise ValueError(f'{source.name}: không có ảnh.')
            plans.append((source, images))
    total = sum(len(images) for _, images in plans)
    width = max(3, len(str(total)))
    handle, temp_name = tempfile.mkstemp(prefix='.merge-chapters-', suffix='.tmp', dir=output.parent)
    os.close(handle)
    hashes = []
    try:
        with tempfile.TemporaryDirectory(prefix='merge-chapters-') as staging:
            count = 0
            for chapter_index, (source, images) in enumerate(plans):
                progress(f'Đang giải nén và đổi tên: {source.name}')
                chapter_dir = Path(staging) / str(chapter_index)
                chapter_dir.mkdir()
                extracted = []
                with zipfile.ZipFile(source) as archive:
                    for image_index, entry in enumerate(images):
                        path = chapter_dir / f'{image_index:06d}{Path(entry.filename).suffix.lower()}'
                        with archive.open(entry) as reader, path.open('wb') as writer:
                            while chunk := reader.read(1024 * 1024):
                                writer.write(chunk)
                        extracted.append(path)
                progress(f'Đang ghép dọc: {source.name}')
                for path in stitch_chapter(extracted, chapter_dir, progress):
                    count += 1
                    name = f'{count:0{width}d}{path.suffix.lower()}'
                    digest = hashlib.sha256()
                    with path.open('rb') as reader, (Path(staging) / name).open('wb') as writer:
                        while chunk := reader.read(1024 * 1024):
                            digest.update(chunk)
                            writer.write(chunk)
                    hashes.append((name, digest.digest()))
            progress('Đang nén các ảnh đã đổi tên thành ZIP mới…')
            with zipfile.ZipFile(temp_name, 'w', compression=zipfile.ZIP_DEFLATED,
                                 compresslevel=6, allowZip64=True) as dest:
                for name, _ in hashes:
                    dest.write(Path(staging) / name, arcname=name)
        progress('Đang kiểm tra toàn bộ ảnh sau gộp…')
        with zipfile.ZipFile(temp_name) as archive:
            for name, expected in hashes:
                digest = hashlib.sha256()
                with archive.open(name) as reader:
                    while chunk := reader.read(1024 * 1024):
                        digest.update(chunk)
                if digest.digest() != expected:
                    raise ValueError(f'Ảnh kiểm tra không khớp: {name}')
        # Windows rename refuses to overwrite an existing destination.
        os.rename(temp_name, output)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return len(sources), count


def gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox
    root = tk.Tk()
    root.title('Gộp ZIP chap')
    root.geometry('760x500')
    icon = Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'merge_chapters.ico'
    if icon.exists():
        root.iconbitmap(str(icon))
    sources = []
    tk.Label(root, text='Ghép dọc tối đa 3 ảnh / 3.000 px trong từng chap → 001, 002…', pady=12).pack()
    separate = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text='Xuất ZIP riêng từng chap (bỏ tích để gom tất cả thành một ZIP)',
                   variable=separate).pack()
    listing = tk.Listbox(root)
    listing.pack(fill='both', expand=True, padx=12)
    status = tk.StringVar(value='Chọn các ZIP chap cần gộp. ZIP gốc được giữ nguyên.')
    tk.Label(root, textvariable=status, wraplength=730, pady=10).pack()

    def choose():
        chosen = filedialog.askopenfilenames(title='Chọn tất cả ZIP chap cần gộp', filetypes=[('ZIP chap', '*.zip')])
        if chosen:
            sources[:] = sorted(chosen, key=chapter_key)
            listing.delete(0, 'end')
            for source in sources:
                listing.insert('end', Path(source).name)
            status.set(f'{len(sources)} chap — thứ tự gộp như danh sách trên.')

    def start():
        if not sources:
            messagebox.showerror('Chưa có chap', 'Hãy chọn ZIP chap trước.')
            return
        per_chapter = separate.get()
        if per_chapter:
            target = filedialog.askdirectory(title='Chọn thư mục lưu ZIP mới cho từng chap')
        else:
            target = filedialog.asksaveasfilename(title='Lưu ZIP chap đã gộp', defaultextension='.zip',
                                            initialdir=str(Path(sources[0]).parent),
                                            initialfile=default_output_name(sources), filetypes=[('ZIP', '*.zip')])
        if not target:
            return
        choose_button.config(state='disabled')
        merge_button.config(state='disabled')

        def done(result=None, error=None):
            choose_button.config(state='normal')
            merge_button.config(state='normal')
            if error:
                status.set('Gộp thất bại; ZIP gốc được giữ nguyên.')
                messagebox.showerror('Không gộp được', error)
            else:
                status.set(f'Đã gộp {result[0]} chap / {result[1]} ảnh: {target}')
                messagebox.showinfo('Đã xong', status.get())

        def work():
            try:
                notify = lambda msg: root.after(0, status.set, msg)
                if per_chapter:
                    jobs = [(source, Path(target) / default_output_name([source])) for source in sources]
                    outputs = [output.resolve() for _, output in jobs]
                    if len(set(outputs)) != len(outputs) or any(output.exists() for output in outputs):
                        raise ValueError('Tên ZIP đầu ra trùng nhau hoặc đã tồn tại. Chọn thư mục khác.')
                    result = (0, 0)
                    for source, output in jobs:
                        current = merge_archives([source], output, notify)
                        result = (result[0] + current[0], result[1] + current[1])
                else:
                    result = merge_archives(list(sources), target, notify)
                root.after(0, lambda: done(result=result))
            except Exception as exc:
                error = str(exc)
                root.after(0, lambda: done(error=error))
        threading.Thread(target=work, daemon=True).start()

    controls = tk.Frame(root, pady=12)
    controls.pack()
    choose_button = tk.Button(controls, text='CHỌN CÁC ZIP CHAP', command=choose, padx=20)
    choose_button.pack(side='left', padx=8)
    merge_button = tk.Button(controls, text='GHÉP ẢNH VÀ XUẤT ZIP', command=start, padx=20)
    merge_button.pack(side='left', padx=8)
    root.mainloop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', nargs='*')
    parser.add_argument('-o', '--output')
    parser.add_argument('--smoke-report', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.smoke_report:
        import json
        import tkinter as tk
        from PIL import Image
        root = tk.Tk()
        root.withdraw()
        root.iconbitmap(str(Path(getattr(sys, '_MEIPASS', Path(__file__).parent)) / 'merge_chapters.ico'))
        root.update()
        root.destroy()
        sizes = []
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for fmt, ext in [('PNG', 'png'), ('JPEG', 'jpg'), ('WEBP', 'webp')]:
                source = folder / f'chap-{fmt}.zip'
                with zipfile.ZipFile(source, 'w') as archive:
                    for i in range(3):
                        path = folder / f'{i}.{ext}'
                        with Image.new('RGB', (20, 900), 'red') as image:
                            image.save(path)
                        archive.write(path, f'{i}.{ext}')
                output = folder / f'out-{fmt}.zip'
                assert merge_archives([source], output) == (1, 1)
                with zipfile.ZipFile(output) as archive:
                    with archive.open(archive.namelist()[0]) as stream, Image.open(stream) as image:
                        image.load()
                        assert image.size == (20, 2700)
                        sizes.append([fmt, list(image.size)])
        Path(args.smoke_report).write_text(json.dumps({'ok': True, 'formats': sizes}), encoding='utf-8')
    elif args.inputs:
        if not args.output:
            parser.error('Cần -o đường_dẫn.zip')
        print(merge_archives(args.inputs, args.output, print))
    else:
        gui()
