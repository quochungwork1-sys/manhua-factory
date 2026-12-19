"""Re-align difficult spans using measured DTW boundaries, never estimated timing."""
import math,re


def realign_recognized(audio,text,recognized,align,sample_rate=16000):
    """Split at a measured ASR word with a matching three-word context."""
    import difflib,unicodedata
    def key(s):
        s=unicodedata.normalize('NFD',s.casefold().replace('đ','d'))
        return ''.join(c for c in s if c.isalnum())
    tokens=text.split();expected=[key(t) for t in tokens]
    observed=[key(w['word']) for w in recognized]
    candidates=[]
    for block in difflib.SequenceMatcher(None,expected,observed,autojunk=False).get_matching_blocks():
        if block.size<3:continue
        for offset in range(1,block.size):
            i,j=block.a+offset,block.b+offset
            start=float(recognized[j]['start']);end=float(recognized[j]['end'])
            if 2<=i<=len(tokens)-2 and math.isfinite(start) and math.isfinite(end) and 0<start<end<len(audio)/sample_rate:
                candidates.append((abs(i-len(tokens)/2),i,round(start*sample_rate)))
    for _,i,frame in sorted(candidates)[:8]:
        try:
            first=realign_spans(audio[:frame],' '.join(tokens[:i]),align,sample_rate)
            second=realign_spans(audio[frame:],' '.join(tokens[i:]),align,sample_rate)
            for word in second:word['start']+=frame/sample_rate;word['end']+=frame/sample_rate
            words=first+second
            if valid_words(words,text,len(audio)/sample_rate):return words
        except ValueError:continue
    raise ValueError('Không tìm được mốc nhận dạng đủ tin cậy để alignment lại')

def merge_words(aligned,duration,offset=0.,speed=1.):
    words=[]
    for a in aligned:
        text=a['word'];start=offset+max(0.,float(a['start'])*speed);end=offset+min(duration,float(a['end'])*speed)
        if text.strip() and not re.search(r'\w',text,re.UNICODE) and words:
            words[-1]['text']+=text;words[-1]['end']=end
        elif text.startswith(' ') or not words:
            words.append(dict(text=text.strip(),start=start,end=end,probability=float(a.get('probability',0))))
        else:words[-1]['text']+=text;words[-1]['end']=end
    return words


def valid_words(words,text,duration):
    if not words or ''.join(w['text'] for w in words).replace(' ','')!=''.join(text.split()):return False
    previous=0.
    for w in words:
        start,end=w['start'],w['end']
        if not math.isfinite(start) or not math.isfinite(end) or start<previous-1e-6 or end<=start or end>duration+1e-6:return False
        previous=end
    return True


def realign_spans(audio,text,align,sample_rate=16000,depth=0):
    duration=len(audio)/sample_rate
    words=merge_words(align(audio,text),duration)
    if valid_words(words,text,duration):return words
    if depth>=6 or len(words)<2 or ''.join(w['text'] for w in words).replace(' ','')!=''.join(text.split()):
        raise ValueError('Không tìm được timing DTW hợp lệ cho đoạn lời')
    # Split only at an observed positive-duration word boundary, with no overlap.
    candidates=[]
    for i in range(1,len(words)):
        a,b=words[i-1],words[i]
        if a['end']>a['start'] and b['end']>b['start'] and a['end']<=b['start'] and 0<b['start']<duration:
            candidates.append(i)
    if not candidates:raise ValueError('Không có mốc audio thật để chia đoạn alignment')
    split=min(candidates,key=lambda i:abs(i-len(words)/2))
    frame=round(words[split]['start']*sample_rate);boundary=frame/sample_rate
    left=' '.join(w['text'] for w in words[:split]);right=' '.join(w['text'] for w in words[split:])
    first=realign_spans(audio[:frame],left,align,sample_rate,depth+1)
    second=realign_spans(audio[frame:],right,align,sample_rate,depth+1)
    for w in second:w['start']+=boundary;w['end']+=boundary
    combined=first+second
    if not valid_words(combined,text,duration):raise ValueError('Timing ghép đoạn không hợp lệ')
    return combined
