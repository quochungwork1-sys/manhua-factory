"""Small throwaway workspace for editor tests: drawn pictures, a tone instead of speech."""
import hashlib,io,json,os,random,shutil,subprocess,sys,zipfile
from pathlib import Path
from PIL import Image,ImageDraw

TOOL=Path(__file__).resolve().parent
OWNER=TOOL.parents[3]
TTS='''import json,sys,wave,math,re,os
from pathlib import Path
import numpy as np
R=Path(sys.argv[1]);t=json.loads((R/'narration.json').read_text(encoding='utf-8'));(R/'audio').mkdir(exist_ok=True);rows=[]
if os.environ.get('GIA_LAP_TTS_LOI'):raise SystemExit('Khong ket noi')
for i,x in enumerate(t):
    n=int(48000*(.2*len(x.split())+.1));a=(6000*np.sin(np.arange(n)*2*math.pi*(200+40*i)/48000)).astype('<i2');p=R/'audio'/f'{i+1:02}.wav'
    with wave.open(str(p),'wb') as f:f.setparams((1,2,48000,0,'NONE','not compressed'));f.writeframes(a.tobytes())
    rows.append({'index':i+1,'text':x,'wav':'audio/'+p.name,'duration':n/48000,'speech_rhythm_version':1,'speech_speed':1.15})
(R/'audio/phrases.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
'''
ALIGN='''import json,sys
from pathlib import Path
R=Path(sys.argv[1]);rows=json.loads((R/'audio/phrases.json').read_text(encoding='utf-8'))
for r in rows:r['words']=[{'text':w,'start':.05+.2*i,'end':.05+.2*i+.18} for i,w in enumerate(r['text'].split())]
(R/'audio/aligned.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
'''
LINES=['Anh hùng mở cánh cửa đá rất cũ.','Phía sau là một con rồng đang ngủ say.']


def picture(seed,w=800,h=1440):
    rng=random.Random(seed);im=Image.new('RGB',(w,h),tuple(rng.randrange(60,200) for _ in range(3)));d=ImageDraw.Draw(im)
    for _ in range(40):
        x,y=rng.randrange(w),rng.randrange(h);d.ellipse((x,y,x+rng.randrange(20,260),y+rng.randrange(20,260)),fill=tuple(rng.randrange(256) for _ in range(3)))
    out=io.BytesIO();im.save(out,'JPEG',quality=90);return out.getvalue()


def job(n,book):
    keys=lambda a,b:[{'at':0,'scale':a,'x':.5,'y':.4},{'at':1,'scale':b,'x':.5,'y':.6}]
    text=[t.replace('rồng',f'rồng số {n}') for t in LINES]
    shot=lambda i,**k:{'recipe':{'source_ids':[f'p{i}'],'crop':[0,0,800,1400]},'from_phrase':0,'to_phrase':0,'fit':'safe_fill','motion':'zoom_in','easing':'linear','purpose':'Thử','subject':f'Cảnh thử {i}','keyframes':keys(1.0,1.05),'transition_in':'zoom_in',**k}
    cover={'fit':'contain','keyframes':[{'at':0,'scale':1,'x':.5,'y':.5},{'at':1,'scale':1.05,'x':.5,'y':.5}]}
    return {'schema':1,'id':f'video-{n:03}','title':f'Video thử {n}','narration':[{'role':'hook','text':text[0]},{'role':'body','text':text[1]},{'role':'ending_title','text':f'Tên truyện là "{book}".'}],
        'editorial':{'hook':text[0],'causal_thread':'Thử','cliffhanger':'Thử','camera_contract':'portrait_full_frame_v1','image_anchor_mode':'word_cues','difference_from_other_videos':str(n)},
        'source_ids':['p0','p1','p2','p3'],'bgm_enabled':False,
        'shots':[shot(0,to_cue='cánh cửa'),shot(1,from_cue='cánh cửa',to_phrase=1,transition_in='swipe_left'),shot(2,from_phrase=1,to_phrase=2),shot(3,from_phrase=2,to_phrase=3,transition_in='fade',**cover)]}


def build(folder,videos=2,skill=None):
    root=Path(folder)/'Project Edit Video';system=root/'projects/000_system';book='Truyện Thử';story=root/'input/Manhuavn'/book
    for p in (story,root/'output',system/'runtime',system/'tool/cache/models'):p.mkdir(parents=True)
    (system/'layout.json').write_text(json.dumps({'version':2,'workflow':'task-v2','tool':'projects/000_system/tool','runtime':'projects/000_system/runtime'}))
    for p in TOOL.glob('*.py'):shutil.copy2(p,system/'tool'/p.name)
    subprocess.run(['cmd','/c','mklink','/J',str(root/'tool'),str(system/'tool')],check=True,capture_output=True)
    scripts=Path(folder)/'manhua-video-edit/scripts';shutil.copytree(skill or OWNER/'manhua-video-edit/scripts',scripts,ignore=shutil.ignore_patterns('__pycache__'))
    (scripts/'tts.py').write_text(TTS,encoding='utf-8');(scripts/'align.py').write_text(ALIGN,encoding='utf-8')
    profiles=scripts.parent/'profiles';profiles.mkdir(exist_ok=True)
    caption={'font':'Arial','size':60,'x':.5,'y':.745,'black_outline':3,'outer_outline':4}
    (profiles/'default.json').write_text(json.dumps({'width':360,'height':640,'fps':30,'transition_frames':6,'transition_policy':'follow_incoming','motion_transition_seconds':.4,'camera':{'max_scale':1.2,'scale_rate':.1},'caption':caption,'logo_box':[.4,.14]}),encoding='utf-8')
    logo=Path(folder)/'logo.png';Image.new('RGBA',(200,60),(255,60,140,255)).save(logo)
    settings={'python':sys.executable,'skill_root':str(scripts.parent),'model_dir':str(system/'tool/cache/models'),'platform_logos':{'Manhuavn':str(logo)},'thumbnail_required':True,'workflow':'task-v2','allow_test_resolution':True,'auto_clean_job_cache':True,'archive_input_after_verified_render':False}
    (system/'runtime/settings.json').write_text(json.dumps(settings),encoding='utf-8')
    raw=[picture(i) for i in range(4)];chapter=f'{book} chap 1_files.zip'
    with zipfile.ZipFile(story/chapter,'w') as z:
        for i,r in enumerate(raw):z.writestr(f'{i:03}.jpg',r)
    files={};manifest={'format':'manhua-manual-package','version':1,'package_id':'goi-thu-'+hashlib.sha256(str(folder).encode()).hexdigest()[:8],'generation':1,'book_title':book,'requested_videos':videos,
        'source_archives':[{'id':'a1','filename':chapter}],'source_images':[{'id':f'p{i}','archive_id':'a1','member':f'{i:03}.jpg','width':800,'height':1440,'chapter_id':'c1','reading_order':i} for i in range(4)],
        'chapters':[{'id':'c1','title':'Chap 1','source_ids':[f'p{i}' for i in range(4)]}],'videos':[],'summary':'story-summary.json'}
    for n in range(1,videos+1):
        j=job(n,book);base='videos/'+j['id'];files[base+'/job.json']=j;files[base+'/thumbnail.json']={'schema':1,'shot_indices':[2,0],'reviewed':True,'selection_reason':'Thử'};manifest['videos'].append({'id':j['id'],'job':base+'/job.json','thumbnail':base+'/thumbnail.json'})
    files['story-summary.json']={'book_title':book,'chapters':[{'chapter_id':'c1','summary':'Thử','characters':['Anh hùng'],'highlights':[{'description':'Thử','source_ids':['p0']}]}]};files['manifest.json']=manifest
    task=story/'thu_c1_tac-vu.zip'
    with zipfile.ZipFile(task,'w',zipfile.ZIP_DEFLATED) as z:
        for name,value in files.items():z.writestr(name,json.dumps(value,ensure_ascii=False))
    return root,task


def run(root,env=None):
    done=subprocess.run([sys.executable,str(root/'projects/000_system/tool/worker.py'),'--root',str(root)],env={**os.environ,'PYTHONUTF8':'1',**(env or {})},capture_output=True,text=True,encoding='utf-8')
    state=json.loads((root/'projects/000_system/tool/cache/run_state.json').read_text(encoding='utf-8'))
    if done.returncode:raise RuntimeError(done.stdout+done.stderr+json.dumps(state,ensure_ascii=False))
    return state


def setting(root,**values):
    path=root/'projects/000_system/runtime/settings.json';data=json.loads(path.read_text(encoding='utf-8'));data.update(values);path.write_text(json.dumps(data),encoding='utf-8')


def frames(mp4,w=90,h=160):
    """Every decoded frame, small: enough to compare pictures."""
    import numpy as np
    raw=subprocess.run(['ffmpeg','-v','error','-i',str(mp4),'-vf',f'scale={w}:{h}','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],capture_output=True,check=True).stdout
    return np.frombuffer(raw,dtype='uint8').reshape(-1,h,w,3).astype('int16')
