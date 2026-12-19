"""Quiet sci-fi system panels shared by the application's windows."""
import tkinter as tk
from tkinter import ttk,messagebox

BG='#0b0f1d';PANEL='#11182b';CONTROL='#17243b';FG='#d5efff';ACCENT='#75d7f3';MUTED='#8b9fbc'

def apply(root):
    root.option_add('*Font',('Consolas',10))
    root.option_add('*Button.background',CONTROL);root.option_add('*Button.foreground',FG)
    root.option_add('*Entry.background','#0d1425');root.option_add('*Entry.foreground',FG)
    root.option_add('*insertBackground',ACCENT)
    style=ttk.Style(root);style.theme_use('clam')
    for name in ('Neon.Vertical.TScrollbar','Vertical.TScrollbar'):
        style.configure(name,background='#25405b',troughcolor=BG,arrowcolor=MUTED,bordercolor=BG,lightcolor=BG,darkcolor=BG,gripcount=0,width=10,arrowsize=10)
        style.map(name,background=[('active','#4b7794'),('pressed',ACCENT)])
    style.configure('Neon.TCombobox',fieldbackground=PANEL,foreground=FG,background=CONTROL,arrowcolor=ACCENT,bordercolor='#293c54',lightcolor='#293c54',darkcolor='#293c54')
    style.map('Neon.TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)])
    root.option_add('*TCombobox*Listbox.background',PANEL);root.option_add('*TCombobox*Listbox.foreground',FG)

def decorate(top,frame):
    top.attributes('-alpha',.985)
    # Corner marks are decorative only, and do not consume layout space.
    for relx,rely,anchor,points in ((0,0,'nw',(0,15,0,0,24,0)),(1,1,'se',(0,17,25,17,25,0))):
        corner=tk.Canvas(frame,width=26,height=18,bg=BG,highlightthickness=0)
        corner.place(relx=relx,rely=rely,anchor=anchor)
        corner.create_line(*points,fill=ACCENT,width=1)
        corner.create_line(3,16,12,16,fill='#8874cc',width=1)

def create_dialog(parent,kind,title,message,choices=None,cancel=None):
    from window_chrome import center,draggable
    if choices is None:
        if kind in {'askyesno','askyesnocancel','askokcancel','askretrycancel'}:
            choices=[('CÓ' if kind.startswith('askyes') else 'TIẾP TỤC',True),('KHÔNG' if kind.startswith('askyes') else 'HỦY',False)]
            if kind=='askyesnocancel':choices.append(('HỦY',None))
        else:choices=[('ĐÓNG','ok')]
        cancel=None if kind=='askyesnocancel' else (False if kind.startswith('ask') else 'ok')
    top=tk.Toplevel(parent);top.withdraw();top.title(title or 'Manhua Factory')
    top.overrideredirect(True);top.transient(parent);top.attributes('-topmost',True);top.configure(bg=BG)
    result={'value':cancel}
    def choose(value):
        result['value']=value
        if top.winfo_exists():top.destroy()
    frame=tk.Frame(top,bg=BG,highlightthickness=1,highlightbackground='#35516c');frame.pack(fill='both',expand=True)
    header=tk.Frame(frame,bg=PANEL,name='header');header.pack(fill='x')
    tk.Button(header,text='×',name='close',command=lambda:choose(cancel),bg=PANEL,fg=FG,relief='flat',font=('Consolas',12,'bold'),width=3).pack(side='right')
    title_label=tk.Label(header,text=(title or 'Manhua Factory').upper(),bg=PANEL,fg=FG,font=('Consolas',11,'bold'),padx=15,pady=13,anchor='w',name='title')
    title_label.pack(side='left',fill='x',expand=True)
    tk.Frame(frame,height=1,bg='#47647a').pack(fill='x',padx=12)
    # Reserve actions first; long messages scroll instead of hiding controls.
    row=tk.Frame(frame,bg=BG,name='actions');row.pack(side='bottom',fill='x',padx=14,pady=12)
    buttons=[]
    for label,value in choices:
        item=tk.Button(row,text=label,command=lambda value=value:choose(value),bg=CONTROL,fg=FG,activebackground='#25445d',activeforeground='#eafaff',relief='flat',font=('Consolas',10,'bold'),padx=15,pady=7)
        item.pack(side='right',padx=5);buttons.append(item)
    body=tk.Frame(frame,bg=BG,name='body');body.pack(fill='both',expand=True)
    scroll=ttk.Scrollbar(body,orient='vertical');scroll.pack(side='right',fill='y')
    text=tk.Text(body,bg=BG,fg=FG,font=('Consolas',10),wrap='word',relief='flat',highlightthickness=0,height=5,padx=15,pady=14,yscrollcommand=scroll.set)
    text.pack(fill='both',expand=True);text.insert('1.0',message or '');text.configure(state='disabled');scroll.configure(command=text.yview)
    draggable(top,header,title_label)
    def cancel_dialog(event=None):choose(cancel);return 'break'
    top.protocol('WM_DELETE_WINDOW',cancel_dialog);top.bind('<Escape>',cancel_dialog);top.bind('<Alt-F4>',cancel_dialog)
    def enter(event):
        focused=top.focus_get()
        if isinstance(focused,tk.Button):focused.invoke()
        return 'break'
    top.bind('<Return>',enter)
    decorate(top,frame);top.update_idletasks()
    center(top,max(560,row.winfo_reqwidth()+30),max(300,header.winfo_reqheight()+row.winfo_reqheight()+150),parent)
    top._dialog_buttons=buttons;top._dialog_cancel=cancel_dialog;top._dialog_title=title_label
    top.deiconify()
    return top,result

def show_dialog(parent,kind,title,message,choices=None,cancel=None):
    from window_chrome import restore
    restore(parent.winfo_toplevel())
    previous_grab=parent.grab_current();previous_focus=parent.focus_get()
    top,result=create_dialog(parent,kind,title,message,choices,cancel)
    lowered=[];owner=parent._root()
    # The borderless main widget must never cover a modal that owns the grab.
    for window in [owner,*owner.winfo_children()]:
        if window is top or not isinstance(window,(tk.Tk,tk.Toplevel)):continue
        if window.winfo_ismapped() and bool(window.attributes('-topmost')):
            lowered.append(window);window.attributes('-topmost',False)
    try:
        top.update_idletasks();top.lift();top.grab_set();top.focus_force()
        top._dialog_buttons[-1].focus_set()
        parent.wait_window(top)
    finally:
        try:
            if top.winfo_exists():top.grab_release();top.destroy()
        except tk.TclError:pass
        for window in lowered:
            try:window.attributes('-topmost',True)
            except tk.TclError:pass
        if previous_grab:
            try:previous_grab.grab_set()
            except tk.TclError:pass
        if previous_focus:
            try:previous_focus.focus_set()
            except tk.TclError:pass
    return result['value']

def install_dialogs(root):
    for name in ('showinfo','showwarning','showerror','askyesno','askyesnocancel','askokcancel','askretrycancel'):
        setattr(messagebox,name,lambda title=None,message=None,_kind=name,**options:show_dialog(options.get('parent') or root,_kind,title,message))

