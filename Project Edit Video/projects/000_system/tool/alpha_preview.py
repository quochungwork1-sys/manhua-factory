"""Per-pixel-alpha preview surface. Never rasterize text against a color key."""
import ctypes,math,os,sys,tkinter as tk
from collections import deque
from ctypes import wintypes as w
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont


def premultiplied_bgra(image):
    r,g,b,a=image.convert('RGBA').split()
    from PIL import ImageChops
    return Image.merge('RGBA',(ImageChops.multiply(b,a),ImageChops.multiply(g,a),ImageChops.multiply(r,a),a)).tobytes()


class Layer:
    """Owned nonactivating HWND; mouse input is routed back to the Tk canvas."""
    instances={}
    callback=None
    def __init__(self,canvas):
        self.events=deque();self.canvas=canvas;self.user=ctypes.windll.user32;self.gdi=ctypes.windll.gdi32
        u=self.user;g=self.gdi;ptr=ctypes.c_void_p;long=ctypes.c_ssize_t
        u.DefWindowProcW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM];u.DefWindowProcW.restype=long
        u.CreateWindowExW.argtypes=[w.DWORD,w.LPCWSTR,w.LPCWSTR,w.DWORD,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,w.HWND,w.HMENU,w.HINSTANCE,ptr];u.CreateWindowExW.restype=w.HWND
        u.DestroyWindow.argtypes=[w.HWND];u.ShowWindow.argtypes=[w.HWND,ctypes.c_int]
        u.SetCapture.argtypes=[w.HWND];u.SetCapture.restype=w.HWND
        u.GetDC.argtypes=[w.HWND];u.GetDC.restype=w.HDC;u.ReleaseDC.argtypes=[w.HWND,w.HDC]
        g.CreateCompatibleDC.argtypes=[w.HDC];g.CreateCompatibleDC.restype=w.HDC
        g.SelectObject.argtypes=[w.HDC,w.HGDIOBJ];g.SelectObject.restype=w.HGDIOBJ
        g.DeleteObject.argtypes=[w.HGDIOBJ];g.DeleteDC.argtypes=[w.HDC]
        g.CreateDIBSection.argtypes=[w.HDC,ptr,w.UINT,ctypes.POINTER(ptr),w.HANDLE,w.DWORD];g.CreateDIBSection.restype=w.HBITMAP
        u.UpdateLayeredWindow.argtypes=[w.HWND,w.HDC,ptr,ptr,w.HDC,ptr,w.DWORD,ptr,w.DWORD]
        from window_chrome import hwnd
        self.owner=hwnd(canvas.winfo_toplevel())
        if Layer.callback is None:
            proc=ctypes.WINFUNCTYPE(long,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
            @proc
            def dispatch(handle,msg,wp,lp):
                instance=Layer.instances.get(handle)
                if instance:
                    if msg==0x21:return 3 # MA_NOACTIVATE
                    events={0x201:'<ButtonPress-1>',0x202:'<ButtonRelease-1>',0x200:'<B1-Motion>' if wp&1 else '<Motion>'}
                    if msg in events:
                        x=ctypes.c_short(lp&65535).value;y=ctypes.c_short((lp>>16)&65535).value
                        if msg==0x201:instance.user.SetCapture(handle)
                        if msg==0x202:instance.user.ReleaseCapture()
                        instance.events.append((events[msg],x,y))
                        return 0
                return u.DefWindowProcW(handle,msg,wp,lp)
            class Class(ctypes.Structure):
                _fields_=[('style',w.UINT),('proc',proc),('extra',ctypes.c_int),('window_extra',ctypes.c_int),('instance',w.HINSTANCE),('icon',w.HICON),('cursor',w.HANDLE),('brush',w.HBRUSH),('menu',w.LPCWSTR),('name',w.LPCWSTR)]
            Layer.callback=dispatch;Layer.class_name='ManhuaAlphaPreview'+str(os.getpid())
            wc=Class();wc.proc=dispatch;wc.name=Layer.class_name
            u.RegisterClassW.argtypes=[ctypes.POINTER(Class)]
            if not u.RegisterClassW(ctypes.byref(wc)):raise ctypes.WinError()
        self.handle=u.CreateWindowExW(0x08080080,Layer.class_name,'',0x80000000,0,0,1,1,self.owner,None,None,None)
        if not self.handle:raise ctypes.WinError()
        Layer.instances[self.handle]=self
        self.pump_id=canvas.after(16,self.pump)
    def pump(self):
        while self.events:
            event,x,y=self.events.popleft()
            self.canvas.event_generate(event,x=x,y=y,rootx=self.canvas.winfo_rootx()+x,rooty=self.canvas.winfo_rooty()+y,when='tail')
        self.pump_id=self.canvas.after(16,self.pump)
    def show(self,image):
        if not self.canvas.winfo_viewable():self.user.ShowWindow(self.handle,0);return
        class Header(ctypes.Structure):
            _fields_=[('size',w.DWORD),('width',w.LONG),('height',w.LONG),('planes',w.WORD),('bits',w.WORD),('compression',w.DWORD),('bytes',w.DWORD),('x',w.LONG),('y',w.LONG),('used',w.DWORD),('important',w.DWORD)]
        width,height=image.size;header=Header(ctypes.sizeof(Header),width,-height,1,32,0,0,0,0,0,0)
        screen=self.user.GetDC(None);dc=self.gdi.CreateCompatibleDC(screen);bits=ctypes.c_void_p()
        bitmap=self.gdi.CreateDIBSection(screen,ctypes.byref(header),0,ctypes.byref(bits),None,0)
        if not bitmap:self.gdi.DeleteDC(dc);self.user.ReleaseDC(None,screen);raise ctypes.WinError()
        old=self.gdi.SelectObject(dc,bitmap)
        try:
            data=premultiplied_bgra(image);ctypes.memmove(bits,data,len(data))
            point=w.POINT(self.canvas.winfo_rootx(),self.canvas.winfo_rooty());size=w.SIZE(width,height);zero=w.POINT(0,0)
            blend=(ctypes.c_ubyte*4)(0,0,255,1)
            if not self.user.UpdateLayeredWindow(self.handle,screen,ctypes.byref(point),ctypes.byref(size),dc,ctypes.byref(zero),0,blend,2):raise ctypes.WinError()
            self.user.ShowWindow(self.handle,4)
        finally:
            self.gdi.SelectObject(dc,old);self.gdi.DeleteObject(bitmap);self.gdi.DeleteDC(dc);self.user.ReleaseDC(None,screen)
    def close(self):
        if self.pump_id:self.canvas.after_cancel(self.pump_id);self.pump_id=None
        if self.handle:Layer.instances.pop(self.handle,None);self.user.DestroyWindow(self.handle);self.handle=None


class AlphaCanvas(tk.Canvas):
    """Canvas drawing subset rasterized to RGBA; embedded coordinate entries stay native."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.scene={};self.order=[];self.pending=None;self.layer=None;self.fonts={}
        self.bind('<Destroy>',self._destroy,add='+')
        self.winfo_toplevel().bind('<Configure>',lambda e:self._schedule(),add='+')
        self.winfo_toplevel().bind('<Map>',lambda e:self._schedule(),add='+')
        self.winfo_toplevel().bind('<Unmap>',lambda e:self.layer.user.ShowWindow(self.layer.handle,0) if self.layer and e.widget==self.winfo_toplevel() else None,add='+')
    def _destroy(self,event):
        if event.widget is not self:return
        if self.pending:self.after_cancel(self.pending);self.pending=None
        if self.layer:self.layer.close()
    def _schedule(self):
        if self.pending is None and self.winfo_exists():self.pending=self.after_idle(self._flush)
    def _record(self,kind,args,kw):
        visible=dict(kw);hidden=dict(kw);hidden['state']='hidden'
        ident=getattr(super(), 'create_'+kind)(*args,**hidden)
        self.scene[ident]=(kind,list(args),visible);self.order.append(ident);self._schedule();return ident
    def create_line(self,*a,**kw):return self._record('line',a,kw)
    def create_rectangle(self,*a,**kw):return self._record('rectangle',a,kw)
    def create_polygon(self,*a,**kw):return self._record('polygon',a,kw)
    def create_oval(self,*a,**kw):return self._record('oval',a,kw)
    def create_arc(self,*a,**kw):return self._record('arc',a,kw)
    def create_text(self,*a,**kw):return self._record('text',a,kw)
    def create_rgba_image(self,x,y,image,tags):
        ident=super().create_image(x,y,state='hidden',tags=tags)
        self.scene[ident]=('rgba',[x,y],{'image':image.copy(),'tags':tags});self.order.append(ident);self._schedule();return ident
    def delete(self,*tags):
        for tag in tags:
            for ident in self.find_withtag(tag):
                self.scene.pop(ident,None)
                if ident in self.order:self.order.remove(ident)
        super().delete(*tags);self._schedule()
    def coords(self,tag,*args):
        result=super().coords(tag,*args)
        if args:
            for ident in self.find_withtag(tag):
                if ident in self.scene:
                    kind,old,kw=self.scene[ident];self.scene[ident]=(kind,list(args),kw)
            self._schedule()
        return result
    def tag_raise(self,tag,*args):
        super().tag_raise(tag,*args)
        for ident in self.find_withtag(tag):
            if ident in self.order:self.order.remove(ident);self.order.append(ident)
        self._schedule()
    def tag_lower(self,tag,*args):
        super().tag_lower(tag,*args)
        for ident in reversed(self.find_withtag(tag)):
            if ident in self.order:self.order.remove(ident);self.order.insert(0,ident)
        self._schedule()
    def _font(self,spec,scale):
        family,size,*style=spec;pixels=round(abs(size)*(self.winfo_fpixels('1p') if size>0 else 1)*scale)
        key=(family,pixels,tuple(style))
        if key not in self.fonts:
            filename='consolab.ttf' if 'bold' in style else 'consola.ttf'
            self.fonts[key]=ImageFont.truetype(str(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/filename),max(1,pixels))
        return self.fonts[key]
    def raster(self):
        scale=2;width=max(1,self.winfo_width());height=max(1,self.winfo_height())
        image=Image.new('RGBA',(width*scale,height*scale));draw=ImageDraw.Draw(image)
        for ident in self.order:
            kind,coords,kw=self.scene[ident];points=[round(v*scale) for v in coords];fill=kw.get('fill') or None;outline=kw.get('outline') or None;thickness=max(1,round(kw.get('width',1)*scale))
            if kind=='rgba':
                rgba=kw['image'].resize((kw['image'].width*scale,kw['image'].height*scale),Image.Resampling.LANCZOS);image.alpha_composite(rgba,(points[0],points[1]));continue
            if kind=='text':
                anchor={'w':'lm','e':'rm','nw':'lt','ne':'rt'}.get(kw.get('anchor'),'mm')
                draw.text(tuple(points),kw.get('text',''),font=self._font(kw.get('font',('Consolas',9)),scale),fill=fill,anchor=anchor);continue
            if kind=='line':draw.line(list(zip(points[::2],points[1::2])),fill=fill,width=thickness,joint='curve')
            elif kind=='polygon':draw.polygon(list(zip(points[::2],points[1::2])),fill=fill,outline=outline,width=thickness)
            elif kind=='rectangle':draw.rectangle(points,fill=fill,outline=outline,width=thickness)
            elif kind=='oval':draw.ellipse(points,fill=fill,outline=outline,width=thickness)
            elif kind=='arc':
                start=kw.get('start',0);extent=kw.get('extent',90);draw.arc(points,start=-start-extent,end=-start,fill=outline,width=thickness)
        image=image.resize((width,height),Image.Resampling.LANCZOS)
        # A native Entry must receive clicks and render above the alpha surface.
        clear=ImageDraw.Draw(image)
        for ident in self.find_all():
            if self.type(ident)=='window':
                box=self.bbox(ident)
                if box:clear.rectangle(box,fill=(0,0,0,0))
        return image
    def _flush(self):
        self.pending=None
        if not self.winfo_exists():return
        if self.layer is None:self.layer=Layer(self)
        self.layer.show(self.raster())


PreviewCanvas=AlphaCanvas if sys.platform=='win32' else tk.Canvas
