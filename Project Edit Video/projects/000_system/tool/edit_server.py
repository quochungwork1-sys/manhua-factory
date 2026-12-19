"""Local pages for the pre-export editor. Listens on this computer only; no model calls."""
import argparse,copy,hashlib,hmac,json,os,secrets,shutil,subprocess,sys,threading,time,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from storage import read,write,inside,locked
import edit_project as ep
from tts_settings import DEFAULT_URL as TTS_URL

NO_WINDOW=getattr(subprocess,'CREATE_NO_WINDOW',0)
IDLE_SECONDS=90


class Refused(Exception):
    def __init__(self,message,code=400):super().__init__(message);self.code=code


class Editor:
    def __init__(self,root):
        self.root=Path(root).resolve();self.cache=self.root/'tool/cache';self.settings=read(self.root/'settings.json',{})
        ep.geometry(self.settings);self.lock=threading.RLock();self.voice=threading.Lock();self.child=None;self.seen=time.time();self.approved=None

    # ---------- batch ----------
    def state(self):return read(self.cache/'run_state.json',{})

    def worker_alive(self):
        if self.child and self.child.poll() is None:return True
        pid=self.state().get('worker_pid')
        if not pid:return False
        import psutil
        try:return any('worker.py' in str(v) for v in psutil.Process(int(pid)).cmdline())
        except psutil.Error:return False

    def entry(self,job_id):
        for q in read(self.root/'input/000_system/execution.json',{'jobs':[]})['jobs']:
            if q['id']==job_id:return q
        raise Refused('Không có video này trong mẻ',404)

    def project(self,job_id):return inside(self.root/self.entry(job_id)['path'],self.root/'projects').parent

    def open_job(self):
        """Only the video whose turn it is may change."""
        return ep.waiting(self.root) if not self.worker_alive() else None

    def status(self):
        state=self.state();alive=self.worker_alive();turn=ep.waiting(self.root) if not alive else None;videos=[]
        scan={j['id']:j for j in read(self.root/'input/000_system/task-scan.json',{'jobs':[]}).get('jobs',[])}
        for jid in self.order(state):
            row=state.get('jobs',{}).get(jid,{})
            kind='xong' if row.get('status')=='completed' else 'chinh' if jid==turn else 'doi'
            if alive and jid==state.get('current_job') and kind!='xong':kind='xuat' if row.get('step') in ('render','verify') else 'gen'
            elif row.get('status')=='failed':kind='loi'
            videos.append({'id':jid,'ten':scan.get(jid,{}).get('label') or self.name(jid),'tt':kind})
        live=read(self.cache/'jobs'/str(state.get('current_job'))/'render/edit-progress.json',{}) if alive and state.get('step') in ('render','verify') else {}
        return {'video':videos,'luot':turn,'chay':alive,'tinhTrang':state.get('status'),'tin':state.get('message',''),'buoc':live.get('buoc'),'phan':live.get('phan',0) if live.get('luc',0)>=state.get('run_started_epoch',0) else 0}

    def order(self,state):
        chosen=set(state.get('active_task_ids') or ());known=[q['id'] for q in read(self.root/'input/000_system/execution.json',{'jobs':[]})['jobs']]
        return [j for j in known if j in chosen]

    def name(self,jid):
        try:return read(self.project(jid)/'task.json',{}).get('stem') or jid
        except (Refused,ValueError):return jid

    # ---------- one video ----------
    def data(self,job_id):
        project=self.project(job_id);edit=ep.load(project);timeline=read(project/'timeline.json',{})
        if not edit:raise Refused('Video này chưa tới lượt chỉnh hoặc đã xuất xong',404)
        cap=timeline['caption'];logo=self.logo(project,timeline)
        from caption_theme import normalize
        return {'id':job_id,'ten':self.name(job_id),'S':edit['S'],'goc':edit['goc'],'nguon':edit['nguon'],'rev':edit['rev'],'lui':read(ep.folder(project)/'lui.json',[]),'loi':edit.get('loi'),
                'duyet':edit['trang_thai']=='duyet','fps':edit['fps'],'W':timeline['width'],'H':timeline['height'],'chu':{**normalize({**cap,'custom_theme':False}),**{k:edit['chu_goc'][k] for k in ('black_outline','outer_outline')},'goc':edit['chu_goc']['size']},'logo':logo and {'w':logo.width,'h':logo.height}}

    def logo(self,project,timeline):
        if not timeline.get('logo'):return None
        from edit_export import prepared_logo
        return prepared_logo(timeline['logo'],timeline['width'],timeline['height'],timeline.get('logo_box',[.40,.14]))

    def guard(self,job_id,rev=None):
        if self.open_job()!=job_id:raise Refused('Video này không ở lượt chỉnh',409)
        project=self.project(job_id);edit=ep.load(project)
        if edit['trang_thai']=='duyet':raise Refused('Video này đang xuất',409)
        if rev is not None and edit['rev']!=rev:raise Refused('Video đang được chỉnh ở cửa sổ khác',409)
        return project,edit

    def save(self,job_id,body):
        with self.lock:
            project,edit=self.guard(job_id,body['rev']);S=ep.clean(body['S'],edit,edit['fps'])
            known={c['wav']:c['mau'] for c in edit['S']['cau']+edit['goc']['cau']};known.update(read(ep.folder(project)/'tieng.json',{}))
            for c in S['cau']:
                if known.get(c['wav'])!=c['mau']:raise Refused('Câu dùng tiếng không có trong video')
            edit.update(S=S,rev=edit['rev']+1,loi=None);ep.save(project,edit)
            undo=[v for v in body.get('lui',[])[-30:] if isinstance(v,str) and len(v)<400_000]
            write(ep.folder(project)/'lui.json',undo);return {'rev':edit['rev']}

    def picture(self,job_id,raw):
        with self.lock:
            project,edit=self.guard(job_id)
            try:key,entry=ep.add_picture(project,raw)
            except (OSError,ValueError) as exc:raise Refused('Không đọc được ảnh này') from exc
            edit['nguon'][key]=entry;ep.save(project,edit);return {'ma':key,'nguon':entry}

    def image(self,job_id,key):
        project=self.project(job_id);edit=ep.load(project);entry=edit['nguon'].get(key)
        if not entry:raise Refused('Không có ảnh này',404)
        target=ep.folder(project)/'xem'/(key+'.jpg')
        if not target.is_file():
            with self.lock:
                im=ep.window_image(self.root,project,entry);im.thumbnail((1440,3200));target.parent.mkdir(parents=True,exist_ok=True)
                im.save(target.with_suffix('.tmp'),'JPEG',quality=88);target.with_suffix('.tmp').replace(target)
        return target.read_bytes()

    def sound(self,job_id,name):
        project=self.project(job_id);path=inside(project/name,project)
        if path.suffix!='.wav' or not (path.is_relative_to(project/'audio') or path.is_relative_to(project/'edit/audio')):raise Refused('Không có tiếng này',404)
        return path.read_bytes()

    def speak(self,job_id,index,text):
        """Read one line again with the batch voice and measure real word times."""
        if not self.voice.acquire(blocking=False):raise Refused('Đang đọc một câu khác, chờ xong rồi bấm lại',409)
        try:
            project,edit=self.guard(job_id);text=' '.join(str(text).split());lines=edit['S']['cau']
            if not text or len(text)>3000 or not 0<=index<len(lines):raise Refused('Câu trống hoặc quá dài')
            work=self.cache/'edit-voice'/secrets.token_hex(6);(work/'audio').mkdir(parents=True)
            try:
                write(work/'narration.json',[text]);base=dict(os.environ)
                try:
                    from native_tools import environment
                    base=environment(self.root)
                except (ImportError,FileNotFoundError,RuntimeError):pass
                env=dict(base,PYTHONUTF8='1',PYTHONUNBUFFERED='1',CODEX_TTS_CACHE=str(work/'mp3'),CODEX_AUDIO_CACHE=str(work/'tam'),CODEX_ALIGN_CACHE=str(work/'canh'),CODEX_MODEL_DIR=self.settings['model_dir'],CODEX_TTS_URL=self.settings.get('tts_url',TTS_URL))
                for script,label in (('tts.py','Chưa đọc được câu này. Kiểm tra dịch vụ giọng đọc rồi bấm lại; giọng cũ vẫn giữ.'),('align.py','Không đo được mốc chữ của giọng mới; giọng cũ vẫn giữ.')):
                    done=subprocess.run([self.settings['python'],str(Path(self.settings['skill_root'])/'scripts'/script),str(work)],env=env,capture_output=True,creationflags=NO_WINDOW,timeout=600)
                    if done.returncode:
                        (self.cache/'edit-voice.log').write_bytes(done.stdout[-4000:]+done.stderr[-8000:]);raise Refused(label,502)
                return self.keep_voice(project,work,index,text,len(lines))
            finally:shutil.rmtree(work,ignore_errors=True)
        except subprocess.TimeoutExpired as exc:raise Refused('Giọng đọc không trả lời; giọng cũ vẫn giữ.',502) from exc
        finally:self.voice.release()

    def keep_voice(self,project,work,index,text,count):
        from speech_rhythm import fragments,pause_seconds,padding_samples
        row=read(work/'audio/aligned.json')[0];ledger=read(work/'audio/speech-rhythm.json',{});parts=fragments(text);last=len(parts)-1
        with wave.open(str(work/row['wav'])) as f:params=f.getparams();data=f.readframes(f.getnframes())
        if parts[last][1] and index<count-1:
            # The batch voice pauses after a full stop unless it is the last line.
            data+=b'\0\0'*padding_samples(pause_seconds(ledger,f'0:{last}:{hashlib.sha256(parts[last][0].encode()).hexdigest()[:12]}'))
        samples=len(data)//2;name=f'edit/audio/{index+1:02}-{hashlib.sha256(data).hexdigest()[:12]}.wav';target=project/name
        with self.lock:
            target.parent.mkdir(parents=True,exist_ok=True);part=target.with_suffix('.part')
            with wave.open(str(part),'wb') as f:f.setparams(params);f.writeframes(data)
            part.replace(target);listed=read(ep.folder(project)/'tieng.json',{});listed[name]=samples;write(ep.folder(project)/'tieng.json',listed)
        return {'wav':name,'mau':samples,'d':samples/48000,'w':[[w['text'],w['start'],w['end']] for w in row['words']],'nhip':{k[2:]:v for k,v in ledger.items() if k.startswith('0:')},'text':text}

    def approve(self,job_id,rev):
        with self.lock:
            project,edit=self.guard(job_id,rev);wrong=ep.problems(edit['S'],edit['fps'])
            if wrong:raise Refused(wrong[0][1],422)
            if self.worker_alive():raise Refused('Mẻ đang chạy, chờ một chút rồi bấm lại',409)
            edit.update(trang_thai='duyet',loi=None);ep.save(project,edit);self.start()
            return {'ok':True}

    def start(self):
        write(self.cache/'control.json',{'paused':False,'stop':False})
        self.child=subprocess.Popen([self.settings['python'],str(self.root/'tool/worker.py')],env=dict(os.environ,PYTHONUTF8='1',PYTHONUNBUFFERED='1'),creationflags=NO_WINDOW)


def handler(editor,token):
    from edit_page import PAGE
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1';server_version='Editor';sys_version=''
        def log_message(self,*args):pass

        def reply(self,raw,kind='application/json; charset=utf-8',code=200,cache=False):
            if not isinstance(raw,bytes):raw=json.dumps(raw,ensure_ascii=False).encode('utf-8')
            self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','private, max-age=86400' if cache else 'no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
            self.end_headers();self.wfile.write(raw)

        def handle_one(self,body):
            host=(self.headers.get('Host') or '').rsplit(':',1)[0]
            if host!='127.0.0.1':raise Refused('Sai địa chỉ',403)
            url=urlsplit(self.path);q={k:v[0] for k,v in parse_qs(url.query).items()}
            given=self.headers.get('X-Ma') or q.get('ma') or ''
            if not hmac.compare_digest(given.encode(),token.encode()):raise Refused('Mở lại màn chỉnh từ bảng BATCH',403)
            editor.seen=time.time();path=url.path;jid=q.get('v','')
            if body is None:
                if path=='/':return self.reply(PAGE.encode('utf-8'),'text/html; charset=utf-8')
                if path=='/tt':return self.reply(editor.status())
                if path=='/video':return self.reply(editor.data(jid))
                if path=='/anh':return self.reply(editor.image(jid,q.get('k','')),'image/jpeg',cache=True)
                if path=='/tieng':return self.reply(editor.sound(jid,q.get('f','')),'audio/wav',cache=True)
                if path=='/logo':
                    import io
                    project=editor.project(jid);logo=editor.logo(project,read(project/'timeline.json',{}));out=io.BytesIO()
                    if logo is None:raise Refused('Không có logo',404)
                    logo.save(out,'PNG');return self.reply(out.getvalue(),'image/png')
            else:
                if path=='/thayanh':return self.reply(editor.picture(jid,body))
                data=json.loads(body.decode('utf-8')) if body else {}
                if path=='/luu':return self.reply(editor.save(jid,data))
                if path=='/doc':return self.reply(editor.speak(jid,int(data['cau']),data['text']))
                if path=='/xuat':return self.reply(editor.approve(jid,data['rev']))
            raise Refused('Không có trang này',404)

        def serve(self,body=None):
            try:self.handle_one(body)
            except Refused as exc:self.reply({'loi':str(exc)},code=exc.code)
            except (ConnectionError,BrokenPipeError):pass
            except (ValueError,KeyError,TypeError,OSError) as exc:self.reply({'loi':'Chưa làm được: '+str(exc)[:300]},code=400)

        def do_GET(self):self.serve()
        def do_POST(self):
            size=int(self.headers.get('Content-Length') or 0)
            if size>80*1024**2:return self.reply({'loi':'Tệp quá lớn'},code=413)
            self.serve(self.rfile.read(size))
    return Handler


def alive_url(root):
    """Address of an editor already open for this workspace."""
    known=read(Path(root)/'tool/cache/edit-server.json',{})
    if not known:return None
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{known['cong']}/tt?ma={known['ma']}",timeout=2) as r:
            return f"http://127.0.0.1:{known['cong']}/?ma={known['ma']}" if r.status==200 else None
    except (OSError,ValueError,KeyError):return None


def open_window(root,url):
    """A separate window with its own profile; the person's browsers are left alone."""
    for base in (os.environ.get('PROGRAMFILES(X86)'),os.environ.get('PROGRAMFILES')):
        edge=Path(base or '')/'Microsoft/Edge/Application/msedge.exe'
        if base and edge.is_file():
            subprocess.Popen([str(edge),'--app='+url,'--user-data-dir='+str(Path(root)/'tool/cache/edit-window'),'--no-first-run','--no-default-browser-check','--disable-sync','--window-size=1480,900']);return
    import webbrowser;webbrowser.open(url)


def main():
    from workspace import workspace_root
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path);p.add_argument('--no-window',action='store_true');a=p.parse_args()
    root=(a.root or workspace_root(__file__)).resolve();sys.path.insert(0,str(root/'tool/cache/build_lib'))
    with locked(root/'tool/cache/edit-server.lock',timeout=10):
        url=alive_url(root)
        if not url:
            editor=Editor(root);token=secrets.token_urlsafe(24);server=ThreadingHTTPServer(('127.0.0.1',0),handler(editor,token));server.daemon_threads=True
            threading.Thread(target=server.serve_forever,daemon=True).start()
            write(root/'tool/cache/edit-server.json',{'cong':server.server_port,'ma':token,'pid':os.getpid()})
        else:editor=None
    url=url or f'http://127.0.0.1:{server.server_port}/?ma={token}'
    if not a.no_window:open_window(root,url)
    if editor is None:return
    # The page polls; once it is closed there is nothing left to serve.
    while time.time()-editor.seen<IDLE_SECONDS or editor.voice.locked():time.sleep(1)
    server.shutdown();(root/'tool/cache/edit-server.json').unlink(missing_ok=True)


if __name__=='__main__':main()
