"""Editor geometry: the page and the Python model must agree."""
import json,random,re,shutil,subprocess,sys,unittest
from pathlib import Path

TOOL=Path(__file__).resolve().parent;OWNER=TOOL.parents[3]
sys.path.insert(0,str(OWNER/'manhua-video-edit/scripts'))
import edit_geometry as g

FULL={'width':1080,'height':1920,'foreground_fit':'full_frame','camera':{'max_scale':1.2,'scale_rate':.1}}


def cases(count=200):
    rng=random.Random(7)
    for _ in range(count):
        fit=rng.choice(['safe_fill','contain']);z=rng.random()<.5
        shot={'fit':fit,'easing':rng.choice(['linear','smooth','speed_ramp']),'keyframes':[{'at':0,'scale':1+rng.random()*.2,'x':rng.random(),'y':rng.random()}]}
        if rng.random()<.4:shot['keyframes'].append({'at':.3+rng.random()*.4,'scale':1+rng.random()*.2,'x':rng.random(),'y':rng.random()})
        shot['keyframes'].append({'at':1,'scale':1+rng.random()*.2 if z else shot['keyframes'][0]['scale'],'x':rng.random(),'y':rng.random()})
        if rng.random()<.3:shot['protected_region']=[.2,.2,.8,.7] if fit!='contain' else [0,0,1,1]
        yield shot,rng.randrange(120,1600),rng.randrange(120,2600),rng.randrange(40,400)


class Geometry(unittest.TestCase):
    def test_manual_camera_never_leaves_the_picture(self):
        for shot,w,h,frames in cases():
            e={**g.effective(shot,w,h,frames,60,FULL),'cam':'tay','prot':None};fw,fh=g.base_size(e,w,h,720,1280)
            for u in (0,.3,1):
                x,y,vw,vh=g.window(e,g.camera_at(e['k'],u,e['nhip']),fw,fh,720,1280)
                for start,view,full in ((x,vw,fw),(y,vh,fh)):
                    if full>=view:self.assertTrue(-1e-6<=start<=full-view+1e-6)
                    else:self.assertAlmostEqual(start,(full-view)/2)

    def test_motions_end_at_rest(self):
        for name in g.MOTIONS:
            end=g.motion_state(name,1);self.assertAlmostEqual(end.get('x',0),0);self.assertAlmostEqual(end.get('r',0),0);self.assertAlmostEqual(end.get('f',0),0)
            if name!='rung':self.assertAlmostEqual(end.get('s',1),1)

    @unittest.skipUnless(shutil.which('node'),'cần node')
    def test_page_shows_the_same_window_and_motion(self):
        from edit_page import PAGE
        code=PAGE[PAGE.index('const NHIP='):PAGE.index('/* ---------- ve khung')]+PAGE[PAGE.index('const lo=u'):PAGE.index('const TR={')]+re.search(r'const DM=.*',PAGE)[0]
        rows=[];expect=[]
        for shot,w,h,frames in cases():
            e=g.effective(shot,w,h,frames,60,FULL);c={**e,'anh':'a','crop':[0,0,1,1],'gw':w,'gh':h,'d':frames/60,'mv':[g.MOTIONS[w%8],g.MOTIONS[h%8]]}
            for cam in ('goc','tay'):
                c={**c,'cam':cam};rows.append(c);fw,fh=g.base_size(c,w,h,720,1280)
                expect.append([[*g.window(c,g.camera_at(c['k'],u,c['nhip']),fw,fh,720,1280),fw,fh] for u in (0,.37,1)]+[[g.motion_at({**c,'f':frames},n,frames,60).get(k,d) for k,d in (('x',0),('y',0),('s',1),('r',0),('f',0))] for n in (0,5,frames-3)]+[g.zoom_limit(fw,fh,720,1280)])
        js="let W=1080,H=1920,IW=720,IH=1280,D={nguon:{}};const kep=(v,a,b)=>Math.min(b,Math.max(a,v));"+code+"""
const R=JSON.parse(require('fs').readFileSync(0,'utf8'));console.log(JSON.stringify(R.map(c=>{D.nguon.a={gw:c.gw,gh:c.gh};const n=Math.round(c.d*60);return[...[0,.37,1].map(u=>{const q=cuaSo(c,oMay(c,u));return[q.x,q.y,q.vw,q.vh,q.fw,q.fh]}),...[0,5,n-3].map(i=>{const m=dang(c,i/60);return[m.x||0,m.y||0,m.s??1,m.r||0,m.f||0]}),toiDa(c)]})))"""
        out=json.loads(subprocess.run(['node','-e',js],input=json.dumps(rows),capture_output=True,text=True,encoding='utf-8',check=True).stdout)
        flat=lambda v:[y for x in v for y in flat(x)] if isinstance(v,(list,tuple)) else [v]
        for a,b,c in zip(out,expect,rows):
            for x,y in zip(flat(a),flat(b)):self.assertAlmostEqual(x,y,places=4,msg=str(c))


if __name__=='__main__':unittest.main()
