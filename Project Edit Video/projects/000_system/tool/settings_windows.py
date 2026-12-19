"""Batch-themed settings, TTS connection and local error-log windows."""
import json,os,queue,shutil,subprocess,sys,threading,time,urllib.request,urllib.error,zipfile
from pathlib import Path
from urllib.parse import urlsplit
import tkinter as tk
from tkinter import filedialog
from storage import read,update
from app_version import VERSION

BG='#0b0f1d';HEADER='#11182b';FG='#d5efff';BUTTON='#17243b';CYAN='#75d7f3'

def label(parent,text,**kwargs):
    item=tk.Label(parent,text=text,bg=BG,fg=FG,font=('Consolas',10),**kwargs);item.pack(anchor='w',pady=5);return item

def button(parent,text,command):
    item=tk.Button(parent,text=text,command=command,bg=BUTTON,fg=FG,activebackground='#25445d',activeforeground='#ecf9ff',font=('Consolas',10,'bold'),relief='flat',padx=10,pady=6,cursor='hand2');item.pack(side='left',padx=(0,8),pady=8);return item

def window(app,key,title,width=560,height=330):
    from window_chrome import center,draggable
    existing=getattr(app,key,None)
    if existing and existing.winfo_exists():
        existing.deiconify()
        if not bool(existing.attributes('-fullscreen')):center(existing,existing.winfo_width(),existing.winfo_height(),app.root)
        existing.lift();return None,None
    top=tk.Toplevel(app.root);setattr(app,key,top);top.overrideredirect(True);top.attributes('-topmost',True);top.configure(bg=BG)
    center(top,width,height,app.root)
    frame=tk.Frame(top,bg=BG,highlightbackground='#355b75',highlightthickness=1);frame.pack(fill='both',expand=True)
    from ui_skin import apply,decorate
    apply(top);decorate(top,frame)
    header=tk.Frame(frame,bg=HEADER);header.pack(fill='x')
    title_label=tk.Label(header,text=title,bg=HEADER,fg=FG,font=('Consolas',12,'bold'),padx=12,pady=10,cursor='fleur');title_label.pack(side='left',expand=True,fill='x')
    tk.Button(header,text='×',command=top.destroy,bg=HEADER,fg=FG,font=('Consolas',12,'bold'),relief='flat',width=3).pack(side='right')
    draggable(top,header,title_label)
    tk.Frame(frame,height=2,bg=CYAN).pack(fill='x',padx=12,pady=(0,8))
    body=tk.Frame(frame,bg=BG);body.pack(fill='both',expand=True,padx=14,pady=(0,12));top.bind('<Escape>',lambda event:top.destroy())
    return top,body

def background(top,operation,done):
    result=queue.Queue()
    def run():
        try:result.put((True,operation()))
        except Exception as exc:result.put((False,str(exc)))
    threading.Thread(target=run,daemon=True).start()
    def poll():
        if not top.winfo_exists():return
        try:success,value=result.get_nowait()
        except queue.Empty:top.after(100,poll);return
        done(success,value)
    top.after(100,poll)

def show_settings(app):
    top,body=window(app,'settings_window','CÀI ĐẶT  //  MANHUA FACTORY',width=820,height=510)
    if top is None:return
    from software_update import latest,download
    label(body,'Phiên bản hiện tại: '+VERSION)
    message=label(body,'Kiểm tra bản phát hành mới trên GitHub.',wraplength=510,justify='left')
    notes=tk.Text(body,height=4,bg=HEADER,fg=FG,insertbackground=FG,font=('Consolas',9),relief='flat',wrap='word');notes.pack(fill='x',pady=5);notes.configure(state='disabled')
    row=tk.Frame(body,bg=BG);row.pack(fill='x');release={}
    def checked(success,value):
        check.configure(state='normal')
        if not success:message.configure(text='Không kiểm tra được: '+value);return
        release.clear();release.update(value)
        message.configure(text=('Có bản mới: ' if value['newer'] else 'Đang dùng bản mới nhất: ')+value['version'])
        notes.configure(state='normal');notes.delete('1.0','end');notes.insert('1.0',value['notes']);notes.configure(state='disabled')
        install.configure(state='normal' if value['newer'] else 'disabled')
    def check_now():
        check.configure(state='disabled');install.configure(state='disabled');message.configure(text='Đang kiểm tra…')
        background(top,latest,checked)
    def install_now():
        if app.alive() or app.deleting or app.scan_in_progress:
            message.configure(text='Dừng worker và chờ quét/dọn hoàn tất trước khi cập nhật.');return
        install.configure(state='disabled');check.configure(state='disabled');message.configure(text='Đang tải và kiểm tra gói cập nhật…')
        folder=Path(app_settings_root(app))/'tool/cache/updates'/str(time.time_ns())
        def downloaded(success,value):
            if not success:message.configure(text='Cập nhật chưa hoàn tất: '+value);check.configure(state='normal');return
            if app.alive() or app.deleting or app.scan_in_progress:
                message.configure(text='Tool đang bận. Dừng xử lý rồi kiểm tra cập nhật lại.');check.configure(state='normal');return
            try:
                import psutil
                root=Path(app_settings_root(app));helper=folder/'update_runner.py'
                shutil.copy2(root/'projects/000_system/tool/update_runner.py',helper)
                settings=read(root/'settings.json',{});python=settings['python']
                command=[python,str(helper),'--root',str(root.parent),'--package',str(value),'--pid',str(os.getpid()),'--created',str(psutil.Process().create_time())]
                app.close(after_close=lambda:subprocess.Popen(command,cwd=root,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)))
            except Exception as exc:message.configure(text=str(exc));check.configure(state='normal')
        background(top,lambda:download(release,folder),downloaded)
    check=button(row,'KIỂM TRA CẬP NHẬT',check_now)
    install=button(row,'CẬP NHẬT VÀ MỞ LẠI',install_now);install.configure(state='disabled')
    def update_process():
        if app.alive() or app.deleting or app.scan_in_progress:
            message.configure(text='Tạm dừng worker và chờ quét/dọn hoàn tất trước khi cập nhật quy trình.');return
        process_button.configure(state='disabled');message.configure(text='Đang kiểm tra và tải quy trình…')
        from process_update import latest_bundle,install as install_process
        def downloaded_process(ok,value):
            if not ok:process_button.configure(state='normal');message.configure(text=str(value));return
            if app.alive() or app.deleting or app.scan_in_progress:
                process_button.configure(state='normal');message.configure(text='Tool đang bận; chưa thay quy trình.');return
            try:
                from video_library import idle_worker
                with idle_worker(app_settings_root(app)):result=install_process(app_settings_root(app),value)
                message.configure(text='Quy trình '+result['version']+(' đã là bản mới nhất.' if result['unchanged'] else ' đã cập nhật. Bản cũ nằm trong 000_SKILLSETS/BACKUPS.'))
            except Exception as exc:message.configure(text=str(exc))
            process_button.configure(state='normal')
        background(top,latest_bundle,downloaded_process)
    process_button=button(row,'CẬP NHẬT QUY TRÌNH',update_process)
    tk.Frame(body,height=1,bg='#293e57').pack(fill='x',pady=10)
    links=tk.Frame(body,bg=BG);links.pack(fill='x')
    button(links,'KẾT NỐI TTS',lambda:show_tts(app));button(links,'LOG LỖI',lambda:show_logs(app))
    button(links,'INPUT / OUTPUT',lambda:show_locations(app))

def app_settings_root(app):
    from workspace import workspace_root
    return workspace_root()

def tts_connection(value):
    from tts_settings import endpoint
    url=endpoint(value);parts=urlsplit(url)
    probe=f'{parts.scheme}://{parts.netloc}/openapi.json'
    try:
        with urllib.request.urlopen(probe,timeout=8) as response:data=json.load(response)
        ready='/api2/convert-tts' in data.get('paths',{})
        if ready:return {'url':url,'ready':True,'message':'Kết nối được TTS, có API convert-tts. Chưa gọi gen audio.'}
    except urllib.error.HTTPError as exc:
        if exc.code not in (404,405):raise
    # ChumTTS has no OpenAPI document. A GET without input_text cannot create
    # audio; its explicit validation response identifies the actual TTS API.
    try:
        with urllib.request.urlopen(url,timeout=8) as response:
            data=json.loads(response.read(65536));status=response.status;allow=response.headers.get('Allow','')
    except urllib.error.HTTPError as exc:
        status=exc.code;allow=exc.headers.get('Allow','')
        try:data=json.loads(exc.read(65536))
        except (ValueError,UnicodeError):data={}
    error=data.get('error','') if isinstance(data,dict) else ''
    ready=(status==400 and error=='input_text is required') or (status==405 and 'POST' in {v.strip().upper() for v in allow.split(',')})
    return {'url':url,'ready':ready,'message':'Kết nối được API TTS. Chưa gọi gen audio.' if ready else 'API TTS phản hồi HTTP '+str(status)+'. Chưa xác nhận kết nối; chưa gọi gen audio.'}

def probe_tts(value):return tts_connection(value)['message']

def show_tts(app,notice=None):
    top,body=window(app,'tts_window','KẾT NỐI TTS  //  MANHUA FACTORY',height=285)
    if top is None:return
    from tts_settings import endpoint,DEFAULT_URL
    root=app_settings_root(app);label(body,'Địa chỉ TTS')
    value=tk.StringVar(value=read(root/'settings.json',{}).get('tts_url',DEFAULT_URL))
    entry=tk.Entry(body,textvariable=value,bg=HEADER,fg=FG,insertbackground=FG,font=('Consolas',11),relief='flat');entry.pack(fill='x',ipady=8,pady=5)
    message=label(body,notice or 'Ví dụ: http://IP:8002/api2/convert-tts',wraplength=510,justify='left')
    row=tk.Frame(body,bg=BG);row.pack(fill='x')
    busy={'active':False}
    def save():
        if busy['active']:return
        if app.alive():message.configure(text='Dừng worker trước khi đổi địa chỉ TTS.');return
        try:
            url=endpoint(value.get());update(root/'settings.json',{},lambda settings:settings.update(tts_url=url));value.set(url);probe(close_on_success=True)
        except Exception as exc:message.configure(text=str(exc))
    def probe(close_on_success=False):
        if busy['active']:return
        busy['active']=True;test.configure(state='disabled');save_button.configure(state='disabled');entry.configure(state='disabled');message.configure(text='Đang kiểm tra kết nối…')
        def done(ok,result):
            busy['active']=False;test.configure(state='normal');save_button.configure(state='normal');entry.configure(state='normal');message.configure(text=result['message'] if ok else 'Không kết nối được: '+result)
            if ok and result['ready']:
                from tts_onboarding import remember_verified
                remember_verified(root,result['url'])
                if close_on_success:top.destroy()
        text=value.get();background(top,lambda:tts_connection(text),done)
    save_button=button(row,'LƯU ĐỊA CHỈ',save);test=button(row,'KIỂM TRA KẾT NỐI',probe)

def log_files(root):
    root=Path(root);cache=root/'tool/cache'
    candidates=[root/'input/000_system/execution-log.jsonl',cache/'run_state.json',cache/'ui-error.log',cache/'startup-error.log',cache/'task-scan.json',root/'input/000_system/task-scan.json']
    jobs=cache/'jobs'
    if jobs.exists():candidates+=sorted(jobs.glob('*/execution.log'),key=lambda p:p.stat().st_mtime,reverse=True)[:20]
    candidates+=list(cache.glob('updates/*/result.json'))[-10:]
    return [p for p in candidates if p.is_file()]

def tail(path,limit=1024*1024):
    with path.open('rb') as stream:stream.seek(max(0,path.stat().st_size-limit));return stream.read()

def show_logs(app):
    top,body=window(app,'logs_window','LOG LỖI  //  MANHUA FACTORY',width=760,height=490)
    if top is None:return
    root=app_settings_root(app);message=label(body,'Log được lưu trên máy này. Xuất ZIP để gửi khi cần.')
    text=tk.Text(body,bg=HEADER,fg=FG,insertbackground=FG,font=('Consolas',9),relief='flat',wrap='word');text.pack(fill='both',expand=True)
    def refresh():
        text.configure(state='normal');text.delete('1.0','end')
        for path in log_files(root):
            text.insert('end','\n=== '+str(path.relative_to(root))+' ===\n'+tail(path,40000).decode('utf-8',errors='replace'))
        text.configure(state='disabled');text.see('end')
    def export():
        destination=filedialog.asksaveasfilename(parent=top,title='Xuất log lỗi',defaultextension='.zip',initialfile='ManhuaFactory-Logs-'+time.strftime('%Y%m%d-%H%M%S')+'.zip',filetypes=[('ZIP','*.zip')])
        if not destination:return
        try:
            with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('version.txt',VERSION)
                for path in log_files(root):archive.writestr(str(path.relative_to(root)).replace('\\','/'),tail(path))
            message.configure(text='Đã xuất: '+destination)
        except Exception as exc:message.configure(text=str(exc))
    row=tk.Frame(body,bg=BG);row.pack(fill='x')
    button(row,'LÀM MỚI LOG',refresh);button(row,'MỞ THƯ MỤC LOG',lambda:os.startfile(root/'input/000_system'));button(row,'XUẤT LOG',export);refresh()


def show_locations(app):
    top,body=window(app,'locations_window','THƯ MỤC  //  INPUT & OUTPUT',width=820,height=365)
    if top is None:return
    from data_locations import move
    root=Path(app_settings_root(app));busy={'active':False};controls=[]
    message=label(body,'Đổi khi tool đã dừng. Chọn thư mục trống trên ổ đĩa cục bộ. Dữ liệu được xác minh trước khi dùng thư mục mới.',wraplength=770,justify='left')
    values={}
    def choose(kind):
        if busy['active'] or app.alive() or app.deleting or app.scan_in_progress:
            message.configure(text='Dừng worker và chờ quét/dọn hoàn tất trước khi đổi thư mục.');return
        dest=filedialog.askdirectory(parent=top,title='Chọn thư mục '+kind.upper()+' mới')
        if not dest:return
        from tkinter import messagebox
        if not messagebox.askyesno('ĐỔI '+kind.upper(),'Chuyển dữ liệu hiện tại sang:\n'+dest+'\n\nChỉ nhận thư mục trống. Shortcut đang có sẽ được cập nhật.',parent=top):return
        busy['active']=True;app.scan_in_progress=True;app.data_move_active=True
        for c in controls:c.configure(state='disabled')
        message.configure(text='Đang kiểm tra và chuyển dữ liệu. Giữ cửa sổ này mở…')
        progress=queue.Queue()
        def poll_progress():
            if not top.winfo_exists():return
            latest=None
            while not progress.empty():latest=progress.get_nowait()
            if latest:message.configure(text=latest)
            if busy['active']:top.after(150,poll_progress)
        poll_progress()
        def done(ok,result):
            busy['active']=False;app.scan_in_progress=False;app.data_move_active=False
            for c in controls:c.configure(state='normal')
            if not ok:message.configure(text='Chưa đổi được: '+str(result));return
            values[kind].configure(text=result['target'])
            message.configure(text='Đã đổi '+kind.upper()+'. '+(' • '.join(result['shortcut_warnings']) or 'Đã kiểm tra shortcut hiện có. Bản cũ: '+result.get('backup',result['target'])))
        background(top,lambda:move(root,kind,dest,progress.put),done)
    for kind in ('input','output'):
        frame=tk.Frame(body,bg=BG);frame.pack(fill='x',pady=7)
        label(frame,kind.upper());values[kind]=label(frame,str((root/kind).resolve()),wraplength=740,justify='left')
        row=tk.Frame(frame,bg=BG);row.pack(fill='x');controls.append(button(row,'ĐỔI THƯ MỤC',lambda k=kind:choose(k)))
    def close():
        if busy['active']:message.configure(text='Đang chuyển dữ liệu, chờ hoàn tất trước khi đóng.');return
        top.destroy()
    top.protocol('WM_DELETE_WINDOW',close);top.bind('<Escape>',lambda event:close())
    # The shared chrome's close button must obey the migration lock too.
    def protect(widget):
        for child in widget.winfo_children():
            if isinstance(child,tk.Button) and child.cget('text')=='×':child.configure(command=close)
            protect(child)
    protect(top)
