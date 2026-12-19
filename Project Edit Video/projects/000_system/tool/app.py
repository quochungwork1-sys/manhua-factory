"""One-button local render queue. No model calls or agent tokens."""
import ctypes,hashlib,math,os,subprocess,sys,time,traceback,uuid,threading
from pathlib import Path
import tkinter as tk
if '--smoke' in sys.argv:
    import faulthandler
    trace_folder=Path(sys.executable).parent/'cache' if getattr(sys,'frozen',False) else Path(__file__).parent/'cache'
    trace_folder.mkdir(parents=True,exist_ok=True)
    startup_trace=(trace_folder/'startup-stack.log').open('w',encoding='utf-8')
    faulthandler.dump_traceback_later(15,file=startup_trace)
from PIL import Image,ImageDraw,ImageFont,ImageTk
from storage import read,write
from ui_status import status_line,progress_state,visual_state,video_progress,ready_jobs,exported_count,render_eta_seconds,tts_offline,video_step_counter,render_progress_stats
import video_library
from workspace import workspace_root
from task_batch import discover,current_queue,refresh_queue,unfinished,session_discovery,session_queue,session_listing,scan_blocking_errors
from batch_session import save_policy,read_policy,pending_from_state,group_new_ids,missing_sources,is_interrupted,selected_sources

ROOT=workspace_root(Path(sys.executable) if getattr(sys,'frozen',False) else __file__)
TOOL=ROOT/'tool';CACHE=TOOL/'cache';CACHE.mkdir(exist_ok=True)
sys.path.insert(0,str(CACHE/'build_lib'))
import psutil
mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\ManhuaFactory-'+hashlib.sha256(str(ROOT).encode()).hexdigest()[:16])
if ctypes.windll.kernel32.GetLastError()==183:raise SystemExit

BATCH_MIN_WIDTH=620
BATCH_MIN_HEIGHT=340
BATCH_DEFAULT_WIDTH=760
BATCH_DEFAULT_HEIGHT=550

# All coordinates in animate() and the hit map remain in the original 338x208
# design space.  Compact mode changes the *real native window* and the Canvas
# viewport instead of merely hiding widgets inside an invisible 338x208 box.
MAIN_EXPANDED_VIEW=(0,0,338,208)  # left, top, width, height
MAIN_COMPACT_VIEW=(134,4,180,180)
MAIN_VIEWPORT_VERSION=2


def screen_clamp(x,y,width,height,screen_width,screen_height):
    """Keep an unframed Tk window on screen; Tk's negative geometry means right/bottom offsets."""
    return (max(0,min(int(x),max(0,int(screen_width)-int(width)))),
            max(0,min(int(y),max(0,int(screen_height)-int(height)))))


def batch_view_queue(session,execution,state,worker_active,idle_task_ids=None):
    """Show this render session, not a completed batch kept in execution.json.

    When idle, a *completed fresh scan* (task_batch.unfinished) is the authority
    for which tasks still need work.  The old execution and run-state checkpoints
    are retained on disk for safe resume, but cannot create UI jobs by themselves.
    During rendering, the worker's active_task_ids is the authority instead.
    """
    session_jobs=list(session.get('jobs',[]))
    live_jobs=list(execution.get('jobs',[]))
    active=set(state.get('active_task_ids') or [])
    if worker_active:
        # Worker may still be importing the next batch. Show 0/0 rather than
        # borrowing a prior batch's counters while active_task_ids is empty.
        allowed=active or ({state['current_job']} if state.get('current_job') else set())
    elif idle_task_ids is not None:
        # Never resurrect finished tasks from a stale execution.json. An empty
        # validated scan means exactly zero visible videos, without any writes.
        allowed=set(idle_task_ids)
    elif live_jobs:
        allowed={j['id'] for j in live_jobs if j.get('id') and not j.get('deleted')}
    elif active and state.get('status') in ('completed','paused','needs_attention','needs_choice'):
        allowed=active
    else:
        return session

    seen=set()
    selected=[]
    live_index={j['id']:j for j in live_jobs if j.get('id')}
    # The execution file wins over an old session preview for the same ID.
    for row in session_jobs+live_jobs:
        ident=row.get('id')
        if ident not in allowed or ident in seen:continue
        job={**row,**live_index[ident]} if ident in live_index else row
        if ident in live_index and live_index[ident].get('ready') and 'preview' not in live_index[ident]:
            job=dict(job);job.pop('preview',None)
        if not job.get('deleted'):
            selected.append(job)
            seen.add(ident)
    return {**session,'jobs':selected}


class App:
    def __init__(self):
        self.root=tk.Tk();
        from ui_skin import apply,install_dialogs
        apply(self.root);install_dialogs(self.root)
        self.root.title('Manhua Factory • Local Renderer')
        self.callback_error=False;self.root.report_callback_exception=self.callback_exception
        self.root.resizable(False,False);self.root.overrideredirect(True)
        self.root.configure(bg='#ff00ff');self.root.wm_attributes('-transparentcolor','#ff00ff');self.root.attributes('-topmost',True)
        position=read(CACHE/'ui.json',{})
        if not isinstance(position,dict):position={}
        self.panels_visible=bool(position.get('panels_visible',True))
        left,top,win_width,win_height=self.main_view()
        x=int(position.get('x',self.root.winfo_screenwidth()-358))
        y=int(position.get('y',self.root.winfo_screenheight()-260))
        # Upgrade old compact positions: they referred to the oversized 338px window.
        # Preserve the on-screen position of the actual Play button where possible.
        if not self.panels_visible and position.get('main_viewport_version')!=MAIN_VIEWPORT_VERSION:
            x+=left;y+=top
        x,y=screen_clamp(x,y,win_width,win_height,self.root.winfo_screenwidth(),self.root.winfo_screenheight())
        self.root.geometry(f'{win_width}x{win_height}+{x}+{y}')
        self.canvas=tk.Canvas(self.root,width=win_width,height=win_height,bg='#ff00ff',highlightthickness=0)
        self.canvas.pack(side='left',anchor='n')
        self.drag_origin=None;self.pressed=None;self.hold_timer=None;self.hold_started=None;self.hold_fired=False
        assets=Path(getattr(sys,'_MEIPASS',TOOL))/'assets'
        self.faces={f.stem:tk.PhotoImage(file=str(f)) for f in assets.glob('*.png')}
        self.root.iconbitmap(str(TOOL/'assets/app.ico'))
        self.taskbar=None
        self.root.after(100,self.taskbar_window)
        self.phase=0;self.hover=False;self.child=None;self.closing=False;self.message='Sẵn sàng nhận kế hoạch đã sơ chế';self.state={}
        self.dialog_open=False;self.shown_conflicts=set();self.queue={'jobs':[]};self.session_queue={'jobs':[]};self.task_discovery=None;self.scan_result=None;self.idle_task_ids=set();self.worker_was_active=False;self.idle_rescan_due=None;self.startup_zero=True;self.error_signature=None;self.scan_in_progress=False;self.last_worker_ids=();self.last_batch_id=None
        self.library_open=False;self.deleting=False;self.library_batch=None;self.batch_drag_origin=None;self.batch_resize_origin=None
        batch_layout=position.get('batch',{})
        if not isinstance(batch_layout,dict):batch_layout={}
        self.batch_position=(int(batch_layout['x']),int(batch_layout['y'])) if isinstance(batch_layout.get('x'),int) and isinstance(batch_layout.get('y'),int) else None
        self.batch_size=(max(BATCH_MIN_WIDTH,int(batch_layout.get('width',BATCH_DEFAULT_WIDTH))),max(BATCH_MIN_HEIGHT,int(batch_layout.get('height',BATCH_DEFAULT_HEIGHT))))
        self.library_was_open=False
        # A scan is only allowed at startup, after a finished batch, or on an
        # explicit idle action (Play after Xong / BATCH > Làm mới).
        self.scan_context=None
        self.needs_scan_on_play=False
        self.play_after_scan=False
        self.completion_wait_for_scan=False
        self.completion_notice=None
        self.unresolved_sources=[]
        self.interruption_warned=False
        self.scan_decision_pending=False
        self.make_library()
        self.canvas.bind('<ButtonPress-1>',self.press);self.canvas.bind('<ButtonRelease-1>',self.release);self.canvas.bind('<B1-Motion>',self.drag);self.canvas.bind('<Motion>',self.motion);self.root.bind('<space>',lambda e:self.toggle() if e.widget in [self.root,self.canvas] else None)
        self.root.protocol('WM_DELETE_WINDOW',self.close)
        # If the interface crashed, adopt the worker via its durable control file.
        self.state=read(CACHE/'run_state.json',{})
        if self.alive():write(CACHE/'control.json',{'paused':True,'stop':False})
        self.state={};self.poll();self.animate();self.root.after(150,self.scan_tasks)
        if '--smoke' not in sys.argv:
            from tts_onboarding import first_open
            self.root.after(750,lambda:first_open(self))
        if '--smoke' in sys.argv:
            self.panels_visible=True
            self.place_main(self.root.winfo_x(),self.root.winfo_y())
            def run_smoke():
                if self.task_discovery is None or self.scan_in_progress:
                    self.root.after(100,run_smoke);return
                try:self.smoke_check()
                finally:self.root.after(200,self.close)
            self.root.after(500,self.minimize);self.root.after(850,self.restore);self.root.after(1400,run_smoke)

    def alive(self):
        pid=read(CACHE/'run_state.json',{}).get('worker_pid')
        if self.child and self.child.poll() is None:return True
        if not pid:return False
        try:return any(str(TOOL/'worker.py').casefold()==str(value).casefold() for value in psutil.Process(int(pid)).cmdline())
        except psutil.Error:return False

    def callback_exception(self,kind,value,tb):
        self.callback_error=True
        try:(CACHE/'ui-error.log').write_text(''.join(traceback.format_exception(kind,value,tb)),encoding='utf-8')
        except OSError:pass

    def main_view(self):
        return MAIN_EXPANDED_VIEW if self.panels_visible else MAIN_COMPACT_VIEW

    def main_canvas_coords(self,x,y):
        """Convert an original design-space point to its current Canvas position."""
        left,top,_,_=self.main_view()
        return x-left,y-top

    def place_main(self,x,y):
        """Move/resize the actual window, never pass negative offsets to Tk geometry."""
        _,_,width,height=self.main_view()
        x,y=screen_clamp(x,y,width,height,self.root.winfo_screenwidth(),self.root.winfo_screenheight())
        self.canvas.configure(width=width,height=height)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
        return x,y

    def taskbar_window(self):
        from ctypes import wintypes
        user=ctypes.windll.user32
        user.GetParent.argtypes=[wintypes.HWND];user.GetParent.restype=wintypes.HWND
        self.hwnd=user.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        user.GetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int]
        user.SetWindowLongW.argtypes=[wintypes.HWND,ctypes.c_int,ctypes.c_long]
        user.GetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int];user.GetWindowLongPtrW.restype=ctypes.c_ssize_t
        user.SetWindowLongPtrW.argtypes=[wintypes.HWND,ctypes.c_int,ctypes.c_ssize_t];user.SetWindowLongPtrW.restype=ctypes.c_ssize_t
        user.ShowWindow.argtypes=[wintypes.HWND,ctypes.c_int];user.IsIconic.argtypes=[wintypes.HWND]
        # Tk's borderless wrapper can retain a hidden owner. An unowned APPWINDOW
        # plus explicit Shell registration survives minimizing to the taskbar.
        user.SetWindowLongPtrW(self.hwnd,-8,0)
        style=user.GetWindowLongW(self.hwnd,-20)
        user.SetWindowLongW(self.hwnd,-20,(style|0x00040000)&~0x00000080)
        from window_chrome import fixed_style
        user.SetWindowLongW(self.hwnd,-16,fixed_style(user.GetWindowLongW(self.hwnd,-16)))
        user.GetSystemMenu.argtypes=[wintypes.HWND,wintypes.BOOL];user.GetSystemMenu.restype=wintypes.HMENU
        user.DeleteMenu.argtypes=[wintypes.HMENU,wintypes.UINT,wintypes.UINT]
        menu=user.GetSystemMenu(self.hwnd,False)
        if menu:
            user.DeleteMenu(menu,0xF030,0)
            user.DeleteMenu(menu,0xF000,0)
        if not self.taskbar:
            class GUID(ctypes.Structure):
                _fields_=[('data',ctypes.c_ubyte*16)]
            def guid(value):return GUID((ctypes.c_ubyte*16).from_buffer_copy(uuid.UUID(value).bytes_le))
            ole=ctypes.windll.ole32;ole.CoInitialize(None)
            ole.CoCreateInstance.argtypes=[ctypes.POINTER(GUID),ctypes.c_void_p,ctypes.c_ulong,ctypes.POINTER(GUID),ctypes.POINTER(ctypes.c_void_p)]
            obj=ctypes.c_void_p();cls=guid('56FDF344-FD6D-11D0-958A-006097C9A090');iid=guid('56FDF342-FD6D-11D0-958A-006097C9A090')
            hr=ole.CoCreateInstance(ctypes.byref(cls),None,1,ctypes.byref(iid),ctypes.byref(obj))
            if hr:raise OSError(f'Cannot initialize Windows taskbar: {hr}')
            self.taskbar=obj;self.taskbar_vtable=ctypes.cast(obj,ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p)(self.taskbar_vtable[3])(obj)
        self.taskbar_hresult=ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,wintypes.HWND)(self.taskbar_vtable[4])(self.taskbar,self.hwnd)

    def minimize(self):
        self.taskbar_window();self.batch_window.withdraw();ctypes.windll.user32.ShowWindow(self.hwnd,6)
        self.minimize_test=bool(ctypes.windll.user32.IsIconic(self.hwnd))

    def restore(self):
        self.root.deiconify();self.root.update_idletasks()
        self.taskbar_window();ctypes.windll.user32.ShowWindow(self.hwnd,9)
        self.place_main(self.root.winfo_x(),self.root.winfo_y())
        self.root.lift()
        if self.library_open:self.batch_window.deiconify()

    def smoke_check(self):
        from settings_windows import show_settings,show_tts,show_logs
        from theme_window import show_theme
        for action,key in ((show_settings,'settings_window'),(show_tts,'tts_window'),(show_logs,'logs_window'),(show_theme,'theme_window')):
            action(self);self.root.update_idletasks()
            dialog=getattr(self,key)
            assert dialog.winfo_exists() and str(dialog.cget('bg'))=='#0b0f1d'
            assert bool(dialog.overrideredirect())
            dialog.destroy()
        report={'transparent_color':str(self.root.wm_attributes('-transparentcolor')),'borderless':bool(self.root.overrideredirect()),'text_items':sum(self.canvas.type(i)=='text' for i in self.canvas.find_all()),'dimensions':[self.root.winfo_width(),self.root.winfo_height()],'taskbar_hresult':getattr(self,'taskbar_hresult',None),'window_owner':int(ctypes.windll.user32.GetWindowLongPtrW(self.hwnd,-8)),'minimize_test':getattr(self,'minimize_test',False),'restored':not bool(ctypes.windll.user32.IsIconic(self.hwnd))}
        report.update(startup_zero=self.startup_zero,task_videos=len(ready_jobs(self.queue)),cache_button=self.cache_button.cget('text'))
        assert self.task_discovery is not None and self.startup_zero and report['cache_button']=='DỌN CACHE'
        write(CACHE/'ui-smoke.json',report)
        assert report['text_items']>=1 and report['borderless'] and report['dimensions']==[338,208] and report['taskbar_hresult']==0 and report['window_owner']==0 and report['minimize_test'] and report['restored']
        assert self.canvas.itemcget(self.status_item,'anchor')=='nw' and int(self.canvas.itemcget(self.status_item,'width'))==102
        original_main_position=(self.root.winfo_x(),self.root.winfo_y())
        self.toggle_library();self.root.update()
        check=self.auto_clean_check
        assert check.winfo_ismapped() and check.winfo_width()>=24, (check.winfo_ismapped(),check.winfo_width(),check.winfo_reqwidth(),self.library_open,self.batch_window.geometry(),check.master.winfo_geometry(),self.library_frame.winfo_geometry())
        assert check.winfo_rootx()+check.winfo_width()<=self.batch_window.winfo_rootx()+self.batch_window.winfo_width()
        assert check.winfo_rooty()+check.winfo_height()<=self.batch_window.winfo_rooty()+self.batch_window.winfo_height()
        saved=self.auto_clean.get()
        self.auto_clean.set(False);assert len(check.find_all())==1
        self.auto_clean.set(True);assert len(check.find_all())==2
        self.auto_clean.set(saved)
        report['auto_clean_checkbox_visible']=True
        assert self.tree.winfo_rooty()+self.tree.winfo_height()<=check.master.winfo_rooty()
        assert self.delete_button.master==check.master==self.cache_button.master
        assert self.delete_button.winfo_ismapped()
        assert self.delete_button.winfo_rootx()+self.delete_button.winfo_width()<=self.batch_window.winfo_rootx()+self.batch_window.winfo_width()
        assert check.itemcget(check.find_all()[0],'fill')==self.cache_button.cget('bg')
        report['single_bottom_control_row']=True
        assert self.library_open and (self.root.winfo_x(),self.root.winfo_y())==original_main_position
        assert 0<=self.batch_window.winfo_x()<=self.root.winfo_screenwidth()-self.batch_window.winfo_width()
        assert 0<=self.batch_window.winfo_y()<=self.root.winfo_screenheight()-self.batch_window.winfo_height()
        old_x,old_y=self.root.winfo_x(),self.root.winfo_y()
        compact_x,compact_y=screen_clamp(old_x+MAIN_COMPACT_VIEW[0],old_y+MAIN_COMPACT_VIEW[1],
                                        *MAIN_COMPACT_VIEW[2:],self.root.winfo_screenwidth(),self.root.winfo_screenheight())
        self.toggle_panels();self.root.update_idletasks()
        assert not self.panels_visible and not self.library_open
        assert (self.root.winfo_width(),self.root.winfo_height())==MAIN_COMPACT_VIEW[2:]
        assert (self.root.winfo_x(),self.root.winfo_y())==(compact_x,compact_y)
        self.animate(schedule=False);assert not self.canvas.find_withtag('panels')
        assert self.hit(*self.main_canvas_coords(295,46))=='panels'
        assert self.hit(*self.main_canvas_coords(216,99))=='play'
        assert self.hit(*self.main_canvas_coords(216,185)) is None
        self.toggle_panels();self.root.update_idletasks()
        assert self.panels_visible and self.library_open
        assert (self.root.winfo_width(),self.root.winfo_height())==MAIN_EXPANDED_VIEW[2:]
        self.animate(schedule=False);assert self.canvas.find_withtag('panels')
        self.toggle_library();assert not self.library_open
        assert self.faces['paused'].width()==152
        # Exercise UI dispatch with spies: never reset the real production batch.
        from types import SimpleNamespace
        saved_state=self.state;saved_toggle=self.toggle;saved_cleanup=self.begin_cleanup
        calls=[];self.state={'status':'paused'};self.toggle=lambda:calls.append('tap')
        event=SimpleNamespace(x=216,y=99,x_root=216,y_root=99)
        from unittest.mock import patch
        fixture={'books':{'fixture':{'videos':[{'id':'smoke-fixture'}]}},'batch_id':'smoke-fixture'}
        with patch.object(video_library,'listing',return_value=fixture),patch.object(self,'queue',{'jobs':[{'id':'smoke-fixture'}]}):
            self.press(event);self.release(event);assert calls==['tap'] and self.hold_timer is None
            self.begin_cleanup=lambda ids,batch_id,reset_to_idle=False:calls.append(('rollback',len(ids),reset_to_idle))
            self.pressed='play';self.hold_started=time.monotonic()-1;self.rollback_held();assert len(calls)==1
            self.hold_started=time.monotonic()-5.1;self.rollback_held()
            assert calls[-1][0]=='rollback' and calls[-1][2] and self.hold_fired
            self.release(event);assert len(calls)==2
        self.state=saved_state;self.toggle=saved_toggle;self.begin_cleanup=saved_cleanup
        self.toggle_library();self.root.update_idletasks()
        bx,by=self.batch_window.winfo_x(),self.batch_window.winfo_y()
        self.batch_press(SimpleNamespace(x_root=bx+10,y_root=by+10))
        dx=30 if bx+30+self.batch_window.winfo_width()<=self.root.winfo_screenwidth() else -30
        dy=20 if by+20+self.batch_window.winfo_height()<=self.root.winfo_screenheight() else -20
        self.batch_drag(SimpleNamespace(x_root=bx+10+dx,y_root=by+10+dy));self.root.update_idletasks()
        assert self.batch_window.winfo_x()==bx+dx and self.batch_window.winfo_y()==by+dy
        self.batch_release(None);self.toggle_library()
        report.update(panels_toggle_test=True,batch_on_screen_test=True,button_image_width=152,batch_drag_test=True,short_tap_test=True,hold_5s_dispatch_test=True)
        write(CACHE/'ui-smoke.json',report)

    def hit(self,x,y):
        # Button hotspots stay fixed in design space while the cropped Canvas moves.
        left,top,_,_=self.main_view()
        x+=left;y+=top
        if self.panels_visible and 157<=x<=275 and 174<=y<=198:return 'library'
        if 282<=x<=308:
            for top,kind in [(8,'drag'),(36,'panels'),(64,'minimize'),(92,'close')]:
                if top<=y<=top+20:return kind
        if (x-216)**2+(y-99)**2<=58**2:return 'play'
        return None

    def motion(self,event):
        hit=self.hit(event.x,event.y);self.hover=hit
        self.canvas.configure(cursor='fleur' if hit=='drag' else 'hand2' if hit else '')

    def press(self,event):
        self.pressed=self.hit(event.x,event.y)
        self.hold_fired=False
        if self.pressed=='play' and self.can_cleanup():
            self.hold_started=time.monotonic();self.hold_timer=self.root.after(5000,self.rollback_held)
        if self.pressed=='drag':self.drag_origin=(event.x_root-self.root.winfo_x(),event.y_root-self.root.winfo_y())

    def is_paused(self):
        return self.state.get('status')=='paused' or (self.alive() and read(CACHE/'control.json',{}).get('paused',False))

    def can_cleanup(self):
        return not self.deleting and (not self.alive() or self.is_paused())

    def cancel_hold(self):
        if self.hold_timer:self.root.after_cancel(self.hold_timer)
        self.hold_timer=None;self.hold_started=None

    def rollback_held(self):
        self.hold_timer=None
        if self.hold_started is None or time.monotonic()-self.hold_started<5:return
        if self.pressed!='play' or not self.can_cleanup():return
        data=video_library.listing(ROOT)
        ids=[v['id'] for b in data['books'].values() for v in b['videos']]
        if hasattr(self,'queue'):ids=[ident for ident in ids if ident in {j['id'] for j in self.queue.get('jobs',[]) if not j.get('preview')}]
        self.hold_fired=True;self.hold_started=None;self.pressed=None
        if ids:self.begin_cleanup(ids,data['batch_id'],reset_to_idle=True)

    def drag(self,event):
        if self.pressed=='play' and self.hit(event.x,event.y)!='play':
            self.cancel_hold();self.pressed=None
        if self.pressed=='drag' and self.drag_origin:
            x=event.x_root-self.drag_origin[0];y=event.y_root-self.drag_origin[1]
            self.place_main(x,y)

    def release(self,event):
        self.cancel_hold()
        if self.hold_fired:self.hold_fired=False;return
        action=self.pressed;self.pressed=None;self.drag_origin=None
        if action=='drag':self.save_ui()
        elif action==self.hit(event.x,event.y):
            if action=='play':self.toggle()
            elif action=='minimize':self.minimize()
            elif action=='close':self.close()
            elif action=='library':self.toggle_library()
            elif action=='panels':self.toggle_panels()

    def toggle(self):
        if self.closing or self.deleting:return
        if self.alive():
            control=read(CACHE/'control.json',{})
            control['paused']=not control.get('paused',False)
            control['stop']=False
            write(CACHE/'control.json',control)
            return
        if self.waiting_video():
            self.open_editor();return
        if self.scan_in_progress or self.dialog_open or self.scan_decision_pending:return
        if self.task_discovery is None or self.needs_scan_on_play or not self.idle_task_ids or not self.queue.get('jobs'):
            # Play when the idle counter shows 0/0 must also check for new ZIPs.
            # Nonempty unfinished batches resume without discovering new files.
            self.play_after_scan=True
            self.needs_scan_on_play=False
            self.scan_tasks(reason='play')
            return
        if self.resolve_conflict(force=True):return
        self.start_selected_batch()

    def start_selected_batch(self):
        """Start only a user-selected, frozen batch; never re-scan mid-render."""
        if self.alive() or self.scan_in_progress or self.dialog_open or self.scan_decision_pending:return
        if self.task_discovery and scan_blocking_errors(self.task_discovery):
            self.message='INPUT còn lỗi quét; xử lý lỗi rồi bấm LÀM MỚI.'
            return
        if self.unresolved_sources:
            from tkinter import messagebox
            messagebox.showwarning('Thiếu ZIP nguồn',
                'Còn ZIP nguồn chưa khôi phục hoặc hủy. Không thể chạy mẻ này.\n'
                'Bấm LÀM MỚI để đối soát lại INPUT.',parent=self.root)
            return
        ids=set(self.idle_task_ids or ())
        selection=read_policy(ROOT)
        if selection.get('selected_task_ids') is not None:
            ids &= set(selection['selected_task_ids'])
        if not ids:
            self.state={'status':'idle','message':'Chưa có video cần xử lý trong INPUT','jobs':{}}
            self.queue={'jobs':[]};self.message=self.state['message']
            return
        # This checks only previously REGISTERED sources. It does NOT scan
        # for new ZIPs, and catches a known source removed after the idle scan.
        current_execution=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
        disappeared=missing_sources(ROOT,ids,current_execution,self.task_discovery.get('jobs',[]))
        if disappeared:
            self.confirm_scan_decisions({'reason':'before-play','pending_ids':set(ids),
                'old_pending':set(ids),'new_ids':set(),'missing':disappeared,
                'interrupted':False,'errors':[]})
            return  # Explicit Play is required again after changing membership.
        settings=read(ROOT/'settings.json',{})
        if not settings.get('python'):
            self.message='Thiếu settings.json';return
        # Persist the exact membership *before* launching worker. The UI may
        # show a stale execution.json, but the worker must never render it.
        source_map=selected_sources(ROOT,ids,self.task_discovery.get('jobs',[]))
        if set(source_map)!=ids:
            self.message='Thiếu đường dẫn ZIP nguồn: '+', '.join(sorted(ids-set(source_map)))
            return
        save_policy(ROOT,ids,mode='frozen',cancelled=selection.get('cancelled_task_ids',()),
                    task_sources=source_map)
        write(CACHE/'control.json',{'paused':False,'stop':False})
        run_state=read(CACHE/'run_state.json',{})
        run_state.setdefault('jobs',{})
        # Preserve state.jobs: completed steps and verified MP4 are checkpoints.
        run_state.update(status='initializing',message='Đang khởi tạo mẻ đã chọn',
                         active_task_ids=sorted(ids),current_job=None,step=None,
                         completed=0,total=len(ids))
        write(CACHE/'run_state.json',run_state)
        self.session_queue={'jobs':[]};self.queue={'jobs':[]}
        self.last_worker_ids=()
        env=dict(os.environ,PYTHONUTF8='1',PYTHONUNBUFFERED='1')
        self.child=subprocess.Popen([settings['python'],str(TOOL/'worker.py')],
                                    env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        self.message='Đang mở hàng đợi…'

    def confirm_scan_decisions(self,context):
        """Resolve changes in the idle event loop, never while rendering."""
        from tkinter import messagebox
        if self.closing or self.alive():return
        if context.get('errors'):
            self.scan_decision_pending=False
            self.play_after_scan=False
            self.needs_scan_on_play=True
            return
        fresh=set(context.get('pending_ids',()))
        old=set(context.get('old_pending',()))
        new=fresh-old
        missing=list(context.get('missing',()))
        cancelled=set(read_policy(ROOT).get('cancelled_task_ids',()))
        fresh-=cancelled
        old-=cancelled
        new=fresh-old
        self.unresolved_sources=[]
        self.dialog_open=True
        try:
            input_warnings=tuple((self.task_discovery or {}).get('input_warnings',()))
            if input_warnings and input_warnings!=getattr(self,'input_warning_signature',None):
                self.input_warning_signature=input_warnings
                messagebox.showwarning('ZIP chưa nằm trong thư mục truyện','\n\n'.join(input_warnings),parent=self.root)
            if not input_warnings:self.input_warning_signature=()
            package_errors=tuple((self.task_discovery or {}).get('package_errors',()))
            if package_errors and package_errors!=getattr(self,'package_warning_signature',None):
                self.package_warning_signature=package_errors
                messagebox.showwarning('Có ZIP chưa thể nhập','\n'.join(package_errors[:10])+'\n\nCác ZIP này được giữ nguyên để bổ sung/sửa nguồn. Những tác vụ hợp lệ khác vẫn có thể chạy.',parent=self.root)
            if not package_errors:self.package_warning_signature=()
            recycled=[r for r in (self.task_discovery or {}).get('rejected',[])
                      if isinstance(r,dict) and r.get('recycled')]
            if recycled:
                from rejected_tasks import rejection_message
                messagebox.showinfo('Kết quả kiểm tra ZIP tác vụ',
                    rejection_message(ROOT,recycled),parent=self.root)
                from rejected_tasks import acknowledge
                acknowledge(ROOT,recycled)
            if missing:
                label='\n'.join('• '+row['path'] for row in missing[:10])
                answer=messagebox.askyesno('Thiếu ZIP trong INPUT',
                    f'Phát hiện {len(missing)} ZIP đã đăng ký nhưng không còn trong INPUT:\n\n{label}'
                    '\n\nCÓ: Hủy các tác vụ còn dở tương ứng (giữ nguyên video đã xuất).'
                    '\nKHÔNG: Chờ khôi phục ZIP, không chạy mẻ.',parent=self.root)
                if answer:
                    cancelled|={i for row in missing for i in row['jobs']}
                    old-=cancelled
                    fresh-=cancelled
                else:
                    self.unresolved_sources=missing
            selected=set(fresh)
            # Prompt only if there is a true unfinished prior batch.
            if old and new and not self.unresolved_sources:
                accepted=messagebox.askyesno('Có ZIP mới – mẻ đang dở',
                    f'Mẻ trước còn {len(old)} video chưa xong; phát hiện {len(new)} video mới.'
                    '\n\nCÓ: Gộp video mới vào mẻ đang dở.'
                    '\nKHÔNG: Để video mới cho mẻ sau.',parent=self.root)
                if not accepted:selected-=new
            if self.unresolved_sources:
                selected-=set(i for row in missing for i in row['jobs'])
            sources=selected_sources(ROOT,selected,self.task_discovery.get('jobs',[]) if self.task_discovery else ())
            save_policy(ROOT,selected,mode='frozen',cancelled=cancelled,task_sources=sources)
            self.idle_task_ids=set(selected)
            execution=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
            self.queue=batch_view_queue(self.session_queue,execution,self.state,False,self.idle_task_ids)
            if context.get('interrupted') and not self.interruption_warned:
                self.interruption_warned=True
                messagebox.showwarning('Khôi phục phiên bị ngắt',
                    'Phiên trước đã bị ngắt khi đang xử lý (mất điện, tắt máy hoặc worker treo).'
                    '\nCác checkpoint đã lưu được giữ nguyên. Bấm Play để tiếp tục;'
                    '\nkhông tự chạy khi mở tool.',parent=self.root)
        finally:
            self.dialog_open=False
            self.scan_decision_pending=False
        if self.play_after_scan:
            self.play_after_scan=False
            if not self.unresolved_sources:
                self.root.after(50,self.start_selected_batch)

    def show_batch_completed(self):
        """One completion dialog, displayed *after* the post-batch idle scan."""
        if self.closing or self.dialog_open:return
        pending=len(self.idle_task_ids or ())
        if pending==0:
            from tkinter import messagebox
            self.dialog_open=True
            try:messagebox.showinfo('Đã xong mẻ',
                (self.completion_notice or 'Đã hoàn thành mẻ.')+'\n\nKhông còn video chờ xử lý.',
                parent=self.root)
            finally:
                self.dialog_open=False
                self.scan_decision_pending=False
                self.restore()
            return
        # Custom dialog to use the exact labels Tiếp tục / Xong.
        self.dialog_open=True
        from ui_skin import show_dialog
        try:
            selection=show_dialog(self.root,'batch_completed','Đã hoàn thành mẻ',
                f'Phát hiện {pending} video vẫn đang chờ xử lý.\n'
                'Tiếp tục: giữ danh sách, chỉ chạy khi bấm Play.\n'
                'Xong: kết thúc, chỉ quét lại khi bấm Play hoặc mở tool.',
                choices=[('TIẾP TỤC','tiep'),('XONG','xong')],cancel='xong')
        finally:
            self.dialog_open=False
            self.scan_decision_pending=False
            self.restore()
        if selection=='xong':
            self.needs_scan_on_play=True
            self.task_discovery=None
            self.session_queue={'jobs':[]};self.queue={'jobs':[]}
            self.idle_task_ids=set()
            self.state={'status':'idle','jobs':{},'message':'Đã kết thúc mẻ. Bấm Play để quét lại INPUT.'}
            self.message=self.state['message']

    def poll(self):
        if self.closing:return
        try:self.poll_once()
        except (OSError,ValueError,KeyError,TypeError) as exc:
            self.callback_exception(*sys.exc_info())
            self.message='Chưa đọc được trạng thái: '+str(exc)
            self.state={**self.state,'status':'needs_attention','message':self.message}
            if not self.closing:self.root.after(1000,self.poll)

    def poll_once(self):
        published_context=None
        if self.scan_result is not None:
            received=self.scan_result
            self.scan_result=None
            if len(received)==3:
                result,pending_ids,published_context=received
            else:
                result,pending_ids=received
            self.task_discovery=result
            if pending_ids is not None:self.idle_task_ids=set(pending_ids)
        worker_active=self.alive()
        if self.task_discovery is None:
            if worker_active:self.worker_was_active=True
            idle_message=('Đã kết thúc mẻ. Bấm Play để quét lại INPUT.'
                          if self.needs_scan_on_play and not self.scan_in_progress
                          else 'Đang quét ZIP tác vụ')
            self.state={'status':'idle','message':idle_message,'jobs':{}}
            self.queue={'jobs':[]}
        else:
            self.state=read(CACHE/'run_state.json',{})
            latest=read(ROOT/'input/000_system/task-scan.json',{})
            if latest.get('rejected'):
                self.task_discovery=session_discovery(self.task_discovery,latest)
            execution=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
            if worker_active:
                self.idle_task_ids=None
                self.idle_rescan_due=None
            elif self.worker_was_active and self.state.get('status')=='waiting_edit':
                # Paused for a person, not finished: keep the batch exactly as chosen.
                self.idle_task_ids=set(self.last_worker_ids or self.state.get('active_task_ids') or ())
                if self.editor_opened_for!=self.state.get('edit_job') and not (self.editor_process and self.editor_process.poll() is None):
                    self.editor_opened_for=self.state.get('edit_job');self.open_editor()
            elif self.worker_was_active:
                # The worker has fully exited. Preserve its result for ONE popup;
                # scan new INPUT only now, never while rendering.
                if self.state.get('status')=='completed':
                    self.completion_wait_for_scan=True
                    self.completion_notice=self.state.get('message')
                self.idle_task_ids=set(self.last_worker_ids or self.state.get('active_task_ids') or ())
                self.idle_rescan_due=time.monotonic()+0.3
            self.worker_was_active=worker_active
            self.session_queue=session_queue(self.task_discovery,execution,self.session_queue)
            self.queue=batch_view_queue(self.session_queue,execution,self.state,worker_active,self.idle_task_ids)
            if self.idle_rescan_due is not None and not worker_active and not self.scan_in_progress and time.monotonic()>=self.idle_rescan_due:
                self.idle_rescan_due=None
                self.scan_tasks(reason='finished')
            self.last_worker_ids=tuple(self.state.get('active_task_ids') or ()) if worker_active else self.last_worker_ids
            if not worker_active:
                failed=any(self.state.get('jobs',{}).get(j['id'],{}).get('status')=='failed' for j in self.queue['jobs'])
                belongs=bool(set(self.state.get('active_task_ids',[])) & {j['id'] for j in self.queue['jobs']})
                relevant=self.state.get('status') if failed or belongs else 'idle'
                self.state={**self.state,'current_job':None,'step':None,
                    'status':'needs_attention' if scan_blocking_errors(self.task_discovery) else relevant,
                    'message':'; '.join(scan_blocking_errors(self.task_discovery)) or
                    (self.state.get('message','') if failed or belongs else
                     ('Đã quét ZIP tác vụ' if self.queue['jobs'] else 'Chưa có video cần xử lý trong INPUT'))}
        try:
            self.render_stats=render_progress_stats(ROOT,self.state,self.queue)
            self.render_eta=self.render_stats.get('seconds') if self.render_stats else None
        except (OSError,ValueError,KeyError,TypeError):self.render_stats=None;self.render_eta=None
        signature=repr([(j.get('id'),j.get('preview'),self.state.get('jobs',{}).get(j['id'],{}).get('status')) for j in self.queue.get('jobs',[])]+[self.waiting_video()])
        if signature!=getattr(self,'queue_signature',None):
            self.queue_signature=signature
            if self.library_open:self.refresh_library()
        self.refresh_run_row()
        if self.state.get('message'):self.message=self.state['message']
        if self.state.get('status')=='needs_attention' and self.message!=self.error_signature and not self.dialog_open:
            self.error_signature=self.message;self.root.after(20,self.show_task_error)
        if self.state.get('status')=='needs_choice' and not self.dialog_open and not self.deleting:
            self.root.after(20,self.resolve_conflict)
        if published_context is not None and not worker_active:
            if published_context.get('errors'):
                self.completion_wait_for_scan=False
                self.play_after_scan=False
                self.needs_scan_on_play=True
                self.scan_decision_pending=False
            else:
                self.scan_decision_pending=True
            if not published_context.get('errors') and self.completion_wait_for_scan:
                self.completion_wait_for_scan=False
                # The just-completed batch has ended. New idle INPUT is the
                # next prepared batch; keep it frozen until an explicit Play.
                remaining=set(self.idle_task_ids or ())
                sources=selected_sources(ROOT,remaining,self.task_discovery.get('jobs',[]) if self.task_discovery else ())
                save_policy(ROOT,remaining,mode='frozen',
                            cancelled=read_policy(ROOT).get('cancelled_task_ids',()),
                            task_sources=sources)
                self.unresolved_sources=[]
                self.root.after(20,self.show_batch_completed)
            elif not published_context.get('errors'):
                self.root.after(20,lambda:self.confirm_scan_decisions(published_context))
        if not self.closing:self.root.after(450,self.poll)

    def scan_tasks(self,reason='startup'):
        if self.scan_in_progress or self.closing or self.deleting:return False
        self.scan_in_progress=True
        active=self.alive()
        previous=self.task_discovery
        def run():
            try:
                if active:
                    # Reading an existing snapshot is not a ZIP discovery pass.
                    # This path is only used when reopening a running worker.
                    result=read(ROOT/'input/000_system/task-scan.json',{'jobs':[],'errors':[]})
                else:
                    with video_library.idle_worker(ROOT):
                        from task_protocol import finish
                        from storage import locked
                        if read(ROOT/'settings.json',{}).get('workflow')=='task-v2':
                            with locked(CACHE/'batch.lock'):
                                finish(ROOT,read(CACHE/'run_state.json',{'jobs':{}}))
                        # Idle scan must not reject/recycle a source during a read.
                        result=discover(ROOT,reject_invalid=True,sync=False)
                scan_errors=list(scan_blocking_errors(result))
                from rejected_tasks import notifications
                result=notifications(ROOT,result)
                # Historical recycle notices must not block other valid jobs.
                notices=[e for e in result.get('errors',[]) if e not in scan_errors]
                if notices:result.setdefault('warnings',[]).extend(notices)
                result['errors']=scan_errors
                execution=read(ROOT/'input/000_system/execution.json',{'jobs':[]})
                state=read(CACHE/'run_state.json',{})
                fresh=unfinished(result,execution,state) if not active else result
                pending_ids=frozenset(j['id'] for j in fresh.get('jobs',[]) if j.get('id') and not j.get('deleted')) if not active else None
                context=None
                if not active:
                    cancelled=set(read_policy(ROOT).get('cancelled_task_ids',()))
                    old=pending_from_state(state,execution,ROOT)-cancelled
                    pending_ids=pending_ids-cancelled
                    context={'reason':reason,'pending_ids':pending_ids,
                             'old_pending':frozenset(old),
                             'new_ids':frozenset(group_new_ids(fresh.get('jobs',[]),old)),
                             'missing':missing_sources(ROOT,old,execution,fresh.get('jobs',[])),
                             'errors':list(result.get('errors',[])),
                             'interrupted':is_interrupted(state,False)}
                # session_discovery supplies preview/status; the new scan's
                # unfinished IDs are the authority for the visible counter.
                result=fresh if previous is None else session_discovery(previous,fresh)
                self.scan_result=(result,pending_ids,context)
            except Exception as exc:
                self.scan_result=({'jobs':[],'errors':[str(exc)]},frozenset() if not active else None,
                                  {'reason':reason,'pending_ids':frozenset(),'old_pending':frozenset(),
                                   'new_ids':frozenset(),'missing':[],
                                   'errors':[str(exc)],'interrupted':False})
            finally:self.scan_in_progress=False
        threading.Thread(target=run,daemon=True).start()
        return True

    def show_task_error(self):
        if self.closing:return
        from tkinter import messagebox
        self.dialog_open=True
        try:
            if tts_offline(self.state):
                self.edit_tts_url()
                return
            messagebox.showwarning('Tác vụ lỗi / đã hủy' if self.task_discovery.get('rejected') else 'Cần kiểm tra tác vụ',self.message,parent=self.root)
            if self.task_discovery.get('rejected'):
                from rejected_tasks import acknowledge
                acknowledge(ROOT,self.task_discovery['rejected'])
        finally:self.dialog_open=False

    def edit_tts_url(self):
        from settings_windows import show_tts
        return show_tts(self)

    def make_library(self):
        from tkinter import ttk
        style=ttk.Style(self.root);style.theme_use('clam')
        style.configure('Neon.Treeview',background='#0b0f1d',fieldbackground='#0b0f1d',foreground='#c8faff',rowheight=28,borderwidth=0,font=('Consolas',9))
        style.map('Neon.Treeview',background=[('selected','#155c77')])
        style.configure('Neon.Vertical.TScrollbar',background='#25445d',troughcolor='#0b0f1d',arrowcolor='#d5efff',bordercolor='#293e57',lightcolor='#75d7f3',darkcolor='#11182b')
        self.batch_window=tk.Toplevel(self.root);self.batch_window.withdraw();self.batch_window.overrideredirect(True);self.batch_window.attributes('-topmost',True)
        self.batch_window.configure(bg='#0b0f1d')
        self.batch_window.geometry(f'{self.batch_size[0]}x{self.batch_size[1]}')
        self.library_frame=tk.Frame(self.batch_window,bg='#0b0f1d',highlightbackground='#355b75',highlightthickness=1)
        header=tk.Frame(self.library_frame,bg='#11182b');header.pack(fill='x')
        title=tk.Label(header,text='BATCH  //  VIDEO CONTROL',bg='#11182b',fg='#d5efff',font=('Consolas',12,'bold'),anchor='w',padx=12,pady=10,cursor='fleur');title.pack(side='left',fill='x',expand=True)
        tk.Button(header,text='×',command=self.toggle_library,bg='#11182b',fg='#d5efff',relief='flat',font=('Consolas',12,'bold'),width=2).pack(side='right',padx=6)
        # Resize only the list's viewport.  Buttons, fonts and row heights never scale.
        tk.Button(header,text='+',command=lambda:self.batch_zoom(+1),bg='#11182b',fg='#d5efff',relief='flat',font=('Consolas',12,'bold'),width=2).pack(side='right')
        tk.Button(header,text='−',command=lambda:self.batch_zoom(-1),bg='#11182b',fg='#d5efff',relief='flat',font=('Consolas',12,'bold'),width=2).pack(side='right')
        self.batch_window.bind('<Control-plus>',lambda e:self.batch_zoom(+1))
        self.batch_window.bind('<Control-KP_Add>',lambda e:self.batch_zoom(+1))
        self.batch_window.bind('<Control-minus>',lambda e:self.batch_zoom(-1))
        self.batch_window.bind('<Control-KP_Subtract>',lambda e:self.batch_zoom(-1))
        for widget in [header,title]:
            widget.bind('<ButtonPress-1>',self.batch_press);widget.bind('<B1-Motion>',self.batch_drag);widget.bind('<ButtonRelease-1>',self.batch_release)
        self.library_frame.pack(fill='both',expand=True)
        from ui_skin import decorate
        decorate(self.batch_window,self.library_frame)
        tk.Frame(self.library_frame,height=2,bg='#75d7f3').pack(fill='x',padx=12,pady=(0,6))
        body=tk.Frame(self.library_frame,bg='#0b0f1d')
        self.tree=ttk.Treeview(body,show='tree',selectmode='extended',height=8,style='Neon.Treeview')
        self.tree.column('#0',width=280,minwidth=100,stretch=True)
        scroll=ttk.Scrollbar(body,orient='vertical',command=self.tree.yview,style='Neon.Vertical.TScrollbar');self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True)
        footer=tk.Frame(self.library_frame,bg='#0b0f1d');footer.pack(side='bottom',fill='x')
        tk.Label(footer,text='Chọn bộ hoặc video · Ctrl để chọn nhiều',bg='#0b0f1d',fg='#8b9fbc',font=('Consolas',8)).pack(anchor='w',padx=8,pady=4)
        row=tk.Frame(footer,bg='#0b0f1d');row.pack(fill='x',padx=8,pady=(0,8))
        tk.Button(row,text='LÀM MỚI',command=self.reload_tasks,bg='#17243b',fg='#c2eaff',activebackground='#25445d',activeforeground='#ecf9ff',font=('Consolas',10,'bold'),highlightbackground='#75d7f3',highlightthickness=1,relief='flat').pack(side='left')
        self.cache_button=tk.Button(row,text='DỌN CACHE',command=self.clean_cache,bg='#17243b',fg='#c2eaff',font=('Consolas',9,'bold'),relief='flat')
        self.cache_button.pack(side='left',padx=5)
        self.settings_button=tk.Canvas(row,width=24,height=24,bg='#0b0f1d',bd=0,highlightthickness=0,cursor='hand2',takefocus=True)
        self.settings_button.create_rectangle(3,3,21,21,fill='#17243b',outline='#17243b')
        self.settings_button.create_text(12,12,text='⚙',fill='#c2eaff',font=('Segoe UI Symbol',11))
        self.settings_button.bind('<Button-1>',lambda event:self.open_settings())
        self.settings_button.bind('<space>',lambda event:self.open_settings())
        self.settings_button.bind('<Return>',lambda event:self.open_settings())
        self.auto_clean=tk.BooleanVar(value=read(ROOT/'settings.json',{}).get('auto_clean_job_cache',False))
        self.auto_clean_check=tk.Canvas(row,width=24,height=24,bg='#0b0f1d',bd=0,highlightthickness=0,cursor='hand2',takefocus=True)
        self.auto_clean_check.pack(side='left',padx=(4,0))
        def draw_check(*args):
            c=self.auto_clean_check;c.delete('all')
            color=self.cache_button.cget('bg')
            c.create_rectangle(3,3,21,21,fill=color,outline=color,width=1)
            if self.auto_clean.get():c.create_line(6,12,10,17,19,7,fill=self.cache_button.cget('fg'),width=2)
        def toggle_check(event=None):
            self.auto_clean.set(not self.auto_clean.get());self.save_auto_clean()
        self.auto_clean.trace_add('write',draw_check)
        self.auto_clean_check.bind('<Button-1>',toggle_check)
        self.auto_clean_check.bind('<space>',toggle_check)
        draw_check()
        self.delete_button=tk.Button(row,text='DỌN ĐỂ CHẠY LẠI',command=self.delete_videos,bg='#492143',fg='#ffa9e3',activebackground='#773367',activeforeground='#ffffff',font=('Consolas',10,'bold'),highlightbackground='#d35cbe',highlightthickness=1,relief='flat')
        self.resize_grip=tk.Canvas(row,width=26,height=24,bg='#0b0f1d',bd=0,highlightthickness=0,cursor='bottom_right_corner')
        self.resize_grip.pack(side='right',padx=(6,0))
        for offset in (0,6,12):
            self.resize_grip.create_line(11+offset,22,25,8+offset,fill='#75d7f3',width=2)
        self.resize_grip.bind('<ButtonPress-1>',self.batch_resize_press)
        self.resize_grip.bind('<B1-Motion>',self.batch_resize_drag)
        self.resize_grip.bind('<ButtonRelease-1>',self.batch_resize_release)
        self.delete_button.pack(side='right')
        self.settings_button.pack(side='right',padx=(0,8))
        self.make_run_row(footer)
        self.theme_button=tk.Button(row,text='Theme',command=self.open_theme,bg='#17243b',fg='#c2eaff',activebackground='#25445d',activeforeground='#ecf9ff',font=('Consolas',9,'bold'),relief='flat',cursor='hand2')
        self.theme_button.pack(side='right',padx=(0,8))
        body.pack(fill='both',expand=True)

    def make_run_row(self,footer):
        """CHẠY MẺ, the small edit-first box beside it and the editor button."""
        row=tk.Frame(footer,bg='#0b0f1d');row.pack(fill='x',padx=8,pady=(0,8))
        self.run_button=tk.Button(row,text='CHẠY MẺ',command=self.run_batch,bg='#17243b',fg='#c2eaff',disabledforeground='#8b9fbc',activebackground='#25445d',activeforeground='#ecf9ff',font=('Consolas',10,'bold'),highlightbackground='#75d7f3',highlightthickness=1,relief='flat')
        self.run_button.pack(side='left')
        self.edit_first=tk.BooleanVar(value=bool(read(ROOT/'settings.json',{}).get('edit_before_export',False)))
        self.edit_check=tk.Checkbutton(row,text='Chỉnh trước khi xuất',variable=self.edit_first,command=self.save_edit_first,bg='#0b0f1d',fg='#c8faff',disabledforeground='#8b9fbc',selectcolor='#17243b',activebackground='#0b0f1d',activeforeground='#ecf9ff',font=('Segoe UI',10),bd=0,highlightthickness=0,cursor='hand2')
        self.edit_check.pack(side='left',padx=(10,0))
        self.open_edit_button=tk.Button(row,text='MỞ MÀN CHỈNH',command=self.open_editor,bg='#ffd76a',fg='#0b0f1d',activebackground='#ffe59b',activeforeground='#0b0f1d',font=('Consolas',10,'bold'),relief='flat')
        self.editor_process=None;self.editor_opened_for=None;self.refresh_run_row()

    def run_batch(self):
        if not self.alive():self.toggle()
        self.refresh_run_row()

    def save_edit_first(self):
        from storage import update
        update(ROOT/'settings.json',{},lambda settings:settings.update(edit_before_export=bool(self.edit_first.get())))

    def waiting_video(self):
        state=read(CACHE/'run_state.json',{})
        return state.get('edit_job') if state.get('status')=='waiting_edit' and not self.alive() else None

    def refresh_run_row(self):
        active=self.alive();waiting=self.waiting_video()
        self.run_button.configure(text='CHỜ BẠN CHỈNH' if waiting else 'ĐANG CHẠY' if active else 'CHẠY MẺ',state='disabled' if waiting or active else 'normal')
        self.edit_check.configure(state='disabled' if waiting or active else 'normal')
        if waiting and not self.open_edit_button.winfo_manager():self.open_edit_button.pack(side='left',padx=(10,0))
        elif not waiting and self.open_edit_button.winfo_manager():self.open_edit_button.pack_forget()

    def open_editor(self):
        if self.editor_process and self.editor_process.poll() is None and not self.waiting_video():return
        settings=read(ROOT/'settings.json',{})
        self.editor_process=subprocess.Popen([settings['python'],str(TOOL/'edit_server.py')],env=dict(os.environ,PYTHONUTF8='1'),creationflags=subprocess.CREATE_NO_WINDOW)

    def save_auto_clean(self):
        from storage import update
        update(ROOT/'settings.json',{},lambda settings:settings.update(auto_clean_job_cache=bool(self.auto_clean.get())))

    def open_settings(self):
        from settings_windows import show_settings
        show_settings(self)

    def open_theme(self):
        from theme_window import show_theme
        show_theme(self)

    def reload_tasks(self):
        if self.alive() or self.deleting:return
        self.scan_result=None
        self.scan_tasks(reason='manual')

    def clean_cache(self):
        if self.alive() or self.deleting:return
        self.deleting=True;self.cache_button.configure(state='disabled');self.delete_button.configure(state='disabled')
        result={}
        def work():
            try:
                from cache_cleanup import cleanup
                result.update(cleanup(ROOT))
            except Exception as exc:result['errors']=[str(exc)]
        thread=threading.Thread(target=work,daemon=True);thread.start()
        def done():
            if thread.is_alive():self.root.after(200,done);return
            self.deleting=False;self.cache_button.configure(state='normal');self.delete_button.configure(state='normal')
            self.reload_tasks()
            if result.get('errors'):
                from tkinter import messagebox
                messagebox.showwarning('Dọn cache', '\n'.join(result['errors'][:6]),parent=self.root)
        self.root.after(200,done)

    def refresh_library(self):
        data=session_listing(ROOT,self.queue,read(CACHE/'run_state.json',{}));self.library_batch=data['batch_id']
        self.tree.delete(*self.tree.get_children())
        labels={'waiting_edit':'CHỜ CHỈNH','completed':'done','done':'done','running':'đang xử lý','prepared':'sẵn sàng','failed':'lỗi'}
        names={j['id']:j.get('label') for j in self.queue.get('jobs',[])}
        waiting=self.waiting_video()
        for book_id,book in data['books'].items():
            for v in book['videos']:
                if v['id']==waiting:v['status']='waiting_edit'
            parent=self.tree.insert('','end',iid='book:'+book_id,text=book['title'],open=True)
            for v in book['videos']:
                self.tree.insert(parent,'end',iid='video:'+v['id'],text=f"{names.get(v['id']) or v['label']} · {labels.get(v['status'],v['status'])}")
        if not data['books']:self.tree.insert('','end',text='Batch không còn video')

    def toggle_panels(self):
        if self.deleting:return
        old_left,old_top,_,_=self.main_view()
        old_x,old_y=self.root.winfo_x(),self.root.winfo_y()
        if self.panels_visible:
            self.library_was_open=self.library_open
            if self.library_open:self.toggle_library()
            self.panels_visible=False
        else:
            self.panels_visible=True
        new_left,new_top,_,_=self.main_view()
        # Keep Play at the same physical desktop position while the viewport crops.
        self.place_main(old_x+new_left-old_left,old_y+new_top-old_top)
        self.root.update_idletasks()
        self.animate(schedule=False)
        if self.panels_visible and self.library_was_open:self.toggle_library()
        self.save_ui()

    def save_ui(self):
        config=read(CACHE/'ui.json',{})
        if not isinstance(config,dict):config={}
        config.update(x=self.root.winfo_x(),y=self.root.winfo_y(),panels_visible=self.panels_visible,
                      main_viewport_version=MAIN_VIEWPORT_VERSION)
        if self.batch_position is not None:
            config['batch']={'x':int(self.batch_position[0]),'y':int(self.batch_position[1]),'width':int(self.batch_size[0]),'height':int(self.batch_size[1])}
        write(CACHE/'ui.json',config)

    def set_batch_geometry(self,width,height,x=None,y=None,save=False):
        sw,sh=self.root.winfo_screenwidth(),self.root.winfo_screenheight()
        width=max(min(BATCH_MIN_WIDTH,sw),min(int(width),sw))
        height=max(min(BATCH_MIN_HEIGHT,sh),min(int(height),sh))
        if x is None:x=self.batch_window.winfo_x()
        if y is None:y=self.batch_window.winfo_y()
        x,y=screen_clamp(x,y,width,height,sw,sh)
        self.batch_size=(width,height)
        self.batch_position=(x,y)
        self.batch_window.geometry(f'{width}x{height}{x:+d}{y:+d}')
        if save:self.save_ui()

    def batch_zoom(self,step):
        width,height=self.batch_size
        self.set_batch_geometry(width+120*step,height+80*step,save=True)

    def batch_resize_press(self,event):
        self.batch_resize_origin=(event.x_root,event.y_root,self.batch_window.winfo_width(),self.batch_window.winfo_height())

    def batch_resize_drag(self,event):
        if self.batch_resize_origin is None:return
        x,y,w,h=self.batch_resize_origin
        self.set_batch_geometry(w+event.x_root-x,h+event.y_root-y)

    def batch_resize_release(self,event):
        if self.batch_resize_origin is None:return
        self.batch_resize_origin=None
        self.save_ui()

    def batch_press(self,event):
        self.batch_drag_origin=(event.x_root-self.batch_window.winfo_x(),event.y_root-self.batch_window.winfo_y())

    def batch_drag(self,event):
        if self.batch_drag_origin:
            x=event.x_root-self.batch_drag_origin[0];y=event.y_root-self.batch_drag_origin[1]
            self.set_batch_geometry(*self.batch_size,x,y)

    def batch_release(self,event):
        self.batch_position=(self.batch_window.winfo_x(),self.batch_window.winfo_y());self.batch_drag_origin=None
        self.save_ui()

    def toggle_library(self):
        if self.deleting or not self.panels_visible:return
        self.library_open=not self.library_open
        if self.library_open:
            self.refresh_library()
            from window_chrome import center
            width,height,x,y=center(self.batch_window,*self.batch_size,self.root)
            self.batch_size=(width,height);self.batch_position=(x,y)
            self.batch_window.deiconify();self.batch_window.lift()
        else:
            self.batch_window.withdraw()
        self.save_ui()

    def delete_videos(self):
        from tkinter import messagebox
        if self.deleting:return
        ids=set()
        for item in self.tree.selection():
            if item.startswith('video:'):ids.add(item[6:])
            elif item.startswith('book:'):ids.update(i[6:] for i in self.tree.get_children(item))
        ids&={j['id'] for j in self.queue.get('jobs',[]) if not j.get('preview')}
        if not ids:return
        self.dialog_open=True
        approved=messagebox.askyesno('Dọn kết quả đã chọn',f'Dọn kết quả tool đã tạo cho {len(ids)} video được chọn?\n\nXóa video, crop do tool cắt, giọng đọc, phụ đề/timeline và cache riêng. Giữ mọi dữ liệu sơ chế: nguồn nhập, tóm tắt, kịch bản, job/execute JSON và kế hoạch crop/keyframe. INPUT/DONE và các bộ không chọn giữ nguyên.\n\nBấm Bắt đầu sau đó sẽ xử lý lại các video này. Nếu đang chạy, tool sẽ lưu tiến độ và dừng trước khi dọn.',parent=self.root)
        self.dialog_open=False
        if not approved:return
        self.begin_cleanup(sorted(ids),self.library_batch)

    def begin_cleanup(self,ids,target_batch,reset_to_idle=False):
        from tkinter import messagebox
        self.deleting=True;self.delete_button.configure(state='disabled')
        write(CACHE/'control.json',{'paused':True,'stop':True})
        def stopped():
            if self.alive():self.root.after(200,stopped);return
            result={}
            def work():
                try:result['count']=video_library.remove_selected(ROOT,target_batch,sorted(ids),reset_to_idle=reset_to_idle)
                except Exception as exc:
                    result['error']=str(exc)
                    (CACHE/'reset-error.log').write_text(traceback.format_exc(),encoding='utf-8')
                    from task_protocol import log
                    log(ROOT,'video_reset_failed',error=str(exc),traceback=traceback.format_exc())
            thread=threading.Thread(target=work,daemon=False);thread.start()
            def finished():
                if thread.is_alive():self.root.after(100,finished);return
                self.deleting=False;self.delete_button.configure(state='normal');self.refresh_library()
                if 'error' in result:messagebox.showerror('Chưa dọn xong',result['error']+'\nChọn lại cùng danh sách để tiếp tục.',parent=self.root)
            self.root.after(100,finished)
        stopped()

    def resolve_conflict(self,force=False):
        if self.closing or self.dialog_open or self.deleting:return False
        choices=read(CACHE/'archive_choices.json',{})
        active_batch=read(ROOT/'input/000_system/history.json',{}).get('batch_id')
        pending=[c for c in read(CACHE/'archive_conflicts.json',{'items':[]})['items'] if c.get('batch_id')==active_batch and choices.get(c['id']) not in ['keep_input','keep_done'] and Path(c['input']).exists()]
        if not pending:return False
        item=pending[0]
        if item['id'] in self.shown_conflicts and not force:return True
        from tkinter import messagebox
        self.dialog_open=True;self.shown_conflicts.add(item['id'])
        warning='\nLưu ý: bộ tệp DONE đang thiếu HTML hoặc _files.' if not item.get('done_complete',True) else ''
        answer=messagebox.askyesnocancel('File trùng trong DONE',f"{item['title']}\n\n{item['name']}{warning}\n\nCó: giữ bản INPUT, thay bản DONE.\nKhông: giữ bản DONE, bỏ bản INPUT.\nHủy: để lại, quyết định sau.\n\nChỉ chuyển cả mẻ sau khi chốt tất cả lựa chọn.\nBản bỏ được giữ dự phòng trong cache.",parent=self.root)
        self.dialog_open=False
        if answer is not None:
            choices[item['id']]='keep_input' if answer else 'keep_done';write(CACHE/'archive_choices.json',choices)
            def resume_archive():
                if self.closing:return
                if self.alive():self.root.after(250,resume_archive)
                else:self.toggle()
            self.root.after(100,resume_archive)
        return True

    def animate(self,schedule=True):
        if self.closing:return
        delay=70
        try:
            self.animate_frame()
            self.animation_error_signature=None
        except (OSError,ValueError,KeyError,TypeError,tk.TclError) as exc:
            signature=(type(exc).__name__,str(exc))
            if getattr(self,'animation_error_signature',None)!=signature:
                self.animation_error_signature=signature
                self.callback_exception(*sys.exc_info())
            delay=450
        finally:
            if not self.closing and schedule:
                try:self.root.after(delay,self.animate)
                except tk.TclError:pass

    def close(self,after_close=None):
        if getattr(self,'data_move_active',False):
            self.message='Đang chuyển INPUT/OUTPUT; chờ hoàn tất trước khi đóng.'
            return
        if self.deleting:self.root.after(200,lambda:self.close(after_close));return
        self.cancel_hold()
        self.closing=True;self.save_ui();write(CACHE/'control.json',{'paused':True,'stop':True})
        deadline=time.monotonic()+5
        def finish():
            if self.alive() and time.monotonic()<deadline:self.root.after(100,finish)
            else:
                if self.taskbar:
                    from ctypes import wintypes
                    ctypes.WINFUNCTYPE(ctypes.c_long,ctypes.c_void_p,wintypes.HWND)(self.taskbar_vtable[5])(self.taskbar,self.hwnd)
                    ctypes.WINFUNCTYPE(ctypes.c_ulong,ctypes.c_void_p)(self.taskbar_vtable[2])(self.taskbar)
                    self.taskbar=None
                self.root.destroy()
                if after_close:after_close()
        finish()

    def animate_frame(self):
        # Read external state BEFORE clearing the transparent canvas. A transient
        # invalid JSON/IO failure must retain the last visible frame and retry.
        active=self.alive();paused=read(CACHE/'control.json',{}).get('paused',False) and active
        state=visual_state(self.state,self.queue,active,paused)
        c=self.canvas;c.delete('all');self.phase+=3
        key=state+('-pressed' if self.pressed=='play' else '')
        c.create_image(216,104,image=self.faces[key])
        # Four compact controls; visibility sits immediately below the drag grip.
        for top,kind in [(8,'drag'),(36,'panels'),(64,'minimize'),(92,'close')]:
            c.create_rectangle(282,top+2,308,top+22,fill='#061520',outline='')
            c.create_rectangle(282,top,308,top+20,fill='#294657' if self.hover==kind else '#172c3b',outline='#33505e')
            c.create_line(285,top+1,305,top+1,fill='#4d6674')
        for x in [292,298]:
            for y in [13,18,23]:c.create_oval(x-1,y-1,x+1,y+1,fill='#a0bac8',outline='')
        c.create_oval(288,42,302,50,outline='#d5efff',width=1)
        c.create_oval(293,43,297,49,fill='#d5efff',outline='')
        if not self.panels_visible:c.create_line(288,52,302,40,fill='#8b9fbc',width=2)
        c.create_line(289,74,301,74,fill='#d1e2ea',width=2)
        color='#ff7979' if self.hover=='close' else '#c1d3df'
        c.create_line(290,98,300,108,fill=color,width=2);c.create_line(300,98,290,108,fill=color,width=2)
        if self.panels_visible:
            label='ĐANG DỌN KẾT QUẢ…' if self.deleting else status_line(self.state,self.queue,paused)
            if self.hold_started is not None:label=f'GIỮ {max(1,5-int(time.monotonic()-self.hold_started))}s ĐỂ RESET MẺ'
            label=label.rsplit('·',1)[0].strip() if self.hold_started is None and not self.deleting else label
            self.status_item=c.create_text(36,14,text=label,font=('Consolas',9,'bold'),fill='#d5efff',anchor='nw',width=102,tags='panels')
            count_y=c.bbox(self.status_item)[3]+3
            jobs=ready_jobs(self.queue);total=len(jobs)
            position=exported_count(self.state,self.queue)
            counter=c.create_text(138,count_y,text=f'{position}/{total}',font=('Consolas',13,'bold'),fill='#c8fbff',anchor='ne',justify='right',width=102,tags='panels')
            panel_end=c.bbox(counter)[3]+7
            bg=c.create_polygon(28,6,138,6,146,14,146,panel_end,36,panel_end,28,panel_end-8,fill='#0b0f1d',outline='#293e57',tags='panels')
            c.tag_lower(bg)
            c.create_line(34,8,78,8,fill='#75d7f3',width=2,tags='panels')
            c.create_line(96,panel_end-2,140,panel_end-2,fill='#75d7f3',width=2,tags='panels')
            fraction,eta=video_progress(self.state,self.queue,render_seconds=getattr(self,'render_eta',None),render_fraction=(getattr(self,'render_stats',None) or {}).get('fraction'))
            bottom=panel_end+5
            c.create_rectangle(65,bottom+4,141,bottom+10,fill='#173a49',outline='',tags='panels')
            if fraction:c.create_rectangle(65,bottom+4,65+76*fraction,bottom+10,fill='#75d7f3',outline='',tags='panels')
            # A binary alpha mask avoids magenta color-key fringing on tiny text.
            eta_key=(eta,'#d5efff')
            if getattr(self,'eta_bitmap_key',None)!=eta_key:
                font=ImageFont.truetype(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/consolab.ttf'),9)
                box=font.getbbox(eta);mask=Image.new('1',(max(1,box[2]-box[0]),max(1,box[3]-box[1])))
                ImageDraw.Draw(mask).text((-box[0],-box[1]),eta,font=font,fill=1)
                bitmap=Image.new('RGBA',mask.size,(160,245,255,0));bitmap.putalpha(mask.convert('L'))
                self.eta_bitmap=ImageTk.PhotoImage(bitmap);self.eta_bitmap_key=eta_key
            c.create_image(141,bottom+18,image=self.eta_bitmap,anchor='e',tags='panels')
            step_text=video_step_counter(self.state,self.queue)
            if getattr(self,'step_bitmap_key',None)!=step_text:
                font=ImageFont.truetype(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/consolab.ttf'),9)
                box=font.getbbox(step_text);mask=Image.new('1',(max(1,box[2]-box[0]),max(1,box[3]-box[1])))
                ImageDraw.Draw(mask).text((-box[0],-box[1]),step_text,font=font,fill=1)
                bitmap=Image.new('RGBA',mask.size,(160,245,255,0));bitmap.putalpha(mask.convert('L'))
                self.step_bitmap=ImageTk.PhotoImage(bitmap);self.step_bitmap_key=step_text
            c.create_image(60,bottom+7,image=self.step_bitmap,anchor='e',tags='panels')
            c.create_rectangle(157,174,275,198,fill='#102f40',outline='#293e57',tags='panels')
            c.create_text(165,179,text=('▴' if self.library_open else '▾')+' BATCH',anchor='nw',font=('Consolas',10,'bold'),fill='#d5efff',tags='panels')
        left,top,_,_=self.main_view()
        if left or top:c.move('all',-left,-top)


if __name__=='__main__':
    if '--runtime-check' in sys.argv:
        try:
            # Bootstrap-compatible: old updaters accept only program files.
            # The signed program payload carries the matching document bundle.
            from process_update import install_embedded
            install_embedded(ROOT)
            try:
                from shortcut_theme import refresh_existing
                refresh_existing(ROOT.parent)
            except Exception as exc:
                write(CACHE/'shortcut-warning.json',{'warning':str(exc)})
            from native_tools import environment
            environment(ROOT)
            from manual_packages import bind_inventory
            inventory_module=bind_inventory(ROOT)
            if inventory_module.ROOT!=ROOT:raise RuntimeError('Inventory workspace khác thư mục EXE')
            write(CACHE/'runtime-check.json',{'status':'PASS','root':str(ROOT),'inventory_root':str(inventory_module.ROOT),'frozen':bool(getattr(sys,'frozen',False))})
        except Exception as exc:
            write(CACHE/'runtime-check.json',{'status':'FAIL','root':str(ROOT),'error':str(exc),'traceback':traceback.format_exc()})
            raise SystemExit(1)
        raise SystemExit(0)
    app=App()
    if '--smoke' in sys.argv:faulthandler.cancel_dump_traceback_later();startup_trace.close()
    app.root.mainloop()
    if '--smoke' in sys.argv and app.callback_error:raise SystemExit(1)
