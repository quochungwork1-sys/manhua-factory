"""Code-drawn beveled 3D button faces, bundled with the widget."""
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter
import numpy as np

out=Path(__file__).resolve().parent/'assets';out.mkdir(exist_ok=True)
S=6;size=176
for state,tint in [('idle',(78,158,218)),('running',(78,158,218)),('paused',(156,85,255)),('done',(78,158,218)),('error',(225,76,95)),('tts_offline',(225,76,95))]:
    for pressed in [False,True]:
        im=Image.new('RGBA',(size*S,size*S),(0,0,0,0));d=ImageDraw.Draw(im)
        def oval(box,**kw):d.ellipse(tuple(int(v*S) for v in box),**kw)
        oval((22,34,159,166),fill='#080d1b')
        for dy in range(12,0,-1):
            shade=18+int((12-dy)*2)
            oval((20,14+dy,156,150+dy),fill=(6,shade,shade+7,255))
        yoff=3 if pressed else 0
        yy,xx=np.mgrid[0:size*S,0:size*S]
        x=(xx/S-88)/68;y=(yy/S-(82+yoff))/68
        radius=np.sqrt(x*x+y*y);z=np.sqrt(np.maximum(0,1-radius*radius))
        light=np.clip(-.40*x-.66*y+.63*z,0,1)
        spec=np.exp(-((x+.34)**2+(y+.52)**2)/.025)
        ring=np.clip((radius-.84)/.16,0,1)
        a=np.asarray(im).copy()
        for channel,base in enumerate(tint):
            face=base*(.25+.59*light)+spec*130
            metal=(35+light*125)*(1-ring*.45)
            # A continuous inset neon ring, with a soft glow inside the opaque rim.
            neon=(112,244,255) if state!='paused' else (205,144,255)
            if state in {'error','tts_offline'}:neon=(255,99,149)
            glow=np.exp(-((radius-.933)/.035)**2)
            core=np.exp(-((radius-.935)/.010)**2)
            value=np.where(radius>.85,metal*.48,face)
            value=value*(1-.65*glow)+neon[channel]*(.65*glow)+core*65
            a[:,:,channel]=np.where(radius<=1,np.clip(value,0,255),a[:,:,channel])
        a[:,:,3]=np.where(radius<=1,255,a[:,:,3]);im=Image.fromarray(a);d=ImageDraw.Draw(im)
        d.arc((21*S,(15+yoff)*S,155*S,(149+yoff)*S),194,320,fill='#b9eaff' if state not in ['error','paused'] else '#edd5ff',width=1*S)
        d.arc((29*S,(23+yoff)*S,147*S,(141+yoff)*S),5,167,fill='#07302f',width=2*S)
        def line(points,fill,width=5):d.line([(int(x*S),int((y+yoff)*S)) for x,y in points],fill=fill,width=width*S,joint='curve')
        if state=='running':
            for x in [72,96]:
                d.rounded_rectangle((x*S,(61+yoff)*S,(x+11)*S,(105+yoff)*S),radius=3*S,fill='#0b1730')
                d.rounded_rectangle(((x-1)*S,(58+yoff)*S,(x+10)*S,(102+yoff)*S),radius=3*S,fill='#e4f5ff')
        elif state=='done':
            line([(65,83),(81,99),(113,65)],'#052d2b',8);line([(63,80),(79,96),(111,62)],'#e4f5ff',7)
        elif state=='tts_offline':
            # Speaker silhouette with an X: no font or emoji dependency.
            d.polygon([(61*S,(73+yoff)*S),(73*S,(73+yoff)*S),(88*S,(60+yoff)*S),(88*S,(105+yoff)*S),(73*S,(92+yoff)*S),(61*S,(92+yoff)*S)],fill='#fff0f1')
            line([(100,73),(118,92)],'#fff0f1',5)
            line([(118,73),(100,92)],'#fff0f1',5)
        elif state=='error':
            line([(88,59),(88,88)],'#fff0f1',7)
            d.ellipse((85*S,(99+yoff)*S,92*S,(106+yoff)*S),fill='#fff0f1')
        else:
            d.polygon([(75*S,(58+yoff)*S),(75*S,(111+yoff)*S),(118*S,(85+yoff)*S)],fill='#073331')
            d.polygon([(72*S,(55+yoff)*S),(72*S,(108+yoff)*S),(115*S,(82+yoff)*S)],fill='#e4fff8')
            line([(73,56),(113,82)],'#ffffff',2)
        im=im.resize((152,152),Image.Resampling.LANCZOS)
        # Binary outer alpha avoids magenta fringes with Windows color-key transparency.
        alpha=im.getchannel('A').point(lambda x:255 if x>=100 else 0);im.putalpha(alpha)
        im.save(out/f'{state}{"-pressed" if pressed else ""}.png')

# Preserve the original circle/play silhouette; update its palette only.
icon=Image.new('RGBA',(1024,1024),'#080d1b');d=ImageDraw.Draw(icon)
d.ellipse((20*4,20*4,237*4,237*4),fill='#12303e')
d.ellipse((20*4,20*4,237*4,237*4),outline='#75d7f3',width=11*4)
d.polygon([(101*4,72*4),(101*4,185*4),(187*4,128*4)],fill='#75d7f3')
icon=icon.resize((256,256),Image.Resampling.LANCZOS)
sizes=[(s,s) for s in (16,24,32,48,64,128,256)]
icon.save(out/'app.png');icon.save(out/'app.ico',sizes=sizes)
icon.save(out.parent/'icon.ico',sizes=sizes)
# Keep the standard Windows folder artwork, changing only gold to cyan.
import colorsys
folder=Image.open(out/'folder-base.png').convert('RGBA')
pixels=[]
for r,g,b,a in folder.getdata():
    h,s,v=colorsys.rgb_to_hsv(r/255,g/255,b/255)
    if a and .03<h<.20 and s>.08:
        r,g,b=(round(c*255) for c in colorsys.hsv_to_rgb(.54,s*.72,v))
    pixels.append((r,g,b,a))
folder.putdata(pixels)
for name in ('input','output'):
    folder.save(out/(name+'.png'));folder.save(out/(name+'.ico'),sizes=sizes)

