"""Use the verified LAN API with its fixed voice; retain original and processed speech."""
import json,sys,subprocess,wave,time,hashlib,os
from pathlib import Path
import requests
from tts_http import get as tts_get
import numpy as np
import argparse
from urllib.parse import urlsplit
from speech_rhythm import fragments,pause_seconds,padding_samples,SPEED,SAMPLE_RATE,EDGE_SAMPLES
TTS_URL=os.environ.get('CODEX_TTS_URL','http://192.168.1.67:8002/api2/convert-tts')
TTS_ORIGIN='{0.scheme}://{0.netloc}'.format(urlsplit(TTS_URL))
p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path)
ROOT=p.parse_args().project.resolve()
sys.stdout.reconfigure(encoding='utf-8')
texts=json.loads((ROOT/'narration.json').read_text(encoding='utf-8'))
rows=[]
cache=Path(os.environ.get('CODEX_TTS_CACHE',str(ROOT/'audio')));cache.mkdir(parents=True,exist_ok=True)
temp_audio=Path(os.environ.get('CODEX_AUDIO_CACHE',str(ROOT/'audio')));temp_audio.mkdir(parents=True,exist_ok=True)
(ROOT/'audio').mkdir(exist_ok=True)
rhythm_file=ROOT/'audio/speech-rhythm.json'
pauses=json.loads(rhythm_file.read_text(encoding='utf-8')) if rhythm_file.exists() else {}
for i,text in enumerate(texts):
    parts=fragments(text)
    if not parts:raise ValueError('Empty TTS text')
    wav=ROOT/'audio'/f'{i+1:02}.wav'
    chunks=[]
    for part_index,(spoken_text,full_stop) in enumerate(parts):
        digest=hashlib.sha256(spoken_text.encode()).hexdigest()[:12]
        original=cache/f'{digest}-original.mp3'
        if not original.exists():
            try:
                r=tts_get(TTS_URL,params={'input_text':spoken_text},timeout=(5,180))
                data=r.json()
                url=data['download_link']
                if not url.startswith(TTS_ORIGIN+'/audio/'):
                    raise ValueError('Unexpected audio download origin')
                audio=tts_get(url,timeout=(5,60))
                temporary=original.with_suffix('.download')
                temporary.write_bytes(audio.content);temporary.replace(original)
            except requests.ConnectionError as e:
                raise SystemExit('Không kết nối được TTS. Vui lòng bật dịch vụ tại '+urlsplit(TTS_URL).netloc+' và kiểm tra mạng.') from e
        raw=temp_audio/f'{i+1:02}-{part_index:03}-trim.wav'
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(original),'-ac','1','-ar','48000','-c:a','pcm_s16le',str(raw)],check=True)
        with wave.open(str(raw),'rb') as f:
            samples=np.frombuffer(f.readframes(f.getnframes()),dtype='<i2').copy()
        active=np.flatnonzero(np.abs(samples.astype(np.int32))>65)
        if not len(active):raise ValueError('Silent TTS')
        # Preserve the original ellipsis tail instead of converting it to a stop.
        tail=len(samples) if spoken_text.rstrip('"”’').endswith(('...','…')) else min(len(samples),active[-1]+EDGE_SAMPLES+1)
        samples=samples[max(0,active[0]-EDGE_SAMPLES):tail]
        with wave.open(str(raw),'wb') as f:
            f.setparams((1,2,48000,0,'NONE','not compressed'));f.writeframes(samples.tobytes())
        processed=temp_audio/f'{i+1:02}-{part_index:03}-speed.wav'
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(raw),'-af',f'asetrate={round(SAMPLE_RATE*SPEED)},aresample={SAMPLE_RATE}','-c:a','pcm_s16le',str(processed)],check=True)
        with wave.open(str(processed),'rb') as f:chunks.append(f.readframes(f.getnframes()))
        if full_stop and (part_index<len(parts)-1 or i<len(texts)-1):
            key=f'{i}:{part_index}:{digest}'
            pause=pause_seconds(pauses,key)
            rhythm_file.write_text(json.dumps(pauses,indent=2),encoding='utf-8')
            chunks.append(b'\x00\x00'*padding_samples(pause))
    with wave.open(str(wav),'wb') as f:
        f.setparams((1,2,48000,0,'NONE','not compressed'))
        for chunk in chunks:f.writeframes(chunk)
    with wave.open(str(wav),'rb') as f:duration=f.getnframes()/f.getframerate()
    rows.append({'index':i+1,'text':text,'wav':str(wav.relative_to(ROOT)),'duration':duration,
                 'speech_rhythm_version':1,'speech_speed':SPEED})
    print(i+1,round(duration,3),flush=True)
(ROOT/'audio/phrases.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
print('Speech duration:',sum(r['duration'] for r in rows),'tokens:',sum(len(t.split()) for t in texts))
