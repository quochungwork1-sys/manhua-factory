"""Compact display text; counters show completed videos in the selected batch."""
def ready_jobs(queue):
    return [j for j in queue.get('jobs',[]) if j.get('ready') and not j.get('deleted')]


def exported_count(state, queue):
    return sum(state.get('jobs',{}).get(j['id'],{}).get('status')=='completed' and state.get('jobs',{}).get(j['id'],{}).get('digest')==j.get('digest') for j in ready_jobs(queue))


def queue_exported(state, queue):
    jobs=ready_jobs(queue)
    return bool(jobs) and exported_count(state,queue)==len(jobs)


def tts_offline(state):
    """Only the worker's TTS connection failure gets the muted speaker."""
    return bool(state.get('tts_error')) or 'Không kết nối TTS ' in state.get('message','')


def visual_state(state, queue, active=False, paused=False):
    """Purple means an actual pause; awaiting new source plans is independent."""
    status=state.get('status','idle')
    if active:return 'paused' if paused else 'running'
    if status=='needs_attention' and tts_offline(state):return 'tts_offline'
    if status in {'needs_attention','needs_choice'}:return 'error'
    if status in {'paused','waiting_edit'}:return 'paused'
    if status=='completed' or (status=='waiting_plan' and queue_exported(state,queue)):return 'idle'
    return 'idle'


def status_line(state, queue, paused=False):
    jobs=ready_jobs(queue)
    total=len(jobs) if 'jobs' in queue else state.get('total',0)
    count=f'{exported_count(state,queue) if "jobs" in queue else state.get("completed",0)}/{total} VIDEO'
    status=state.get('status','idle')
    if paused or status=='paused':action='TẠM DỪNG'
    elif status=='completed':action='ĐÃ XONG MẺ'
    elif status=='waiting_edit':action='CHỜ CHỈNH'
    elif status=='needs_attention':action='CHƯA BẬT TTS' if tts_offline(state) else 'CẦN KIỂM TRA'
    elif status=='needs_choice':action='CHỜ CHỌN FILE TRÙNG'
    elif status=='waiting_plan':action='ĐÃ XUẤT XONG' if queue_exported(state,queue) else 'CHỜ KẾ HOẠCH'
    elif status=='waiting_render':action='CÒN VIDEO CHƯA XUẤT'
    elif status=='running':action={'materialize':'CHUẨN BỊ ẢNH','tts':'TẠO GIỌNG','align':'CĂN PHỤ ĐỀ','timeline':'XẾP TIMELINE','render':'DỰNG VIDEO','verify':'KIỂM TRA VIDEO'}.get(state.get('step'),'ĐANG XỬ LÝ')
    else:action='SẴN SÀNG' if total else 'CHƯA CÓ VIDEO'
    return f'{action}  ·  {count}'


def progress_state(state, queue):
    """Checkpoint progress, with an ETA only after measured work in this run."""
    import time
    steps=('materialize','tts','align','timeline','render','verify')
    jobs=ready_jobs(queue)
    if not jobs:return 0.0, 'CHƯA CÓ TÁC VỤ'
    done=0
    for job in jobs:
        runtime=state.get('jobs',{}).get(job['id'],{})
        if runtime.get('digest')!=job.get('digest'):continue
        done+=len(steps) if runtime.get('status')=='completed' else sum(runtime.get('steps',{}).get(s)=='done' for s in steps)
    fraction=done/(len(jobs)*len(steps))
    if fraction==1:return 1.0,'CÒN BỘ CHỜ KẾ HOẠCH' if state.get('status')=='waiting_plan' else 'XONG VIDEO ĐÃ GIAO'
    if state.get('status')=='paused':return fraction,'TẠM DỪNG'
    elapsed=time.time()-state.get('run_started_epoch',time.time())
    measured=done-state.get('run_start_units',done)
    if state.get('status')=='running' and measured>0 and elapsed>0:
        remaining=elapsed/measured*(len(jobs)*len(steps)-done)
        return fraction,f'~{max(1,round(remaining/60))} PHÚT CÒN LẠI'
    return fraction,'ĐANG ƯỚC TÍNH' if state.get('status')=='running' else 'CHƯA HOÀN THÀNH'


# Workload-aware implementation shared with the worker and UI.
from progress_metrics import render_eta_seconds,video_progress,video_step_counter,render_progress_stats
