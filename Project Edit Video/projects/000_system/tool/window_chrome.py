"""Work-area placement and draggable custom chrome for the tool's own windows."""
import ctypes,sys
from ctypes import wintypes as w

def fit(width,height,x,y,area,margin=10):
    left,top,right,bottom=area
    margin=min(margin,max(0,(right-left-1)//2),max(0,(bottom-top-1)//2))
    width=max(1,min(int(width),right-left-2*margin))
    height=max(1,min(int(height),bottom-top-2*margin))
    return width,height,max(left+margin,min(int(x),right-margin-width)),max(top+margin,min(int(y),bottom-margin-height))

def fixed_style(style):
    return style & ~(0x00010000|0x00040000)  # WS_MAXIMIZEBOX / WS_THICKFRAME

def hwnd(top):
    user=ctypes.windll.user32
    user.GetAncestor.argtypes=[w.HWND,w.UINT];user.GetAncestor.restype=w.HWND
    return user.GetAncestor(top.winfo_id(),2) or top.winfo_id()

def work_area(top):
    if sys.platform=='win32':
        class Monitor(ctypes.Structure):
            _fields_=[('size',w.DWORD),('monitor',w.RECT),('work',w.RECT),('flags',w.DWORD)]
        user=ctypes.windll.user32
        user.MonitorFromWindow.argtypes=[w.HWND,w.DWORD];user.MonitorFromWindow.restype=w.HANDLE
        user.GetMonitorInfoW.argtypes=[w.HANDLE,ctypes.POINTER(Monitor)]
        info=Monitor();info.size=ctypes.sizeof(info)
        if user.GetMonitorInfoW(user.MonitorFromWindow(hwnd(top),2),ctypes.byref(info)):
            a=info.work;return a.left,a.top,a.right,a.bottom
    return 0,0,top.winfo_screenwidth(),top.winfo_screenheight()

def place(top,width,height,x,y,area=None):
    width,height,x,y=fit(width,height,x,y,area or work_area(top))
    top.geometry(f'{width}x{height}+{max(0,x)}+{max(0,y)}')
    top.update_idletasks()
    if sys.platform=='win32':
        user=ctypes.windll.user32
        user.SetWindowPos.argtypes=[w.HWND,w.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.UINT]
        user.SetWindowPos(hwnd(top),None,x,y,width,height,0x0014)  # no activate / no Z-order
    return width,height,x,y

def draggable(top,*widgets):
    offset={}
    def press(event):
        if bool(top.attributes('-fullscreen')):return
        offset.update(x=event.x_root-top.winfo_x(),y=event.y_root-top.winfo_y())
    def move(event):
        if offset:place(top,top.winfo_width(),top.winfo_height(),event.x_root-offset['x'],event.y_root-offset['y'])
    def release(event):offset.clear()
    for widget in widgets:
        widget.configure(cursor='fleur')
        widget.bind('<ButtonPress-1>',press);widget.bind('<B1-Motion>',move);widget.bind('<ButtonRelease-1>',release)

def center(top,width,height,parent=None):
    area=work_area(parent or top)
    left,up,right,bottom=area
    return place(top,width,height,(left+right-width)//2,(up+bottom-height)//2,area)

def restore(top):
    if sys.platform=='win32':
        user=ctypes.windll.user32
        user.IsIconic.argtypes=[w.HWND];user.ShowWindow.argtypes=[w.HWND,ctypes.c_int]
        if user.IsIconic(hwnd(top)):user.ShowWindow(hwnd(top),9)
