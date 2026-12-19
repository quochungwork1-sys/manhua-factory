"""One-video work progress from same-stage timings and live encoder frames."""
import time,math
from pathlib import Path
from statistics import median
from storage import read,inside
STEPS=('materialize','tts','align','timeline','render','verify')

def positive(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) and v>0

def current_video(state,queue):
    jobs=[j for j in queue.get('jobs',[]) if j.get('ready') and not j.get('deleted')]
    return next((j for j in jobs if j['id']==state.get('current_job')),None) or next((j for j in jobs if state.get('jobs',{}).get(j['id'],{}).get('status')!='completed'),jobs[-1] if jobs else None)

def video_step_counter(state,queue):
    job=current_video(state,queue)
    if not job:return '0/6'
    row=state.get('jobs',{}).get(job['id'],{})
    if row.get('digest')!=job.get('digest'):return '0/6'
    if row.get('status')=='completed':return '6/6'
    if row.get('step') in STEPS:return f"{STEPS.index(row['step'])+1}/6"
    return f"{sum(row.get('steps',{}).get(k)=='done' for k in STEPS)}/6"

def step_estimate(state,runtime,step):
    units=runtime.get('step_units',{}).get(step);samples=[];fallback=[]
    for row in state.get('jobs',{}).values():
        sec=row.get('step_seconds',{}).get(step);old=row.get('step_units',{}).get(step)
        if not positive(sec) or row.get('steps',{}).get(step)!='done':continue
        fallback.append(sec)
        if positive(units) and positive(old):samples.append(sec*units/old)
        elif not positive(units):samples.append(sec)
    samples=samples or fallback
    return median(samples[-20:]) if samples else None

def render_progress_stats(root,state,queue,now=None):
    if state.get('status')!='running' or state.get('step')!='render':return None
    job=current_video(state,queue)
    if not job:return None
    row=state.get('jobs',{}).get(job['id'],{});start=row.get('step_started_epoch')
    if row.get('digest')!=job.get('digest') or not positive(start):return None
    now=time.time() if now is None else now;root=Path(root)
    project=inside(root/job['path'],root/'projects').parent;t=read(project/'timeline.json',{});shots=t.get('shots',[])
    if t.get('edit'):
        live=read(root/'tool/cache/jobs'/job['id']/'render/edit-progress.json',{})
        if live.get('luc',0)<start:return {'fraction':0.,'seconds':None,'rates':{}}
        return {'fraction':min(.995,live['phan']),'seconds':None,'rates':{}}
    if not shots:return None
    fps=t['fps'];cf=t.get('transition_frames',12);counts=[]
    for b in shots[1:]:
        effect=b.get('transition_in','auto')
        if effect=='auto':effect='fade' if t.get('transition_policy')=='crossfade' else b.get('motion','fade')
        counts.append(round(.4*fps) if effect!='fade' and t.get('motion_transition_seconds')==.4 else cf)
    frames=[round(s['end']*fps)-round(s['start']*fps)+(counts[i] if i<len(counts) else 0) for i,s in enumerate(shots)]
    final=t.get('content_frames',round(shots[-1]['end']*fps));work=root/'tool/cache/jobs'/job['id']/'render';rates={k:[] for k in ('scene','transition','visual','final')}
    for r in state.get('jobs',{}).values():
        for kind,rate in r.get('render_rates',{}).items():
            if kind in rates and positive(rate):rates[kind].append(rate)
    def measure(name,total,kind,cached=False):
        log=work/name;timing=read(Path(str(log)+'.timing.json'),{})
        if timing.get('success') and timing.get('finished',0)>=start and positive(timing.get('seconds')) and positive(timing.get('frames')):
            rates[kind].append(timing['seconds']/timing['frames']);return float(total)
        begin=read(Path(str(log)+'.started.json'),{})
        if cached and begin.get('started',0)<start:return float(total)
        progress=Path(str(log)+'.progress')
        try:
            if begin.get('started',0)<start or progress.stat().st_mtime<start:return 0.
            data=progress.read_text(encoding='utf-8').splitlines();values=[int(v.split('=',1)[1]) for v in data if v.startswith('frame=')]
            n=min(total,max(values,default=0));elapsed=now-begin['started']
            if kind=='transition':
                fresh=dict(v.split('=',1) for v in data if '=' in v)
                if float(fresh.get('fresh_frames',0))>0 and float(fresh.get('fresh_seconds',0))>0:rates[kind].append(float(fresh['fresh_seconds'])/float(fresh['fresh_frames']))
            elif n>=max(10,fps/2) and elapsed>=1:rates[kind].append(elapsed/n)
            return float(n)
        except (OSError,ValueError,KeyError):return 0.
    done=[]
    for i,total in enumerate(frames):
        sig=work/f'scene-{i:02}.json';done.append(measure(f'scene-{i:02}.log',total,'scene',sig.exists() and sig.with_suffix('.mp4').is_file()))
    transition_total=sum(counts) if any(s.get('transition_in')!='fade' for s in shots[1:]) else 0
    transition=measure('transition-build.log',transition_total,'transition',False) if transition_total else 0
    visual=measure('transitions.log',final,'visual',(work/'visual.signature.json').exists());encoded=measure('final.render.log',final,'final')
    remain={'scene':sum(n-d for n,d in zip(frames,done)),'transition':transition_total-transition,'visual':final-visual,'final':final-encoded};known=True;eta=0.
    for kind,amount in remain.items():
        if amount<=0:continue
        if not rates[kind]:known=False;continue
        eta+=amount*median(rates[kind][-20:])
    return {'fraction':min(.995,(sum(done)+transition*4+visual+encoded*2)/max(1,sum(frames)+transition_total*4+final*3)),'seconds':max(1,round(eta)) if known else None,'rates':{k:median(v[-20:]) for k,v in rates.items() if v}}

def render_eta_seconds(root,state,queue,now=None):
    stats=render_progress_stats(root,state,queue,now)
    return stats['seconds'] if stats else None

def video_progress(state,queue,now=None,render_seconds=None,render_fraction=None):
    job=current_video(state,queue)
    if not job:return 0.,'--:--:--'
    row=state.get('jobs',{}).get(job['id'],{})
    if row.get('digest')!=job.get('digest'):return 0.,'--:--:--'
    if row.get('status')=='completed':return 1.,'00:00:00'
    done=[s for s in STEPS if row.get('steps',{}).get(s)=='done'];current=row.get('step');now=time.time() if now is None else now
    estimates={s:step_estimate(state,row,s) for s in STEPS}
    # Display weights only. Never turn a prior into fabricated ETA seconds.
    weights=estimates if all(positive(v) for v in estimates.values()) else dict(zip(STEPS,(2,15,15,1,66,1)))
    finished=sum(weights[s] for s in done);elapsed=max(0,now-row.get('step_started_epoch',now))
    if current not in done and current in STEPS:
        part=max(0,min(.995,render_fraction)) if current=='render' and render_fraction is not None else min(.95,elapsed/estimates[current]) if positive(estimates[current]) else 0.
        finished+=weights[current]*part
    fraction=min(.995,finished/sum(weights.values()))
    if state.get('status')!='running':return fraction,'--:--:--'
    remaining=0.
    for step in STEPS:
        if step in done:continue
        estimate=render_seconds if step==current=='render' and render_seconds is not None else estimates[step]
        if estimate is None:return fraction,'--:--:--'
        if step==current and not (step=='render' and render_seconds is not None):
            estimate-=elapsed
            if estimate<=0:return fraction,'--:--:--'
        remaining+=estimate
    hours,rest=divmod(max(1,round(remaining)),3600);minutes,seconds=divmod(rest,60)
    return fraction,f'{hours:02}:{minutes:02}:{seconds:02}'
