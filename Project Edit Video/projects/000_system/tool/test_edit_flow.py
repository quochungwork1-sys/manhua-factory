"""Whole editor path on a drawn story with a tone for speech: wait, edit, export, clean, ZIP, regenerate.

Slow (several small encodes). Real pictures and the real voice are checked separately.
"""
import copy,json,os,shutil,subprocess,sys,tempfile,time,unittest,urllib.error,urllib.request,zipfile
from pathlib import Path
import edit_test_workspace as ws
from storage import digest


class Client:
    def __init__(self,root,env=None):
        self.root=root;self.info=root/'projects/000_system/tool/cache/edit-server.json'
        self.process=subprocess.Popen([sys.executable,str(root/'projects/000_system/tool/edit_server.py'),'--root',str(root),'--no-window'],env={**os.environ,'PYTHONUTF8':'1',**(env or {})})
        known={}
        for _ in range(300):
            try:known=json.loads(self.info.read_text(encoding='utf-8'))
            except (OSError,ValueError):known={}
            if known.get('pid')==self.process.pid:break  # A crashed server may leave its old address behind.
            time.sleep(.1)
        self.base=f"http://127.0.0.1:{known['cong']}";self.token=known['ma']

    def call(self,path,body=None,job='',token=None,raw=False):
        data=None if body is None else body if isinstance(body,bytes) else json.dumps(body).encode()
        request=urllib.request.Request(f"{self.base}{path}{'&' if '?' in path else '?'}v={job}",data=data,headers={'X-Ma':self.token if token is None else token})
        try:
            with urllib.request.urlopen(request,timeout=120) as r:answer=r.read();return 200,answer if raw else json.loads(answer)
        except urllib.error.HTTPError as exc:return exc.code,json.loads(exc.read())

    def wait(self,test,seconds=900):
        end=time.time()+seconds
        while time.time()<end:
            state=self.call('/tt')[1]
            if test(state):return state
            time.sleep(.5)
        raise AssertionError('Quá giờ: '+json.dumps(state,ensure_ascii=False))

    def close(self):
        if self.process.poll() is None:self.process.terminate();self.process.wait()


class Flow(unittest.TestCase):
    def setUp(self):
        self.folder=Path(tempfile.mkdtemp(prefix='mf-edit-'));self.clients=[]

    def tearDown(self):
        for c in self.clients:c.close()
        for link in self.folder.glob('*/Project Edit Video/tool'):os.rmdir(link)
        shutil.rmtree(self.folder,ignore_errors=True)

    def open(self,root,env=None):
        c=Client(root,env);self.clients.append(c);return c

    def project(self,root,job):
        q=next(q for q in json.loads((root/'projects/000_system/runtime/execution.json').read_text(encoding='utf-8'))['jobs'] if q['id']==job)
        return (root/q['path']).parent

    def test_whole_path(self):
        root,task=ws.build(self.folder/'a');ws.setting(root,edit_before_export=True);original=digest(task)
        state=ws.run(root);first=state['edit_job'];second=next(j for j in state['active_task_ids'] if j!=first)
        self.assertEqual(state['status'],'waiting_edit');self.assertTrue(first.endswith('video-001'))
        self.assertFalse(list((root/'output').rglob('*.mp4')));self.assertFalse((self.project(root,second)/'audio').exists(),'video sau chưa được chạy')

        c=self.open(root);self.assertEqual(c.call('/tt',token='sai')[0],403);self.assertEqual(c.call('/video',job=second)[0],404)
        _,data=c.call('/video',job=first);S=data['S'];base=copy.deepcopy(S);self.assertEqual(S,data['goc'])
        self.assertEqual(c.call('/anh?k='+S['canh'][0]['anh'],job=first,raw=True)[1][:2],b'\xff\xd8');self.assertEqual(c.call('/tieng?f='+S['cau'][0]['wav'],job=first,raw=True)[1][:4],b'RIFF')
        self.assertEqual(c.call('/tieng?f=job.json',job=first)[0],404);self.assertNotEqual(c.call('/tieng?f=../../../x.wav',job=first)[0],200)
        # One line read again with new words; following lines move, like the page does.
        text='Cậu bé mở cánh cửa đá rất cũ rồi lùi lại.';code,voice=c.call('/doc',{'cau':0,'text':text},job=first);self.assertEqual(code,200,voice)
        line=S['cau'][0];more=round((voice['d']-line['d'])*30)/30;line.update({k:voice[k] for k in ('d','w','wav','mau','nhip')},text=text,doc=text)
        for other in S['cau'][1:]:other['s']+=more
        S['canh'][1]['d']+=more
        # Crop, order, camera, motions, transitions, text place, logo, ending.
        S['canh'][0]['crop']=[.1,.05,.8,.6];S['canh'].insert(1,S['canh'].pop(2))
        S['canh'][1].update(cam='tay',prot=None,k=[{'at':0,'s':1.15,'x':0,'y':.5},{'at':1,'s':1.15,'x':1,'y':.5}],mv=['nay','xoay']);S['canh'][0]['tr']='fade';S['canh'][2]['tr']='swipe_up';S['canh'][3]['tr']='cat';S['cuoi']='fade'
        S['chu'].update(y=.6,c=80);S['cau'][1]['pos']={'x':.5,'y':.3,'c':70};S['logo'].update(x=.3)
        code,picture=c.call('/thayanh',ws.picture(99,900,1600),job=first);self.assertEqual(code,200);S['canh'][3].update(anh=picture['ma'],crop=[0,0,1,1],fit='safe_fill',fitk=None,full=True,cam='tay',prot=None,k=[{'at':0,'s':1,'x':.5,'y':.5},{'at':1,'s':1.2,'x':.5,'y':.5}])
        self.assertEqual(c.call('/luu',{'rev':data['rev'],'S':S,'lui':[json.dumps(base)]},job=first),(200,{'rev':data['rev']+1}))
        self.assertEqual(c.call('/luu',{'rev':data['rev'],'S':base},job=first)[0],409,'cửa sổ cũ không được ghi đè')
        bad=copy.deepcopy(S);bad['cau'][1]['text']='Chưa đọc lại';code,r=c.call('/luu',{'rev':data['rev']+1,'S':bad},job=first);self.assertEqual(c.call('/xuat',{'rev':r['rev']},job=first)[0],422)
        # Closing everything keeps the work: a new server sees the same edit.
        _,r=c.call('/luu',{'rev':r['rev'],'S':S},job=first);c.close();c=self.open(root);again=c.call('/video',job=first)[1];self.assertEqual(again['rev'],r['rev']);self.assertEqual(again['S']['canh'][1]['mv'],['nay','xoay'])
        self.assertEqual(ws.run(root)['status'],'waiting_edit','chưa bấm đạt thì chạy lại vẫn đứng chờ');again=c.call('/video',job=first)[1];self.assertEqual(again['S']['canh'][0]['crop'],[.1,.05,.8,.6])

        work=root/'projects/000_system/tool/cache/jobs';project=self.project(root,first)
        self.assertEqual(c.call('/xuat',{'rev':again['rev']},job=first)[0],200);self.assertEqual(c.call('/luu',{'rev':again['rev'],'S':base},job=first)[0],409)
        c.wait(lambda s:s['luot']==second);mp4=list((root/'output').rglob('*_0001.mp4'));self.assertEqual(len(mp4),1)
        self.assertFalse((work/first).exists());self.assertEqual([n for n in ('audio','crops','edit','review') if (project/n).exists()],[]);self.assertIn(text,mp4[0].with_suffix('.txt').read_text(encoding='utf-8-sig'))
        edited=root/'output/Truyện Thử/thu_c1_edit_tac-vu.zip';self.assertTrue(edited.is_file())

        # Power cut while the second video is exporting.
        data2=c.call('/video',job=second)[1];data2['S']['canh'][0]['mv']=['day','khong'];r=c.call('/luu',{'rev':data2['rev'],'S':data2['S']},job=second)[1]
        self.assertEqual(c.call('/xuat',{'rev':r['rev']},job=second)[0],200);c.wait(lambda s:s['chay'] and s['phan']>0);pid=json.loads((root/'projects/000_system/tool/cache/run_state.json').read_text(encoding='utf-8'))['worker_pid']
        subprocess.run(['taskkill','/PID',str(pid),'/T','/F'],check=True,capture_output=True);time.sleep(1);self.assertFalse(list((root/'output').rglob('*_0002.mp4')))
        end=ws.run(root);self.assertEqual(end['status'],'completed',end['message'])
        zips=sorted(p.name for p in root.rglob('*.zip') if 'chap' not in p.name);self.assertEqual(zips,['thu_c1_edit_tac-vu.zip','thu_c1_tac-vu.zip'])
        self.assertEqual(digest(root/'output/Truyện Thử/thu_c1_tac-vu.zip'),original);self.assertFalse(list(work.glob('*')))
        with zipfile.ZipFile(edited) as z:
            job=json.loads(z.read('videos/video-001/job.json'));self.assertEqual(job['narration'][0]['text'],text);self.assertEqual(len(job['shots']),4)
            self.assertEqual(job['shots'][0]['recipe']['crop'],[80,72,640,864],[l for l in (root/'input/000_system/execution-log.jsonl').read_text(encoding='utf-8').splitlines() if 'edit_' in l]);self.assertEqual(sorted(json.loads(z.read('manifest.json'))['edit']['videos']),['video-001','video-002'])

        # The edited ZIP alone, box off, in a clean workspace: same video without stopping.
        other,fresh=ws.build(self.folder/'b');fresh.unlink();shutil.copy2(edited,fresh.parent);[shutil.copy2(p,next(other.rglob(p.name))) for p in root.rglob('*chap*.zip')];done=ws.run(other);self.assertEqual(done['status'],'completed',done['message'])
        for n in ('1','2'):
            a=ws.frames(next((root/'output').rglob(f'*_000{n}.mp4')));b=ws.frames(next((other/'output').rglob(f'*_000{n}.mp4')));self.assertEqual(a.shape,b.shape);self.assertLess(abs(a-b).mean(),1)
        self.assertEqual(digest(other/'output/Truyện Thử/thu_c1_edit_tac-vu.zip'),digest(edited))

        # Edit the edited ZIP again: it is replaced, not added to.
        again=root/'input/Manhuavn/Truyện Thử'/edited.name;shutil.move(edited,again);state=ws.run(root);self.assertEqual(state['status'],'waiting_edit',state['message'])
        c.close();c=self.open(root)  # It closes itself when no page has asked for a while.
        for _ in range(2):
            job=c.wait(lambda s:s['luot'])['luot'];d=c.call('/video',job=job)[1]
            if job.endswith('001'):self.assertEqual(d['S']['cau'][0]['doc'],text);self.assertEqual(d['S']['canh'][1]['mv'],['nay','xoay'])
            d['S']['chu']['y']=.5;r=c.call('/luu',{'rev':d['rev'],'S':d['S']},job=job)[1];self.assertEqual(c.call('/xuat',{'rev':r['rev']},job=job)[0],200);c.wait(lambda s:s['luot']!=job)
        c.wait(lambda s:not s['chay']);self.assertEqual(sorted(p.name for p in root.rglob('*.zip') if 'chap' not in p.name),['thu_c1_edit_tac-vu.zip','thu_c1_tac-vu.zip'])
        with zipfile.ZipFile(edited) as z:self.assertEqual(json.loads(z.read('videos/video-001/edit.json'))['S']['chu']['y'],.5)

    def test_box_off_uses_only_the_ordinary_renderer(self):
        root,task=ws.build(self.folder/'c',videos=1);(root/'projects/000_system/tool/edit_project.py').write_text("raise SystemExit('không được gọi')",encoding='utf-8');(self.folder/'c/manhua-video-edit/scripts/edit_export.py').unlink()
        state=ws.run(root);self.assertEqual(state['status'],'completed',state['message']);self.assertEqual([p.name for p in (root/'output').rglob('*.zip')],[task.name])
        timeline=json.loads(next((root/'projects').rglob('timeline.json')).read_text(encoding='utf-8'));self.assertNotIn('edit',timeline)

    def test_edit_not_saved_is_saved_on_next_run(self):
        root,task=ws.build(self.folder/'e',videos=1);ws.setting(root,edit_before_export=True);original=digest(task)
        job=ws.run(root)['edit_job'];project=self.project(root,job);path=project/'edit/edit.json'
        edit=json.loads(path.read_text(encoding='utf-8'));edit['trang_thai']='duyet';path.write_text(json.dumps(edit,ensure_ascii=False),encoding='utf-8')
        edited=root/'output/Truyện Thử/thu_c1_edit_tac-vu.zip';edited.mkdir(parents=True)  # ZIP edit cannot be written this time.
        state=ws.run(root);self.assertEqual(state['jobs'][job]['status'],'completed');self.assertIn('bản chỉnh',state.get('cleanup_warning',''))
        self.assertTrue(path.is_file(),'chưa ghi được ZIP thì giữ bản chỉnh');edited.rmdir()
        state=ws.run(root);self.assertTrue(edited.is_file(),state);self.assertFalse((project/'edit').exists());self.assertNotIn('cache_cleanup_error',state['jobs'][job])
        self.assertEqual(sorted(p.name for p in root.rglob('*.zip') if 'chap' not in p.name),['thu_c1_edit_tac-vu.zip','thu_c1_tac-vu.zip'])
        self.assertEqual(digest(root/'output/Truyện Thử/thu_c1_tac-vu.zip'),original)

    def test_export_error_returns_to_the_editor(self):
        root,_=ws.build(self.folder/'d');ws.setting(root,edit_before_export=True);state=ws.run(root);job=state['edit_job'];exporter=self.folder/'d/manhua-video-edit/scripts/edit_export.py'
        exporter.write_text(exporter.read_text(encoding='utf-8').replace('def main():',"def main():\n    raise SystemExit('hỏng thử')\ndef cu():"),encoding='utf-8')
        c=self.open(root,{'GIA_LAP_TTS_LOI':'1'});d=c.call('/video',job=job)[1];self.assertEqual(c.call('/doc',{'cau':0,'text':'Câu khác'},job=job)[0],502);self.assertEqual(c.call('/video',job=job)[1]['S'],d['S'])
        self.assertEqual(c.call('/xuat',{'rev':d['rev']},job=job)[0],200);c.wait(lambda s:not s['chay'] and s['luot']);d=c.call('/video',job=job)[1];self.assertTrue(d['loi']);self.assertFalse(d['duyet'])


if __name__=='__main__':unittest.main()
