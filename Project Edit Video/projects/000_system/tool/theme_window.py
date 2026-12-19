"""Batch-themed caption designer with a real libass video preview."""
import colorsys,json,math,os,queue,shutil,subprocess,sys,tempfile,threading,time
from pathlib import Path
import tkinter as tk
from tkinter import ttk,font as tkfont
from PIL import Image,ImageTk,ImageDraw
from settings_windows import window,button,BG,HEADER,FG,CYAN,app_settings_root
from storage import read,update

def caption_module(project):
    settings=read(project/'settings.json',{})
    scripts=Path(settings['skill_root'])/'scripts'
    if str(scripts) not in sys.path:sys.path.insert(0,str(scripts))
    import caption_theme
    return caption_theme

def color_wheel(app,current,selected):
    top,body=window(app,'theme_color_window','MÀU CHỮ  //  HSV',width=340,height=390)
    if top is None:return
    canvas=tk.Canvas(body,width=200,height=200,bg=BG,highlightthickness=0);canvas.pack(pady=4)
    rgb=tuple(int(current[i:i+2],16)/255 for i in (1,3,5));h,s,v=colorsys.rgb_to_hsv(*rgb)
    state={'h':h,'s':s};value=tk.DoubleVar(value=v);text=tk.StringVar(value=current)
    swatch=tk.Label(body,textvariable=text,bg=current,fg='#FFFFFF',font=('Consolas',11),pady=5);swatch.pack(fill='x')
    def draw():
        pixels=[]
        for y in range(200):
            for x in range(200):
                dx=(x-100)/96;dy=(y-100)/96;saturation=math.hypot(dx,dy)
                pixels.append(tuple(round(c*255) for c in colorsys.hsv_to_rgb(math.atan2(dy,dx)/(2*math.pi)%1,min(1,saturation),value.get())) if saturation<=1 else (7,28,41))
        image=Image.new('RGB',(200,200));image.putdata(pixels);canvas.photo=ImageTk.PhotoImage(image)
        canvas.delete('all');canvas.create_image(0,0,image=canvas.photo,anchor='nw')
        angle=state['h']*math.tau;px=100+96*state['s']*math.cos(angle);py=100+96*state['s']*math.sin(angle)
        canvas.create_oval(px-4,py-4,px+4,py+4,outline='white',width=2)
    def changed(redraw=False):
        color='#'+''.join(f'{round(c*255):02X}' for c in colorsys.hsv_to_rgb(state['h'],state['s'],value.get()))
        text.set(color);swatch.configure(bg=color)
        if redraw:draw()
    def pick(event):
        dx=(event.x-100)/96;dy=(event.y-100)/96;state.update(h=math.atan2(dy,dx)/math.tau%1,s=min(1,math.hypot(dx,dy)));changed(True)
    canvas.bind('<Button-1>',pick);canvas.bind('<B1-Motion>',pick)
    light=tk.Canvas(body,height=24,bg=BG,highlightthickness=0,cursor='hand2');light.pack(fill='x',pady=6)
    def luminance(event=None):
        if event is not None:value.set(max(0,min(1,(event.x-10)/max(1,light.winfo_width()-20))));changed(True)
        light.delete('all');width=max(40,light.winfo_width());x=10+value.get()*(width-20)
        light.create_line(10,12,width-10,12,fill='#233f53',width=5,capstyle='round');light.create_line(10,12,x,12,fill='#22b9cf',width=5,capstyle='round');light.create_oval(x-5,7,x+5,17,fill=FG,outline=CYAN)
    light.bind('<Button-1>',luminance);light.bind('<B1-Motion>',luminance);light.bind('<Configure>',lambda event:luminance())
    entry=tk.Entry(body,textvariable=text,bg=HEADER,fg=FG,insertbackground=FG,font=('Consolas',10));entry.pack(fill='x')
    row=tk.Frame(body,bg=BG);row.pack(fill='x')
    def accept():
        import re
        if re.fullmatch(r'#[0-9a-fA-F]{6}',text.get()):selected(text.get().upper());top.destroy()
    button(row,'CHỌN MÀU',accept);draw()

def show_theme(app):
    initial_units=max(18,min(40,(app.root.winfo_screenheight()-195)//16));preview_width=9*initial_units;preview_height=16*initial_units
    top,body=window(app,'theme_window','THEME  //  PHỤ ĐỀ',width=min(1030,app.root.winfo_screenwidth()-30),height=min(825,app.root.winfo_screenheight()-35))
    if top is None:return
    top.wm_attributes('-transparentcolor','#010203')
    project=app_settings_root(app);module=caption_module(project);settings=read(project/'settings.json',{})
    # Use the same profile values as the worker, including the Reset preset.
    profile=read(Path(settings['skill_root'])/'profiles/default.json',{})
    default_theme=module.from_profile(profile)
    values=module.normalize(settings.get('caption_theme') or default_theme)
    variables={k:tk.BooleanVar(value=v) if isinstance(v,bool) else tk.StringVar(value=str(v)) for k,v in values.items()}
    outer=tk.Frame(body,bg=BG);outer.pack(fill='both',expand=True)
    left=tk.Frame(outer,bg=BG,width=preview_width+20);left.pack(side='left',fill='y',padx=(0,18));left.pack_propagate(False)
    tk.Label(left,text='PREVIEW TRỰC TIẾP',bg=BG,fg=FG,font=('Consolas',9)).pack(anchor='w',pady=(0,8))
    from alpha_preview import PreviewCanvas
    preview=PreviewCanvas(left,width=preview_width,height=preview_height,bg='#010203',highlightbackground='#293e57',highlightthickness=0,bd=0,cursor='fleur');preview.pack()
    status=tk.StringVar(value='')
    status_label=tk.Label(left,textvariable=status,bg=BG,fg='#8b9fbc',wraplength=365,justify='left',font=('Consolas',9));status_label.pack(fill='x',pady=8)
    controls=tk.Frame(outer,bg=BG);controls.pack(side='left',fill='both',expand=True)
    top_row=tk.Frame(controls,bg=BG);top_row.pack(fill='x')
    preset=tk.StringVar(value='Mặc định hiện tại' if not settings.get('caption_theme') else 'Tùy chỉnh')
    style=ttk.Style(top);style.theme_use('clam');style.configure('Neon.TCombobox',fieldbackground=HEADER,foreground=FG,background='#17243b',arrowcolor=FG,bordercolor='#254557',lightcolor='#254557',darkcolor='#254557')
    style.map('Neon.TCombobox',fieldbackground=[('readonly',HEADER)],foreground=[('readonly',FG)])
    top.option_add('*TCombobox*Listbox.background',HEADER);top.option_add('*TCombobox*Listbox.foreground',FG)
    presets=ttk.Combobox(top_row,textvariable=preset,values=list(module.PRESETS),state='readonly',font=('Consolas',10),style='Neon.TCombobox');presets.pack(side='left',fill='x',expand=True,pady=5)
    scroll=tk.Canvas(controls,bg=BG,highlightthickness=0);bar=ttk.Scrollbar(controls,orient='vertical',command=scroll.yview);scroll.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y');scroll.pack(fill='both',expand=True)
    panel=tk.Frame(scroll,bg=BG);panel_id=scroll.create_window(0,0,window=panel,anchor='nw')
    panel.bind('<Configure>',lambda e:scroll.configure(scrollregion=scroll.bbox('all')))
    scroll.bind('<Configure>',lambda e:scroll.itemconfigure(panel_id,width=e.width))
    def wheel(event):scroll.yview_scroll(-int(event.delta/120),'units')
    panel.bind('<Enter>',lambda e:top.bind('<MouseWheel>',wheel));panel.bind('<Leave>',lambda e:top.unbind('<MouseWheel>'))
    changing={'batch':False};widgets=[];color_buttons={};preview_state={'process':None,'generation':0,'timer':None,'closed':False,'frames':queue.Queue(maxsize=3),'playing':False,'time':.55,'bbox':None,'image':None,'overlay':None,'drag':None,'hud_elapsed':0.0,'hud_last':time.monotonic()}
    geometry={'width':preview_width,'height':preview_height}
    work=Path(tempfile.mkdtemp(prefix='manhua-theme-'));error_file=work/'ffmpeg.log'
    def collect():return module.normalize({k:v.get() for k,v in variables.items()})
    def kill_preview():
        process=preview_state['process']
        if process and process.poll() is None:process.terminate()
        preview_state['process']=None
    def restart():
        if preview_state['closed']:return
        preview_state['timer']=None;kill_preview();preview_state['generation']+=1;generation=preview_state['generation']
        try:cap=collect()
        except Exception as exc:status.set(str(exc));return
        words=[];sample='CHỌN PHONG CÁCH PHỤ ĐỀ CỦA BẠN NGAY TẠI ĐÂY'.split()
        for i,word in enumerate(sample):words.append({'text':word,'start':.3+i*.4,'end':.3+i*.4+.35,'phrase':1})
        ass=work/f'preview-{generation}.ass'
        fonts=(Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts').as_posix().replace(':',r'\:')
        source='color=c=black@0:s=360x640:r=12:d=6,format=rgba'
        playing=preview_state['playing'];start_time=preview_state['time']
        ass_filter=f"ass=filename={ass.name}:fontsdir='{fonts}'"
        command=['ffmpeg','-v','error','-filter_threads','1','-f','lavfi','-i',source]
        command+=['-vf',ass_filter+':alpha=1']
        command+=['-ss',str(start_time)]
        if not playing:command+=['-frames:v','1']
        command+=['-an','-pix_fmt','rgba','-f','rawvideo','pipe:1']
        def produce():
            try:
                ass.write_text(module.captions(words,cap,1080,1920,12,6),encoding='utf-8-sig')
                if generation!=preview_state['generation']:return
                with error_file.open('wb') as error:
                    process=subprocess.Popen(command,cwd=work,stdout=subprocess.PIPE,stderr=error,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                    if generation!=preview_state['generation']:process.terminate();return
                    preview_state['process']=process
                    frame_index=0
                    while not preview_state['closed'] and generation==preview_state['generation']:
                        data=bytearray()
                        while len(data)<360*640*4:
                            chunk=process.stdout.read(360*640*4-len(data))
                            if not chunk:break
                            data.extend(chunk)
                        if len(data)!=360*640*4:break
                        while generation==preview_state['generation'] and not preview_state['closed']:
                            try:preview_state['frames'].put((generation,(bytes(data),start_time+frame_index/12)),timeout=.1);frame_index+=1;break
                            except queue.Full:continue
                    process.stdout.close()
                    if process.poll() is None:process.terminate()
            except Exception as exc:
                try:preview_state['frames'].put_nowait((generation,str(exc)))
                except queue.Full:pass
        threading.Thread(target=produce,daemon=True).start()
        status.set('')
    def schedule(*args):
        if changing['batch'] or preview_state['closed']:return
        if preview_state['timer']:top.after_cancel(preview_state['timer'])
        preview_state['timer']=top.after(300,restart)
        for key,widget in color_buttons.items():
            try:widget.configure(bg=variables[key].get())
            except tk.TclError:pass
    def section(title,opened=True):
        frame=tk.Frame(panel,bg=HEADER);frame.pack(fill='x',pady=(0,8))
        content=tk.Frame(frame,bg=HEADER,padx=10,pady=6)
        flag={'open':opened}
        def toggle():
            flag['open']=not flag['open'];heading.configure(text=('▾ ' if flag['open'] else '▸ ')+title)
            if flag['open']:content.pack(fill='x')
            else:content.pack_forget()
        heading=tk.Button(frame,text=('▾ ' if opened else '▸ ')+title,command=toggle,bg=HEADER,fg=FG,font=('Consolas',10,'bold'),anchor='w',relief='flat',pady=7);heading.pack(fill='x')
        if opened:content.pack(fill='x')
        return content
    def slider(parent,title,key,low,high,resolution=1):
        row=tk.Frame(parent,bg=HEADER);row.pack(fill='x',pady=5)
        tk.Label(row,text=title,bg=HEADER,fg=FG,font=('Consolas',9),width=20,anchor='w').pack(side='left')
        track=tk.Canvas(row,height=28,bg=HEADER,highlightthickness=0,cursor='hand2',takefocus=True);track.pack(side='left',fill='x',expand=True)
        bounds={'high':max(high,float(variables[key].get()))}
        entry=tk.Entry(row,textvariable=variables[key],width=7,bg='#081c2c',fg='#dcfaff',insertbackground=CYAN,relief='flat',highlightthickness=1,highlightbackground='#254557',highlightcolor=CYAN,font=('Consolas',9),justify='center');entry.pack(side='right',padx=(9,0),ipady=4)
        def draw(*args):
            track.delete('all');w=max(40,track.winfo_width());left,right=12,w-12
            try:value=float(variables[key].get())
            except ValueError:return
            if not math.isfinite(value):return
            if value>bounds['high']:bounds['high']=value
            proportion=max(0,min(1,(value-low)/max(1e-12,bounds['high']-low)));x=left+proportion*(right-left)
            track.create_line(left,14,right,14,fill='#233f53',width=5,capstyle='round')
            if x>left:track.create_line(left,14,x,14,fill='#22b9cf',width=5,capstyle='round')
            track.create_oval(x-9,5,x+9,23,fill='#12394a',outline='#176176')
            track.create_oval(x-5,9,x+5,19,fill='#9bf3ff',outline='#e1fcff',width=1)
        def pick(event):
            width=max(40,track.winfo_width());proportion=max(0,min(1,(event.x-12)/(width-24)))
            number=low+proportion*(bounds['high']-low)
            number=round(number/resolution)*resolution
            variables[key].set(str(round(number,6)))
        def key_step(event):
            try:value=float(variables[key].get())
            except ValueError:return
            variables[key].set(str(max(low,value+(resolution if event.keysym=='Right' else -resolution))))
        track.bind('<Button-1>',pick);track.bind('<B1-Motion>',pick);track.bind('<Configure>',draw)
        track.bind('<Left>',key_step);track.bind('<Right>',key_step)
        variables[key].trace_add('write',draw)
        entry.bind('<Return>',lambda event:schedule());entry.bind('<FocusOut>',lambda event:schedule())
        draw()
    def color_control(parent,title,key):
        row=tk.Frame(parent,bg=HEADER);row.pack(fill='x',pady=4)
        tk.Label(row,text=title,bg=HEADER,fg=FG,font=('Consolas',9)).pack(side='left',expand=True,fill='x')
        swatch=tk.Button(row,text='      ',bg=variables[key].get(),relief='flat',command=lambda:color_wheel(app,variables[key].get(),lambda value:variables[key].set(value)));swatch.pack(side='right');color_buttons[key]=swatch
    text=section('CHỮ & VIỀN')
    family=ttk.Combobox(text,textvariable=variables['font'],values=sorted(set(tkfont.families())),font=('Consolas',10),style='Neon.TCombobox');family.pack(fill='x',pady=5)
    slider(text,'Cỡ chữ (px)', 'size',24,300);slider(text,'Độ dày viền (px)','black_outline',0,30,.5)
    color_control(text,'Màu chữ','color');color_control(text,'Màu viền','outline_color')
    display=section('HIỂN THỊ')
    mode_row=tk.Frame(display,bg=HEADER);mode_row.pack(fill='x')
    for title,key in [('Từng từ','word'),('Cả cụm','group')]:tk.Radiobutton(mode_row,text=title,value=key,variable=variables['mode'],bg=HEADER,fg=FG,selectcolor=BG,activebackground=HEADER,activeforeground=FG,font=('Consolas',9)).pack(side='left')
    count=tk.Frame(display,bg=HEADER);count.pack(fill='x',pady=4)
    tk.Label(count,text='Số từ trong cụm',bg=HEADER,fg=FG,font=('Consolas',9)).pack(side='left')
    tk.Spinbox(count,from_=1,to=100,textvariable=variables['words'],width=7,bg=BG,fg=FG,insertbackground=FG,font=('Consolas',10)).pack(side='right')
    color_control(display,'Màu từ đang đọc','active_color')
    background=section('NỀN CHỮ',False)
    tk.Checkbutton(background,text='Bật nền chữ',variable=variables['background'],bg=HEADER,fg=FG,selectcolor=BG,activebackground=HEADER,font=('Consolas',9)).pack(anchor='w')
    color_control(background,'Màu nền','background_color');slider(background,'Độ đậm nền','background_opacity',0,1,.01)
    slider(background,'Ngang (px, 0 = auto)','background_width',0,1600);slider(background,'Dọc (px, 0 = auto)','background_height',0,800)
    glow=section('GLOW',False)
    tk.Checkbutton(glow,text='Bật glow',variable=variables['glow'],bg=HEADER,fg=FG,selectcolor=BG,activebackground=HEADER,font=('Consolas',9)).pack(anchor='w')
    color_control(glow,'Màu glow','glow_color');slider(glow,'Kích thước glow (px)','glow_size',0,80,.5)
    position=section('VỊ TRÍ',False)
    slider(position,'Ngang (0–1)','x',0,1,.005);slider(position,'Dọc (0–1)','y',0,1,.005)
    def begin_drag(event):
        bbox=preview_state['bbox']
        if not bbox:return
        sx=geometry['width']/360;sy=geometry['height']/640
        if not bbox[0]*sx-10<=event.x<=bbox[2]*sx+10 or not bbox[1]*sy-10<=event.y<=bbox[3]*sy+10:return
        if preview_state['playing']:
            preview_state['playing']=False;draw_play();restart();return
        preview_state['drag']=(event.x,event.y,float(variables['x'].get()),float(variables['y'].get()))
    def drag(event):
        if not preview_state['drag']:return
        px,py,x,y=preview_state['drag'];dx=event.x-px;dy=event.y-py
        changing['batch']=True
        variables['x'].set(round(max(0,min(1,x+dx/geometry['width'])),5))
        variables['y'].set(round(max(0,min(1,y+dy/geometry['height'])),5))
        changing['batch']=False
        preview.coords('caption-overlay',dx,dy)
        draw_selection(dx,dy)
    def end_drag(event):
        if preview_state['drag']:
            preview_state['drag']=None;schedule()
    preview.bind('<Button-1>',begin_drag);preview.bind('<B1-Motion>',drag);preview.bind('<ButtonRelease-1>',end_drag)
    def choose(values):
        changing['batch']=True
        for key,value in values.items():variables[key].set(value)
        changing['batch']=False;schedule()
    presets.bind('<<ComboboxSelected>>',lambda event:choose(default_theme if preset.get()=='Mặc định hiện tại' else module.PRESETS[preset.get()]))
    for var in variables.values():var.trace_add('write',schedule)
    bottom=tk.Frame(body,bg=BG);bottom.pack(fill='x',pady=(10,0))
    def save():
        if app.alive() or app.deleting:status.set('Dừng worker trước khi lưu theme. Preview vẫn sử dụng được.');return
        try:
            theme=collect();theme['custom_theme']=True
            update(project/'settings.json',{},lambda setting:setting.update(caption_theme=theme))
            status.set('Đã lưu. Chỉ áp dụng cho video chưa render hoặc khi chủ động chạy lại.')
        except Exception as exc:status.set(str(exc))
    def reset():
        if app.alive():status.set('Dừng worker trước khi reset theme.');return
        choose(default_theme);preset.set('Mặc định hiện tại')
        update(project/'settings.json',{},lambda setting:setting.pop('caption_theme',None))
        status.set(f"Đã khôi phục mặc định {default_theme['font']}, đúng cấu hình video đang gen.")
    button(bottom,'LƯU THEME',save);button(bottom,'RESET MẶC ĐỊNH',reset)
    coordinate_box=tk.Frame(preview,bg='#101f30',highlightbackground='#366d82',highlightthickness=1)
    coordinate_vars={'x':tk.StringVar(),'y':tk.StringVar()}
    for key,title in (('x','X'),('y','Y')):
        row=tk.Frame(coordinate_box,bg='#101f30');row.pack(fill='x',padx=5,pady=2)
        tk.Label(row,text=title,bg='#101f30',fg='#6b9fb4',font=('Consolas',8)).pack(side='left')
        entry=tk.Entry(row,textvariable=coordinate_vars[key],width=6,bg='#101f30',fg='#cff8ff',insertbackground=CYAN,relief='flat',font=('Consolas',9),justify='right');entry.pack(side='right')
        def coordinate_changed(event,key=key):
            try:
                number=float(coordinate_vars[key].get())/(1080 if key=='x' else 1920)
                variables[key].set(round(max(0,min(1,number)),5));schedule()
            except ValueError:pass
        entry.bind('<Return>',coordinate_changed);entry.bind('<FocusOut>',coordinate_changed)
    def draw_selection(dx=0,dy=0):
        preview.delete('selection')
        if preview_state['playing']:return
        bbox=preview_state['bbox']
        if not bbox:return
        sx=geometry['width']/360;sy=geometry['height']/640
        x1,y1,x2,y2=bbox[0]*sx+dx,bbox[1]*sy+dy,bbox[2]*sx+dx,bbox[3]*sy+dy
        preview.create_rectangle(x1-3,y1-3,x2+3,y2+3,outline=CYAN,width=1,tags='selection')
        size=f"{round((bbox[2]-bbox[0])*3)} × {round((bbox[3]-bbox[1])*3)} px"
        position=f"X {round(float(variables['x'].get())*1080)}  Y {round(float(variables['y'].get())*1920)}"
        preview.create_text(x2,min(geometry['height']-45,y2+16),anchor='e',text=size,fill='#a3c9d7',font=('Consolas',8),tags='selection')
        from preview_geometry import callout
        bx,by,right_side,above=callout(geometry['width'],geometry['height'],(x1,y1,x2,y2))
        anchor_x=x2+3 if right_side else x1-3;anchor_y=y1-3 if above else y2+3
        leader_x=bx if right_side else bx+88;leader_y=by+46 if above else by
        preview.create_line(anchor_x,anchor_y,anchor_x+(18 if right_side else -18),anchor_y+(-22 if above else 22),leader_x,leader_y,fill='#4f9fb5',width=1,tags='selection')
        preview.create_oval(anchor_x-2,anchor_y-2,anchor_x+2,anchor_y+2,fill=CYAN,outline=CYAN,tags='selection')
        if coordinate_box.focus_get() not in coordinate_box.winfo_children():
            # Entries retain typed text while focused; the renderer uses the
            # committed normalized coordinates only.
            focused=coordinate_box.focus_get()
            if focused is None or not str(focused).startswith(str(coordinate_box)):
                coordinate_vars['x'].set(str(round(float(variables['x'].get())*1080)))
                coordinate_vars['y'].set(str(round(float(variables['y'].get())*1920)))
        preview.create_window(bx,by,window=coordinate_box,anchor='nw',width=88,height=48,tags='selection')
    def draw_frame():
        if preview_state['image'] is not None:
            image=preview_state['image'].resize((geometry['width'],geometry['height']),Image.Resampling.LANCZOS)
            preview.delete('frame');preview.create_rgba_image(0,0,image=image,tags='frame');preview.tag_lower('frame')
        preview.delete('caption-overlay')
        if preview_state['overlay'] is not None:
            overlay=preview_state['overlay'].resize((geometry['width'],geometry['height']),Image.Resampling.LANCZOS)
            preview.create_rgba_image(0,0,image=overlay,tags='caption-overlay')
        draw_selection();preview.tag_raise('hud')
    def tick():
        if preview_state['closed']:return
        try:
            generation,data=preview_state['frames'].get_nowait()
            if generation==preview_state['generation']:
                if isinstance(data,str):status.set(data)
                elif isinstance(data,dict):preview_state.update(data);draw_frame()
                else:
                    raw,seconds=data;overlay=Image.frombytes('RGBA',(360,640),raw);preview_state['overlay']=overlay;preview_state['image']=None;preview_state['bbox']=overlay.getchannel('A').point(lambda v:255 if v>8 else 0).getbbox();preview_state['time']=seconds
                    draw_frame()
        except queue.Empty:
            process=preview_state['process']
            if process is not None and process.poll() is not None and preview_state['timer'] is None and preview_state['playing']:
                if process.returncode:status.set(error_file.read_text(encoding='utf-8',errors='replace')[-350:])
                else:preview_state['time']=.3;preview_state['timer']=top.after(500,restart)
        preview_state['tick_id']=top.after(83,tick)
    def toggle_play():
        preview_state['playing']=not preview_state['playing'];draw_play();restart()
    play_row=tk.Frame(left,bg=BG);play_row.pack(fill='x',before=status_label)
    play_center=tk.Frame(play_row,bg=BG);play_center.pack(anchor='center')
    play=tk.Canvas(play_center,width=44,height=44,bg=BG,bd=0,highlightthickness=0,cursor='hand2',takefocus=True);play.pack(anchor='center')
    def draw_play():
        play.delete('all')
        if preview_state['playing']:play.create_rectangle(13,13,31,31,fill=CYAN,outline='')
        else:play.create_polygon(16,10,16,34,35,22,fill=CYAN,outline='')
    play.bind('<Button-1>',lambda event:toggle_play());play.bind('<space>',lambda event:toggle_play());play.bind('<Return>',lambda event:toggle_play());draw_play()
    fullscreen={'active':False,'geometry':None}
    def toggle_fullscreen(event=None):
        if not fullscreen['active']:
            fullscreen['geometry']=top.geometry();top.overrideredirect(False);top.attributes('-fullscreen',True);fullscreen['active']=True
        else:
            top.attributes('-fullscreen',False);top.overrideredirect(True);top.geometry(fullscreen['geometry']);fullscreen['active']=False
    header=next(child for child in body.master.winfo_children() if isinstance(child,tk.Frame) and child is not body)
    tk.Button(header,text='⛶',command=toggle_fullscreen,bg=HEADER,fg=FG,activebackground=HEADER,activeforeground=CYAN,relief='flat',bd=0,font=('Segoe UI Symbol',13),width=3,cursor='hand2').pack(side='right')
    minimizing={'active':False}
    def minimize():
        if fullscreen['active']:toggle_fullscreen()
        minimizing['active']=True;top.overrideredirect(False);top.iconify()
    def restored(event):
        if event.widget==top and minimizing['active'] and top.state()!='iconic':
            minimizing['active']=False;top.after(50,lambda:top.overrideredirect(True))
    tk.Button(header,text='—',command=minimize,bg=HEADER,fg=FG,activebackground=HEADER,activeforeground=CYAN,relief='flat',bd=0,font=('Consolas',12),width=3,cursor='hand2').pack(side='right')
    top.bind('<Map>',restored)
    top.bind('<F11>',toggle_fullscreen)
    top.bind('<Escape>',lambda event:toggle_fullscreen() if fullscreen['active'] else top.destroy())
    resize=tk.Canvas(top,width=22,height=22,bg=BG,highlightthickness=0,cursor='bottom_right_corner');resize.place(relx=1,rely=1,anchor='se')
    for offset in (0,5,10):resize.create_line(8+offset,21,21,8+offset,fill=CYAN)
    origin={}
    def resize_press(event):origin.update(x=event.x_root,y=event.y_root,w=top.winfo_width(),h=top.winfo_height())
    def resize_move(event):
        if fullscreen['active']:return
        top.geometry(f"{max(820,min(top.winfo_screenwidth(),origin['w']+event.x_root-origin['x']))}x{max(600,min(top.winfo_screenheight(),origin['h']+event.y_root-origin['y']))}")
    resize.bind('<ButtonPress-1>',resize_press);resize.bind('<B1-Motion>',resize_move)
    def fit_preview(event=None):
        from preview_geometry import viewport
        width,height=viewport(outer.winfo_width(),outer.winfo_height())
        if width==geometry['width'] and height==geometry['height']:return
        geometry.update(width=width,height=height);left.configure(width=width+20);preview.configure(width=width,height=height);draw_frame()
    outer.bind('<Configure>',fit_preview)
    def hud():
        if preview_state['closed']:return
        preview.delete('hud');w=geometry['width'];h=geometry['height'];now=time.monotonic()
        if preview_state['playing']:preview_state['hud_elapsed']+=now-preview_state['hud_last']
        preview_state['hud_last']=now;seconds=preview_state['hud_elapsed'];clock_value=int(seconds/1.5)
        preview.create_rectangle(0,0,w-1,h-1,outline='#293e57',width=1,tags='hud')
        panel_width=112;panel_height=94;x=max(8,w-panel_width-10)
        # Opaque vector glass avoids Tk/color-key alpha dithering on Windows.
        # The surrounding preview remains fully transparent to the desktop.
        preview.create_polygon(x,18,x+8,10,x+panel_width-14,10,x+panel_width,22,x+panel_width,10+panel_height-6,x+panel_width-6,10+panel_height,x,10+panel_height,fill='#101b2a',outline='#426276',width=1,tags='hud')
        preview.create_line(x+8,10,x+34,10,fill='#8eeaff',width=2,tags='hud')
        preview.create_line(x+panel_width,22,x+panel_width,41,fill='#a291d4',width=2,tags='hud')
        preview.create_text(x+8,23,anchor='w',text='SYS // PREVIEW',fill='#8eeaff',font=('Consolas',8,'bold'),tags='hud')
        preview.create_text(x+8,41,anchor='w',text=f'FRAME {clock_value%9999:04d}',fill='#b4cbdc',font=('Consolas',7),tags='hud')
        for y,period,tint in ((46,11,'#68b3c9'),(60,17,'#9986bf')):
            progress=(1-math.cos(seconds*math.tau/period))/2
            preview.create_line(x+55,y,x+95,y,fill='#24384b',width=1,tags='hud');preview.create_line(x+55,y,x+55+40*progress,y,fill=tint,width=1,tags='hud')
        preview.create_text(x+8,55,anchor='w',text=f'LINK {98+(clock_value%19)/10:.1f}%',fill='#718fa9',font=('Consolas',7),tags='hud')
        for row,(period,tint) in enumerate(((15,'#78cbe0'),(21,'#9787d0'),(27,'#517d97'))):
            y=68+row*8;progress=(1-math.cos(seconds*math.tau/period))/2
            preview.create_line(x+8,y,x+90,y,fill='#253649',width=2,tags='hud')
            preview.create_line(x+8,y,x+8+82*progress,y,fill=tint,width=2,tags='hud')
        preview.create_line(8,31,8,8,31,8,fill='#75d7f3',width=3,tags='hud')
        preview.create_line(w-31,h-8,w-8,h-8,w-8,h-31,fill='#75d7f3',width=3,tags='hud')
        red='#ff3d59' if not preview_state['playing'] or int(seconds)%2==0 else '#8d233e'
        preview.create_oval(19,22,31,34,fill=red,outline='#ff7b90',tags=('hud','rec'))
        preview.create_text(38,28,anchor='w',text='REC',fill='#ff748a',font=('Consolas',9,'bold'),tags=('hud','rec'))
        preview.create_text(46,h-28,anchor='w',text='CAPTION ENGINE / ALIGN LOCK',fill='#8aa8bf',font=('Consolas',7),tags='hud')
        preview.create_text(46,h-14,anchor='w',text=f'VECTOR {clock_value%65535:05d}',fill='#617b98',font=('Consolas',7),tags='hud')
        preview.create_oval(10,h-34,36,h-8,outline='#293e57',width=2,tags='hud')
        preview.create_arc(10,h-34,36,h-8,start=-(seconds*24)%360,extent=100,style='arc',outline='#75d7f3',width=2,tags='hud')
        preview.create_oval(21,h-23,25,h-19,fill='#9b86cf',outline='',tags='hud')
        preview.tag_raise('hud');preview_state['hud_id']=top.after(100,hud)
    def closed(event):
        if event.widget!=top:return
        preview_state['closed']=True;preview_state['generation']+=1;kill_preview()
        for key in ('timer','tick_id','hud_id'):
            ident=preview_state.get(key)
            if ident:
                try:top.after_cancel(ident)
                except tk.TclError:pass
    top.bind('<Destroy>',closed);restart();tick();hud()
