"""Caption configuration and shared libass output for preview and final video."""
import math,re,unicodedata,functools,subprocess,tempfile
from pathlib import Path
from PIL import Image

DEFAULT={'font':'Bangers','size':225,'x':.5,'y':.745,'black_outline':11,'outer_outline':14,
         'color':'#FFFFFF','outline_color':'#000000','outer_color':'#C8C8C8','active_color':'#FFFF00',
         'mode':'word','words':1,'bold':False,'background':False,'background_color':'#000000',
         'background_opacity':.45,'background_width':0,'background_height':0,
         'glow':False,'glow_color':'#00E5FF','glow_size':12,'custom_theme':False}
PRESETS={
 'Mặc định hiện tại':DEFAULT,
 'Trắng đậm · viền đen':{**DEFAULT,'font':'Arial Black','size':88,'black_outline':6,'outer_outline':0,'bold':True,'mode':'group','words':3,'active_color':'#FFFFFF','y':.63,'custom_theme':True},
 'Cụm từ · vàng nổi bật':{**DEFAULT,'font':'Arial Black','size':88,'black_outline':6,'outer_outline':0,'bold':True,'mode':'group','words':3,'background':True,'background_opacity':.38,'active_color':'#F7FF00','custom_theme':True},
 'Neon cyan':{**DEFAULT,'font':'Arial Black','size':82,'black_outline':4,'outer_outline':0,'bold':True,'mode':'group','words':3,'glow':True,'glow_color':'#00D9FF','glow_size':18,'active_color':'#90FFFF','custom_theme':True}}

def from_profile(profile):
    """Default/Reset uses the same caption settings as production rendering."""
    return normalize({**DEFAULT,**profile.get('caption',{})})

def normalize(value):
    result={**DEFAULT,**value}
    for field in ('size','x','y','black_outline','outer_outline','background_opacity','background_width','background_height','glow_size'):
        result[field]=float(result[field])
        if not math.isfinite(result[field]):raise ValueError('Thông số chữ phải là số hữu hạn')
    if result['size']<=0 or min(result[k] for k in ('black_outline','outer_outline','background_width','background_height','glow_size'))<0:raise ValueError('Kích thước không hợp lệ')
    if not 0<=result['x']<=1 or not 0<=result['y']<=1 or not 0<=result['background_opacity']<=1:raise ValueError('Vị trí/độ mờ ngoài phạm vi')
    for field in ('color','outline_color','outer_color','active_color','background_color','glow_color'):
        if not re.fullmatch(r'#[0-9A-Fa-f]{6}',result[field]):raise ValueError('Màu phải có dạng #RRGGBB')
    result['words']=int(result['words'])
    if not 1<=result['words']<=100:raise ValueError('Số từ từ 1 đến 100')
    if result['mode'] not in {'word','group'}:raise ValueError('Chế độ hiển thị không hợp lệ')
    result['font']=str(result['font']).replace(',',' ').replace('\n',' ').replace('\r',' ').strip()
    if not result['font']:raise ValueError('Chưa chọn font')
    return result

def clean(text):return ''.join(c for c in text if not unicodedata.category(c).startswith('P')).strip().upper().replace('{','｛').replace('}','｝').replace('\\','＼')
def color(value):return '&H'+value[5:7]+value[3:5]+value[1:3]+'&'
def clock(t):
    cent=round(t*100);return f'{cent//360000}:{cent//6000%60:02}:{cent%6000//100:02}.{cent%100:02}'

def without_accents(text):
    return ''.join(c for c in unicodedata.normalize('NFD',text.replace('Đ','D').replace('đ','d')) if not unicodedata.combining(c))

@functools.lru_cache(maxsize=48)
def measure_bodies(texts,header,width,height):
    """Measure unaccented glyph bodies with the same libass font resolution."""
    sw,sh=(270,480) if width<height else (480,270)
    events=[]
    for index,text in enumerate(texts):
        pos=f'{{\\an5\\pos({width/2},{height/2})}}'
        events.append(f'Dialogue: 0,{clock(index/2)},{clock((index+1)/2)},Main,,0,0,0,,{pos}{without_accents(text)}\n')
    with tempfile.TemporaryDirectory(prefix='caption-metrics-') as folder:
        folder=Path(folder);(folder/'metrics.ass').write_text(header+''.join(events),encoding='utf-8-sig')
        command=['ffmpeg','-v','error','-filter_threads','1','-f','lavfi','-i',f'color=c=black@0:s={sw}x{sh}:r=2:d={len(texts)/2},format=rgba','-vf','ass=metrics.ass:alpha=1','-frames:v',str(len(texts)),'-pix_fmt','rgba','-f','rawvideo','pipe:1']
        with (folder/'error.log').open('wb') as error:
            process=subprocess.Popen(command,cwd=folder,stdout=subprocess.PIPE,stderr=error,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));bounds=[]
            try:
                for text in texts:
                    data=bytearray()
                    while len(data)<sw*sh*4:
                        chunk=process.stdout.read(sw*sh*4-len(data))
                        if not chunk:break
                        data.extend(chunk)
                    if len(data)!=sw*sh*4:raise ValueError('Không đo được kích thước chữ')
                    bbox=Image.frombytes('RGBA',(sw,sh),bytes(data)).getchannel('A').point(lambda v:255 if v>8 else 0).getbbox()
                    if bbox is None:bbox=(sw/2,sh/2,sw/2+1,sh/2+1)
                    bounds.append((bbox[0]*width/sw-width/2,bbox[1]*height/sh-height/2,bbox[2]*width/sw-width/2,bbox[3]*height/sh-height/2))
                process.stdout.close()
                if process.wait(timeout=30):raise ValueError('Đo chữ thất bại: '+(folder/'error.log').read_text(errors='replace')[-300:])
            finally:
                if process.poll() is None:process.kill();process.wait()
    return tuple(bounds)

def captions(words,settings,width,height,fps,duration):
    cap=normalize(settings);font=cap['font'];size=cap['size'];bold=-1 if cap['bold'] else 0
    header=f'''[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
ScaledBorderAndShadow: yes
WrapStyle: 2
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Outer,{font},{size},{color(cap['color'])},&H00FFFFFF,{color(cap['outer_color'])},&H00000000,{bold},0,0,0,100,100,0,0,1,{cap['outer_outline']},0,5,40,40,0,1
Style: Main,{font},{size},{color(cap['color'])},&H00FFFFFF,{color(cap['outline_color'])},&H00000000,{bold},0,0,0,100,100,0,0,1,{cap['black_outline']},0,5,40,40,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
'''
    checked=[];previous=0
    for w in words:
        a,b=round(w['start']*fps)/fps,round(w['end']*fps)/fps
        if a<previous-1/fps/2 or b<=a or b>duration:raise ValueError('Invalid word timing: '+str(w))
        previous=b
        text=clean(w['text'])
        if text:checked.append({**w,'text':text,'start':a,'end':b})
    groups=[]
    for item in checked:
        if not groups or cap['mode']=='word' or len(groups[-1])>=cap['words'] or item.get('phrase')!=groups[-1][-1].get('phrase') or item['start']-groups[-1][-1]['end']>.5:groups.append([])
        groups[-1].append(item)
    events=[];x=round(width*cap['x']);y=round(height*cap['y']);pos=f'{{\\an5\\pos({x},{y})}}'
    def event(layer,start,end,style,text):events.append(f'Dialogue: {layer},{clock(start)},{clock(end)},{style},,0,0,0,,{text}\n')
    bodies=measure_bodies(tuple(' '.join(w['text'] for w in group) for group in groups),header,width,height) if cap['background'] and groups else None
    for group_index,group in enumerate(groups):
        start=group[0]['start'];end=group[-1]['end'];plain=' '.join(w['text'] for w in group)
        own=group[0].get('cap')  # One phrase placed by hand in the editor.
        if own:
            k=own['size']/size;gx=round(width*own['x']);gy=round(height*own['y'])
            place=f'{{\\an5\\pos({gx},{gy})\\fs{own["size"]}\\bord%s}}'
            outer_pos=place%round(cap['outer_outline']*k,2);main_pos=place%round(cap['black_outline']*k,2)
        else:k,gx,gy,outer_pos,main_pos=1,x,y,pos,pos
        if cap['background']:
            # Explicit axes are independent and unrestricted in settings. Only
            # the visible rectangle is drawn, avoiding giant off-canvas rasters.
            body=bodies[group_index]
            if own:body=[v*k for v in body]
            center_x=gx+(body[0]+body[2])/2;center_y=gy+(body[1]+body[3])/2
            bw=cap['background_width'] or body[2]-body[0]+size*k*.3
            bh=cap['background_height'] or body[3]-body[1]+size*k*.44
            left=max(0,center_x-bw/2);right=min(width,center_x+bw/2);top=max(0,center_y-bh/2);bottom=min(height,center_y+bh/2)
            alpha=round(255*(1-cap['background_opacity']))
            drawing=f'{{\\an7\\pos(0,0)\\p1\\bord0\\shad0\\1c{color(cap["background_color"])}\\1a&H{alpha:02X}&}}m {left:.2f} {top:.2f} l {right:.2f} {top:.2f} {right:.2f} {bottom:.2f} {left:.2f} {bottom:.2f}'
            event(-3,start,end,'Main',drawing)
        for index,word in enumerate(group):
            a=word['start'];b=group[index+1]['start'] if index+1<len(group) else word['end']
            if b<=a:continue
            if cap['mode']=='group':text=' '.join((f'{{\\1c{color(cap["active_color"])}}}' if i==index else f'{{\\1c{color(cap["color"])}}}')+w['text'] for i,w in enumerate(group))
            else:text=plain
            if cap['glow'] and cap['glow_size']>0:
                glow=f'{{\\1c{color(cap["glow_color"])}\\3c{color(cap["glow_color"])}\\bord{cap["black_outline"]+cap["glow_size"]*.35}\\blur{cap["glow_size"]}\\1a&H60&\\3a&H50&}}'
                event(-1,a,b,'Main',main_pos+glow+plain)
            if cap['outer_outline']>0:event(0,a,b,'Outer',outer_pos+plain)
            event(1,a,b,'Main',main_pos+text)
    return header+''.join(events)
