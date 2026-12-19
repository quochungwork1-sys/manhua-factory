"""Camera geometry shared by the pre-export editor and its renderer.

``cam == 'goc'`` repeats edit_render's canvas formula so an untouched shot keeps
its picture. ``cam == 'tay'`` moves only across the real artwork; the editor
converts a shot to it the first time somebody changes the camera by hand.
"""
import math

MOTION_SECONDS=.45
END_SECONDS=.5


def frame_size(width,height):
    return (720,1280) if width<height else (1280,720)


def base_size(shot,w,h,iw,ih):
    """Size of the cropped artwork at scale 1, in motion-frame pixels."""
    contain=shot.get('fit')=='contain'
    if shot.get('fitk'):scale=min(iw/w,ih/h)*shot['fitk']
    else:
        safe=(iw,iw*1.25) if iw<ih else (ih,ih)
        tw,th=(iw,ih) if shot.get('full',True) and not contain else safe
        scale=(min if contain else max)(tw/w,th/h)
    rounding=math.floor if contain else math.ceil
    return max(2,rounding(round(w*scale/2,9))*2),max(2,rounding(round(h*scale/2,9))*2)


def canvas_size(fw,fh,iw,ih):
    uw,uh=(9,16) if iw<ih else (16,9)
    units=math.ceil(max(fw/uw,fh/uh,iw/uw,ih/uh))
    return uw*units,uh*units


def zoom_limit(fw,fh,iw,ih):
    """FFmpeg's zoompan stops at 10x of the canvas; stay inside it."""
    return max(1,min(3,9.99*iw/canvas_size(fw,fh,iw,ih)[0]))


def ease(u,name):
    if name=='speed_ramp':return u-math.sin(2*math.pi*u)/(2*math.pi)
    if name=='smooth':return u*u*(3-2*u)
    return u


def camera_at(keys,u,easing):
    u=min(max(u,0),1)
    a,b=next(((a,b) for a,b in zip(keys,keys[1:]) if u<=b['at']),(keys[-2],keys[-1]))
    q=ease(min(max((u-a['at'])/(b['at']-a['at']),0),1),easing)
    return {f:a[f]+(b[f]-a[f])*q for f in ('s','x','y')}


def window(shot,key,fw,fh,iw,ih):
    """Visible rectangle in artwork pixels: left, top, width, height."""
    vw,vh=iw/key['s'],ih/key['s']
    if shot.get('cam')=='goc':
        cw,ch=canvas_size(fw,fh,iw,ih);left=(cw-vw)*key['x'];top=(ch-vh)*key['y']
        if shot.get('prot'):
            l,t,r,b=shot['prot'];px,py=(cw-fw)/2,(ch-fh)/2
            left=max(0,min(cw-vw,min(px+l*fw,max(px+r*fw-vw,left))))
            top=max(0,min(ch-vh,min(py+t*fh,max(py+b*fh-vh,top))))
        return left-(cw-fw)/2,top-(ch-fh)/2,vw,vh
    return max(0,fw-vw)*key['x']+min(0,fw-vw)/2,max(0,fh-vh)*key['y']+min(0,fh-vh)/2,vw,vh


def effective(shot,w,h,frames,fps,timeline):
    """Resolve an authored shot into explicit keys: what edit_render really shows."""
    iw,ih=frame_size(timeline['width'],timeline['height'])
    camera=timeline.get('camera',{});limit=float(camera.get('max_scale',1.2));rate=float(camera.get('scale_rate',.1))
    keys=shot.get('keyframes');fit=shot.get('fit');fitk=None
    if keys:
        peak=max(k['scale'] for k in keys)
        if shot.get('ending_cover'):fitk=.90/peak
        elif fit=='contain' and shot.get('protected_region')==[0,0,1,1]:fitk=.94/peak
    result={'fit':'contain' if fit=='contain' else 'safe_fill','fitk':fitk,
            'full':timeline.get('foreground_fit')=='full_frame' and fit=='safe_fill',
            'cam':'goc','prot':shot.get('protected_region') or None,'nhip':shot.get('easing','speed_ramp')}
    if shot.get('ending_cover'):result['fit']='contain'
    fw,fh=base_size(result,w,h,iw,ih);d=(frames-1)/fps
    if not keys:
        motion=shot.get('motion','zoom_in');zmax=1+min(limit-1,d*rate);fx,fy=shot.get('focus',[.5,.5])
        if fh>ih+2:keys=[(1,fx,1),(1,fx,0)] if motion=='pan_up' else [(1,fx,0),(1,fx,1)]
        elif fw>iw+2:keys=[(1,0,fy),(1,1,fy)] if motion=='pan_right' else [(1,1,fy),(1,0,fy)]
        else:keys=[(zmax,fx,fy),(1,fx,fy)] if motion=='zoom_out' else [(1,fx,fy),(zmax,fx,fy)]
        keys=[{'at':i,'scale':s,'x':x,'y':y} for i,(s,x,y) in enumerate(keys)]
    keys=[{'at':float(k['at']),'s':float(k['scale']),'x':float(k['x']),'y':float(k['y'])} for k in keys]
    for _ in range(3):
        for a,b in zip(keys,keys[1:]):
            allowed=max(.001,d*(b['at']-a['at']))*rate
            if b['s']-a['s']>allowed:b['s']=a['s']+allowed
            elif a['s']-b['s']>allowed:a['s']=b['s']+allowed
    if result['prot']:
        l,t,r,b=result['prot'];cap=min(iw/(fw*(r-l)),ih/(fh*(b-t)))
        for k in keys:k['s']=max(1e-3,min(k['s'],cap))
    comp=shot.get('composition')
    if isinstance(comp,dict) and comp.get('camera_mode')=='edge_pan_v12':result.update(cam='tay',prot=None)
    result['k']=keys
    return result


def motion_state(name,u):
    """Entrance pose at u=0 settling to rest at u=1; exits run it backwards."""
    v=1-u
    if name=='nay':return {'s':.72+.28*(1 if u>=1 else 1-math.exp(-6*u)*math.cos(13*u))}
    if name=='day':return {'s':1+.45*v**3}
    if name=='len':return {'y':.6*v**3}
    if name=='ngang':return {'x':.6*v**3}
    if name=='rung':return {'x':.03*v*math.sin(u*55),'y':.022*v*math.cos(u*47),'s':1.05}
    if name=='xoay':return {'r':.16*v**3,'s':1+.18*v**2}
    if name=='chop':return {'f':v**2*.9}
    return {}


MOTIONS=('khong','nay','day','len','ngang','rung','xoay','chop')


def motion_at(shot,n,frames,fps):
    """Pose for frame n; frames past the shot's end (under a transition) hold the last one."""
    d=frames/fps;T=min(MOTION_SECONDS,d/2);t=n/fps;first,last=shot.get('mv') or ('khong','khong')
    if t<T and first!='khong':return motion_state(first,t/T)
    if t>d-T and last!='khong':return motion_state(last,max(0,(d-t)/T))
    return {}


def transition_frames(shots,index,fps):
    """Frames shared with the previous shot (or black, for the first one)."""
    shot=shots[index]
    if shot.get('tr','cat')=='cat':return 0
    return max(2,min(round(shot.get('td',.4)*fps),int(shot['f']*.9)))
