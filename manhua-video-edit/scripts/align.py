"""Forced alignment against exact Vietnamese transcript using Whisper attention + DTW."""
from pathlib import Path
import sys,json,re,subprocess,os,hashlib,math
import argparse
p=argparse.ArgumentParser(description=__doc__);p.add_argument('project',type=Path)
ROOT=p.parse_args().project.resolve()
SKILL_ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SKILL_ROOT/'.runtime'))
sys.stdout.reconfigure(encoding='utf-8')
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.tokenizer import Tokenizer
import numpy as np

models=Path(os.environ.get('CODEX_MODEL_DIR',str(SKILL_ROOT/'.models')))
cached=list((models/'models--Systran--faster-whisper-base/snapshots').glob('*/model.bin'))
model=WhisperModel(str(cached[0].parent) if cached else 'base',device='cpu',compute_type='int8',cpu_threads=6,download_root=str(models))
tokenizer=Tokenizer(model.hf_tokenizer,model.model.is_multilingual,task='transcribe',language='vi')
from alignment_retry import valid_words,realign_spans,merge_words,realign_recognized
from alignment_window import align_audio

def retry_words(row):
    # DTW is recomputed on real audio at different speeds, then mapped back.
    for speed in [.8,.67,1.1,.9,.5]:
        decoded=subprocess.run(['ffmpeg','-v','error','-i',str(ROOT/row['wav']),'-af',f'atempo={speed}','-ar','16000','-ac','1','-f','f32le','pipe:1'],capture_output=True,check=True)
        audio=np.frombuffer(decoded.stdout,dtype='<f4')
        aligned=align_audio(model,tokenizer,audio,row['text'])
        words=[]
        for a in aligned:
            text=a['word'];start=max(0.,float(a['start'])*speed);end=min(row['duration'],float(a['end'])*speed)
            if text.strip() and not re.search(r'\w',text,re.UNICODE) and words:
                words[-1]['text']+=text;words[-1]['end']=end
            elif text.startswith(' ') or not words:
                words.append(dict(text=text.strip(),start=start,end=end,probability=float(a['probability'])))
            else:words[-1]['text']+=text;words[-1]['end']=end
        print(row['index'],'retry speed',speed,'valid',valid_words(words,row['text'],row['duration']),flush=True)
        if valid_words(words,row['text'],row['duration']):return words
    decoded=subprocess.run(['ffmpeg','-v','error','-i',str(ROOT/row['wav']),'-ar','16000','-ac','1','-f','f32le','pipe:1'],capture_output=True,check=True)
    audio=np.frombuffer(decoded.stdout,dtype='<f4')
    def align_segment(samples,text):
        best=None;score=None
        for width in [7,3,1,11]:
            candidate=align_audio(model,tokenizer,samples,text,median_filter_width=width)
            words=merge_words(candidate,len(samples)/16000)
            if valid_words(words,text,len(samples)/16000):return candidate
            invalid=sum(not math.isfinite(w['start']) or not math.isfinite(w['end']) or w['end']<=w['start'] for w in words)
            if score is None or invalid<score:best=candidate;score=invalid
        return best
    try:
        words=realign_spans(audio,row['text'],align_segment)
        if valid_words(words,row['text'],row['duration']):
            print(row['index'],'retry measured DTW spans valid',flush=True)
            return words
    except ValueError as exc:
        print(row['index'],'retry DTW spans:',str(exc),flush=True)
    segments,_=model.transcribe(audio,language='vi',beam_size=3,word_timestamps=True)
    recognized=[{'word':w.word,'start':w.start,'end':w.end} for segment in segments for w in (segment.words or [])]
    try:
        words=realign_recognized(audio,row['text'],recognized,align_segment)
        print(row['index'],'retry recognized audio anchors valid',flush=True)
        return words
    except ValueError as exc:
        print(row['index'],'retry recognized anchors:',str(exc),flush=True)
    raise ValueError(f"Câu {row['index']}: timing không hợp lệ; chưa lưu checkpoint align")

rows=json.loads((ROOT/'audio/phrases.json').read_text(encoding='utf-8'))
result=[]
cache=Path(os.environ.get('CODEX_ALIGN_CACHE',str(ROOT/'audio/align-cache')));cache.mkdir(parents=True,exist_ok=True)
for row in rows:
    fingerprint=hashlib.sha256((ROOT/row['wav']).read_bytes()+row['text'].encode()).hexdigest()
    cached_row=cache/f'{fingerprint}.json'
    if cached_row.exists():
        previous=json.loads(cached_row.read_text(encoding='utf-8'))
        if valid_words(previous.get('words',[]),row['text'],row['duration']):
            row['words']=previous['words'];result.append(row);continue
    decoded=subprocess.run(['ffmpeg','-v','error','-i',str(ROOT/row['wav']),'-ar','16000','-ac','1','-f','f32le','pipe:1'],capture_output=True,check=True)
    audio=np.frombuffer(decoded.stdout,dtype='<f4')
    alignment=align_audio(model,tokenizer,audio,row['text'])
    # Retry difficult syllables at native pitch/speed before asking for any review.
    if any(a['end']<=a['start'] and re.search(r'\w',a['word']) for a in alignment):
        speech_speed=float(row.get('speech_speed',1.1))
        restored=subprocess.run(['ffmpeg','-v','error','-i',str(ROOT/row['wav']),'-af',f'asetrate={round(48000/speech_speed)},aresample=16000','-ac','1','-f','f32le','pipe:1'],capture_output=True,check=True)
        slower=np.frombuffer(restored.stdout,dtype='<f4')
        candidate=align_audio(model,tokenizer,slower,row['text'])
        if sum(a['end']<=a['start'] for a in candidate)<sum(a['end']<=a['start'] for a in alignment):
            restored_ratio=48000/round(48000/speech_speed)
            for a in candidate:a['start']/=restored_ratio;a['end']/=restored_ratio
            alignment=candidate
    # Tokenizer can separate punctuation, so merge it back into its spoken token.
    words=[]
    for a in alignment:
        text=a['word']
        if text.strip() and not re.search(r'\w',text,re.UNICODE) and words:
            words[-1]['text']+=text
            words[-1]['end']=float(a['end'])
        elif text.startswith(' ') or not words:
            words.append({'text':text.strip(),'start':float(a['start']),'end':float(a['end']),'probability':float(a['probability'])})
        else:
            words[-1]['text']+=text
            words[-1]['end']=float(a['end'])
    assert ''.join(w['text'] for w in words).replace(' ','') == ''.join(row['text'].split()), (row['index'],words)
    for w in words:
        w['end']=min(w['end'],row['duration'])
    if not valid_words(words,row['text'],row['duration']):words=retry_words(row)
    row['words']=words
    if all(w['end']>w['start'] for w in words):cached_row.write_text(json.dumps({'words':words},ensure_ascii=False),encoding='utf-8')
    result.append(row)
    print(row['index'],len(words),'words',flush=True)
temporary=ROOT/'audio/aligned.json.tmp'
temporary.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
temporary.replace(ROOT/'audio/aligned.json')
