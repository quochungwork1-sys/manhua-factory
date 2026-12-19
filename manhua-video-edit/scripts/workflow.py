"""Reusable local workflow. Run --help; print compact status instead of asset contents."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import unquote,urlparse
import argparse,json,shutil,re,zipfile,stat,subprocess,sys
from PIL import Image,ImageOps,ImageDraw

SKILL=Path(__file__).resolve().parents[1]
PYTHON=sys.executable
if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8')
EXT={'.jpg','.jpeg','.png','.webp','.gif','.bmp','.tif','.tiff'}
def save(path,data):path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
def natural(path):return [int(x) if x.isdigit() else x.casefold() for x in re.split(r'(\d+)',str(path))]

def initialize(source,project,platform,target,duration,track_latest=True):
    source=source.resolve();project=project.resolve()
    if (project/'brief.json').exists():raise ValueError('Project already initialized; use status/resume')
    if not source.exists():raise FileNotFoundError(source)
    if duration is not None and duration<=0:raise ValueError('Duration must be positive')
    for d in ['source','panels','review','audio','art','handoff','output']:(project/d).mkdir(parents=True,exist_ok=True)
    candidates=[];missing=[]
    if source.is_file() and source.suffix.lower() in {'.html','.htm'}:
        class Parser(HTMLParser):
            def __init__(self):super().__init__();self.items=[]
            def handle_starttag(self,tag,attrs):
                if tag=='img':self.items.append(dict(attrs))
        p=Parser();p.feed(source.read_text(encoding='utf-8-sig',errors='replace'))
        selected=[a for a in p.items if a.get('data-index')]
        if not selected:selected=p.items
        for a in selected:
            found=None
            for field in ['src','data-src','data-original']:
                v=unquote(a.get(field,''))
                if not v or urlparse(v).scheme in ['http','https','data']:continue
                f=(source.parent/v).resolve()
                if f.is_file():found=f;break
            if found:candidates.append((found,{'alt':a.get('alt'),'html_index':a.get('data-index'),'url':a.get('data-original')}))
            else:missing.append({'alt':a.get('alt'),'src':a.get('src'),'url':a.get('data-original')})
        shutil.copy2(source,project/'source/chapter.html')
    else:
        directory=source
        if source.is_file() and source.suffix.lower()=='.zip':
            directory=project/'source/extracted';directory.mkdir(exist_ok=True)
            with zipfile.ZipFile(source) as z:
                for item in z.infolist():
                    dest=(directory/item.filename).resolve()
                    if not dest.is_relative_to(directory.resolve()) or stat.S_ISLNK(item.external_attr>>16):
                        raise ValueError('Unsafe ZIP member path')
                z.extractall(directory)
        elif source.is_file() and source.suffix.lower() in EXT:
            candidates=[(source,{})];directory=None
        elif not source.is_dir():raise ValueError('Source must be HTML, ZIP or image directory')
        if directory is not None:candidates=[(f,{}) for f in sorted(directory.rglob('*'),key=natural) if f.is_file() and f.suffix.lower() in EXT]
    records=[]
    for i,(f,meta) in enumerate(candidates,1):
        with Image.open(f) as im:
            normalized=ImageOps.exif_transpose(im)
            w,h=normalized.size
        dest=project/'panels'/f'{i:03}{f.suffix.lower()}'
        shutil.copy2(f,dest)
        records.append({'index':i,'path':dest.relative_to(project).as_posix(),'source':str(f),'width':w,'height':h,**meta})
    save(project/'source/panels.json',records);save(project/'source/missing.json',missing)
    for batch in range(0,len(records),16):
        sheet=Image.new('RGB',(1280,4*460),'#eeeeee');draw=ImageDraw.Draw(sheet)
        for j,row in enumerate(records[batch:batch+16]):
            x=j%4*320;y=j//4*460
            im=ImageOps.exif_transpose(Image.open(project/row['path'])).convert('RGB');im.thumbnail((310,425))
            sheet.paste(im,(x+(320-im.width)//2,y+30));draw.text((x+5,y+5),f"{row['index']:03} | {row['width']}x{row['height']}",fill='black')
        sheet.save(project/'review'/f'source-{batch//16+1:02}.jpg',quality=90)
    profile=json.loads((SKILL/'profiles/default.json').read_text(encoding='utf-8'))
    profile.pop('assets',None)
    profile.update(outro=None)
    save(project/'brief.json',{'source':str(source),'platform':platform,'target':target,'duration':duration,'source_count':len(records),'missing_count':len(missing),'bgm_requested':False})
    profile.update(duration=duration,output='output/final.mp4')
    save(project/'profile.json',profile)
    (SKILL/'projects').mkdir(exist_ok=True)
    if track_latest:save(SKILL/'projects/latest.json',{'project':str(project)})
    print(json.dumps({'project':str(project),'images':len(records),'missing':len(missing),'next':'Inspect contact sheets; write narration.json as an array of sentences.'}))

def schedule(project):
    m=json.loads((project/'profile.json').read_text(encoding='utf-8'))
    rows=json.loads((project/'audio/aligned.json').read_text(encoding='utf-8'))
    fps=m['fps']
    outro=0
    if m.get('outro'):
        probe=json.loads(subprocess.run(['ffprobe','-v','error','-show_format','-of','json',str(project/m['outro'])],capture_output=True,check=True).stdout)
        outro=round(float(probe['format']['duration'])*fps)
    cursor=.15;words=[];bad=[]
    for row in rows:
        row['start']=round(cursor*fps)/fps;row['end']=row['start']+row['duration']
        cursor=row['end']+.2
        for w in row['words']:
            if w['end']<=w['start'] or w['start']<0 or w['end']>row['duration']+.01:bad.append({'phrase':row['index'],'word':w['text']})
            word=dict(w);word['phrase']=row['index'];word['start']+=row['start'];word['end']+=row['start'];words.append(word)
    if bad:raise ValueError('Review alignment before scheduling: '+json.dumps(bad,ensure_ascii=False))
    if m.get('duration') is None:
        content=round((cursor-.2+.6)*fps)
        total=content+outro
        m['duration']=total/fps
    else:
        total=round(m['duration']*fps);content=total-outro
        if cursor-.2>content/fps:raise ValueError('Narration exceeds requested content budget; edit script, do not change speed')
    m.update(content_frames=content,outro_frames=outro,phrases=rows,words='words.json',shots=[])
    save(project/'words.json',words);save(project/'timeline.draft.json',m)
    print(json.dumps({'speech_end':cursor-.2,'content_seconds':content/fps,'words':len(words),'next':'Set contiguous shots in timeline.draft.json, save as timeline.json, render.'}))

def status(project):
    files=['brief.json','source/panels.json','narration.json','audio/phrases.json','audio/aligned.json','words.json','timeline.json']
    result={f:(project/f).exists() for f in files}
    if (project/'timeline.json').exists():
        m=json.loads((project/'timeline.json').read_text(encoding='utf-8'));output=project/m['output']
        for root in project.resolve().parents:
            catalog=root/'output-layout.json'
            if catalog.exists():
                layout=json.loads(catalog.read_text(encoding='utf-8-sig'))
                relative=layout.get('projects',{}).get(str(project.resolve().relative_to(root)))
                if relative:output=root/'output'/relative
                break
        proof=output.with_suffix('.probe.json')
        result['output']=str(output);result['output_exists']=output.is_file();result['verified_output']=output.is_file() and proof.is_file() and proof.stat().st_mtime>=output.stat().st_mtime;result['bgm_enabled']=m.get('bgm_enabled',False)
    print(json.dumps(result,ensure_ascii=False))

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    init=sub.add_parser('init');init.add_argument('source',type=Path);init.add_argument('project',type=Path);init.add_argument('--platform',default='');init.add_argument('--target',default='');init.add_argument('--duration',type=float,default=None,help='Optional total seconds; omitted = natural narration length plus outro')
    for name in ['status','tts','align','schedule','render','verify']:
        cmd=sub.add_parser(name);cmd.add_argument('project',type=Path)
    a=p.parse_args()
    project=Path(json.loads((SKILL/'projects/latest.json').read_text(encoding='utf-8'))['project']) if str(a.project)=='latest' and a.action!='init' else a.project.resolve()
    if a.action=='init':initialize(a.source,project,a.platform,a.target,a.duration)
    elif a.action=='status':status(project)
    elif a.action=='schedule':schedule(project)
    else:
        script={'tts':'tts.py','align':'align.py','render':'edit_render.py','verify':'qa.py'}[a.action]
        arg=project/'timeline.json' if a.action=='render' else project
        subprocess.run([PYTHON,str(SKILL/'scripts'/script),str(arg)],check=True)

if __name__=='__main__':main()
