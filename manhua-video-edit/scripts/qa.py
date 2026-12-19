"""Compact reusable output checks and review contact sheet."""
from pathlib import Path
import argparse,json,subprocess,re,wave
from PIL import Image,ImageDraw
import numpy as np
p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path);a=p.parse_args()
root=a.project.resolve();m=json.loads((root/'timeline.json').read_text(encoding='utf-8'));video=root/m['output']
def call(args):return subprocess.run([str(x) for x in args],capture_output=True,check=True)
info=json.loads(call(['ffprobe','-v','error','-show_streams','-show_format','-of','json',video]).stdout)
v=next(x for x in info['streams'] if x['codec_type']=='video')
n,d=map(int,v['avg_frame_rate'].split('/'))
assert (v['width'],v['height'],int(v['nb_frames']))==(m['width'],m['height'],round(m['duration']*m['fps']))
assert abs(n/d-m['fps'])<1e-8 and abs(float(info['format']['duration'])-m['duration'])<.05
logo=Image.open(root/'intermediate/logo.png').convert('RGBA');alpha=logo.getchannel('A')
assert alpha.getextrema()[0]==0,'Prepared logo has no transparent pixels'
audit=json.loads((root/'motion-audit.json').read_text(encoding='utf-8'))
zooms=[s for s in audit if s['motion'].startswith('zoom')]
assert all(2<=len(s['keyframes'])<=3 for s in zooms)
if not m.get('bgm_enabled',False):
    with wave.open(str(root/'intermediate/mix.wav')) as f:mix=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2')
    expected=np.zeros(round(m['content_frames']/m['fps']*48000),dtype=float)
    for phrase in m['phrases']:
        with wave.open(str(root/phrase['wav'])) as f:samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').astype(float)/32768
        start=round(phrase['start']*48000);expected[start:start+len(samples)]+=samples*.92
    # This profile uses no limiter reduction; fail rather than silently accept music.
    reference=(np.clip(expected,-.99,.99)*32767).astype('<i2')
    assert np.max(np.abs(mix[:len(reference)].astype(int)-reference.astype(int)))<=1,'Content mix differs from voice-only reference'
times=[.2,.8,1.6,m['duration']*.3,m['duration']*.55,m['duration']*.7,m['phrases'][-2]['start']+.8,m['phrases'][-1]['start']+.8,m['content_frames']/m['fps']+2]
sheet=Image.new('RGB',(1080,1980),'#dddddd');draw=ImageDraw.Draw(sheet)
for i,t in enumerate(times):
    dest=root/'review'/f'check-{i:02}.jpg'
    call(['ffmpeg','-v','error','-y','-ss',min(t,m['duration']-.05),'-i',video,'-frames:v','1','-vf','scale=360:640',dest])
    x=i%3*360;y=i//3*660
    sheet.paste(Image.open(dest),(x,y+20));draw.text((x+4,y+2),f'{t:.2f}s',fill='black')
sheet.save(root/'review/final-contact-sheet.jpg',quality=94)
levels=call(['ffmpeg','-hide_banner','-i',video,'-af','volumedetect','-vn','-f','null','NUL']).stderr.decode('utf-8',errors='replace')
peak=re.search(r'max_volume: ([\-\d.]+) dB',levels)
report={'duration':float(info['format']['duration']),'frames':int(v['nb_frames']),'fps':n/d,'size':[v['width'],v['height']],'bgm_enabled':m.get('bgm_enabled',False),'logo_alpha':list(alpha.getextrema()),'two_key_zoom_scenes':len(zooms),'peak_db':float(peak.group(1)) if peak else None,'human_audio_review':'pending'}
(root/'review/qa.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
