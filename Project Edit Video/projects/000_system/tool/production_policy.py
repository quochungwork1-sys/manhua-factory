"""Measurable rules for newly imported plans; existing sealed plans stay unchanged."""
import math

VERSION='short-reel-20261113'


def within(value,low,high):
    """Accept floating-point roundoff at a boundary, not a larger range."""
    value=float(value)
    return math.isfinite(value) and (value>=low or math.isclose(value,low,rel_tol=0,abs_tol=1e-12)) and (value<=high or math.isclose(value,high,rel_tol=0,abs_tol=1e-12))


def current(job):
    return job.get('production_policy')==VERSION


def ending_cover(job,shot):
    n=len(job.get('narration',[]))
    return bool(n and job['narration'][-1].get('role')=='ending_title' and shot is job['shots'][-1] and shot.get('from_phrase')==n-1 and shot.get('to_phrase')==n and not shot.get('from_cue') and not shot.get('to_cue') and shot.get('fit')=='contain')


def validate_cover(shot):
    if shot.get('motion') not in {'zoom_in','zoom_out'}:raise ValueError('Bìa cuối cần zoom nhẹ, không pan')
    keys=shot.get('keyframes',[])
    if not keys or any(k['x']!=.5 or k['y']!=.5 or not 1<=k['scale']<=1.08 for k in keys):raise ValueError('Bìa cuối phải ở giữa; zoom trong 1–1.08')


def contained_window(shot):
    return shot.get('fit')=='contain' and shot.get('protected_region')==[0,0,1,1]


def validate_window(shot):
    keys=shot.get('keyframes',[])
    if shot.get('motion') not in {'zoom_in','zoom_out'} or len(keys) not in (2,3):raise ValueError('Cửa sổ giữ trọn cần zoom nhẹ với 2–3 keyframe')
    if any(k['x']!=.5 or k['y']!=.5 or not 1<=k['scale']<=1.04 for k in keys):raise ValueError('Cửa sổ giữ trọn phải ở giữa, zoom trong 1–1.04')


def validate_new_plan(job):
    for index,shot in enumerate(job.get('shots',[]),1):
        keys=shot.get('keyframes',[])
        if shot.get('motion')=='hold':raise ValueError(f'Shot {index}: job mới phải có chuyển động; xem CAMERA.md')
        if len(keys) not in (2,3):raise ValueError(f'Shot {index}: cần 2–3 keyframe rõ ràng')
        for a,b in zip(keys,keys[1:]):
            if all(float(a.get(k,0))==float(b.get(k,0)) for k in ('scale','x','y')):raise ValueError(f'Shot {index}: keyframe trùng tạo đoạn đứng im')
        if keys[0].get('at')!=0 or keys[-1].get('at')!=1 or any(b['at']<=a['at'] for a,b in zip(keys,keys[1:])):raise ValueError(f'Shot {index}: keyframe phải tăng từ 0 đến 1')
        for k in keys:
            if not all(math.isfinite(float(k[f])) for f in ['at','scale','x','y']) or not within(k['scale'],1,1.2) or not within(k['x'],0,1) or not within(k['y'],0,1):raise ValueError(f'Shot {index}: keyframe ngoài profile')
        transitions={'auto','fade','swipe_left','swipe_right','swipe_up','swipe_down','swipe_up_left','swipe_up_right','swipe_down_left','swipe_down_right','zoom_in','zoom_out'}
        if shot.get('transition_in') not in transitions:raise ValueError(f'Shot {index}: transition_in không hợp lệ')
        if shot.get('composition')=='paired_eyes':
            from inventory import validate_paired_eyes
            validate_paired_eyes(shot,keys);continue
        if ending_cover(job,shot):
            validate_cover(shot);continue
        if contained_window(shot):
            validate_window(shot);continue
        if shot.get('fit')!='safe_fill':raise ValueError(f'Shot {index}: cần safe_fill')
        _,_,w,h=shot['recipe']['crop'];fit=max(720/w,900/h);fw=math.ceil(w*fit/2)*2;fh=math.ceil(h*fit/2)*2
        diagonal={'pan_up_left','pan_up_right','pan_down_left','pan_down_right'};motion=shot.get('motion')
        if motion not in diagonal|{'pan_up','pan_down','pan_left','pan_right','zoom_in','zoom_out'}:raise ValueError(f'Shot {index}: motion không hợp lệ')
        if motion.startswith('pan') and max(k['scale'] for k in keys)-min(k['scale'] for k in keys)>1e-7:raise ValueError(f'Shot {index}: pan phải giữ scale')


def validate_duration(job,seconds,stage='timeline'):
    if not current(job):return
    if not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or seconds<=0:
        raise ValueError(f'Thời lượng {stage} {seconds!r}s không hợp lệ: cần số hữu hạn lớn hơn 0.')


def validate_timeline(job,timeline):
    if not current(job):return
    validate_duration(job,timeline['duration'])
    validate_duration(job,timeline['content_frames']/timeline['fps'],'content')
    rows=timeline.get('phrases',[])
    if rows:
        end=max(row['end'] for row in rows)
        if end>timeline['duration']:raise ValueError('Audio vượt khung timeline; không cắt voice để ép thời lượng')
