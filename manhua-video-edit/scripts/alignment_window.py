"""Bound inference audio to Whisper's window; map measured DTW times back."""
import subprocess
import numpy as np

SAMPLE_RATE=16000
WINDOW_SECONDS=28.0

def model_audio(audio):
    audio=np.asarray(audio,dtype=np.float32)
    if not len(audio):raise ValueError('Empty alignment audio')
    if len(audio)<=round(WINDOW_SECONDS*SAMPLE_RATE):return audio,1.
    factor=len(audio)/(WINDOW_SECONDS*SAMPLE_RATE)
    remaining=factor;filters=[]
    while remaining>2:
        filters.append('atempo=2');remaining/=2
    filters.append(f'atempo={remaining:.12g}')
    result=subprocess.run(['ffmpeg','-v','error','-f','f32le','-ar',str(SAMPLE_RATE),'-ac','1','-i','pipe:0',
                           '-af',','.join(filters),'-f','f32le','-ar',str(SAMPLE_RATE),'-ac','1','pipe:1'],
                          input=audio.astype('<f4',copy=False).tobytes(),capture_output=True,check=True)
    bounded=np.frombuffer(result.stdout,dtype='<f4')
    if not len(bounded) or len(bounded)>29.5*SAMPLE_RATE:raise ValueError('Alignment inference audio exceeds model window')
    return bounded,len(audio)/len(bounded)

def align_audio(model,tokenizer,audio,text,**options):
    bounded,ratio=model_audio(audio)
    features=model.feature_extractor(bounded)
    if features.shape[-1]>3000:raise ValueError('Alignment features exceed 3000 frames')
    frames=min(features.shape[-1]-1,len(bounded)//160)
    encoded=model.encode(features)
    aligned=model.find_alignment(tokenizer,[tokenizer.encode(' '+text)],encoded,[frames],**options)[0]
    return [{**word,'start':float(word['start'])*ratio,'end':float(word['end'])*ratio} for word in aligned]
