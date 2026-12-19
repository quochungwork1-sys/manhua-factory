"""Bấm thử màn chỉnh thật trên một truyện vẽ sẵn. Cần playwright; dùng Edge có trong máy. Không xuất video."""
import copy,json,os,shutil,sys,tempfile,time
from pathlib import Path
TOOL=Path(__file__).resolve().parents[1]/'Project Edit Video/projects/000_system/tool'
sys.path.insert(0,str(TOOL))
import edit_test_workspace as ws
from test_edit_flow import Client
from playwright.sync_api import sync_playwright
sys.stdout.reconfigure(encoding='utf-8')
F=Path(tempfile.mkdtemp(prefix='mf-trang-'));ANH=Path(sys.argv[1]) if len(sys.argv)>1 else F;kq=[]
def ok(ten,dung):kq.append(bool(dung));print('OK ' if dung else 'SAI',ten,flush=True)
def khac(a,b,o=''):
    if isinstance(a,dict) and isinstance(b,dict):return [x for k in sorted(set(a)|set(b)) for x in khac(a.get(k),b.get(k),f'{o}.{k}')]
    if isinstance(a,list) and isinstance(b,list) and len(a)==len(b):return [x for i,(p,q) in enumerate(zip(a,b)) for x in khac(p,q,f'{o}[{i}]')]
    if type(a) in (int,float) and type(b) in (int,float):return [] if abs(a-b)<1e-6 else [(o,a,b)]
    return [] if a==b else [(o,a,b)]
root,_=ws.build(F/'a');ws.setting(root,edit_before_export=True)
job=ws.run(root)['edit_job'];c=Client(root)
try:
  with sync_playwright() as p:
    b=p.chromium.launch(channel='msedge',args=['--autoplay-policy=no-user-gesture-required']);loi=[]
    def moi(w=1366,h=768):
        g=b.new_context(viewport={'width':w,'height':h}).new_page();g.on('pageerror',lambda e:loi.append(str(e)));g.on('console',lambda m:m.type=='error' and loi.append(m.text))
        g.goto(c.base+'/?ma='+c.token);g.wait_for_selector('body[data-san]',timeout=30000);return g
    S=lambda g:json.loads(g.evaluate('JSON.stringify(S)'));saved=lambda:c.call('/video',job=job)[1]['S']
    luu=lambda g:g.wait_for_function('!canLuu&&!dangLuu',timeout=8000)
    tran='''()=>{const o=[];document.querySelectorAll('button,label,h3,p').forEach(e=>{const r=e.getBoundingClientRect();if(!r.width)return;if(r.right>innerWidth+1||r.bottom>innerHeight+1&&!e.closest('#bang'))o.push(e.textContent.slice(0,30));if(e.scrollWidth>e.clientWidth+2&&e.tagName=='BUTTON')o.push('tràn chữ '+e.textContent.slice(0,30))});return o}'''
    for w,h in ((1366,768),(1920,1080),(1366,650)):
        g=moi(w,h);g.wait_for_function('Object.keys(SONG).length==S.cau.length')
        for t in ('may','mv','tr','cat'):
            g.click(f'[data-tab={t}]');g.wait_for_timeout(120);r=g.evaluate(tran);ok(f'{w}x{h} {t} không tràn',not r);r and print(r);g.screenshot(path=ANH/f'{w}x{h}-{t}.png')
        g.click('#cgoc');g.click('#cxong');g.click('#rChu .t:nth-child(1)');g.screenshot(path=ANH/f'{w}x{h}-cau.png');luu(g);g.context.close()
    g=moi();a=S(g);ok('mở ra đúng bản đã lưu',a==saved())
    def keo(x0,y0,x1,y1):g.mouse.move(x0,y0);g.mouse.down();g.mouse.move((x0+x1)/2,(y0+y1)/2,steps=4);g.mouse.move(x1,y1,steps=4);g.mouse.up()
    def giua(s):
        r=g.locator(s).bounding_box();return r['x']+r['width']/2,r['y']+r['height']/2,r
    # kéo ảnh: khung nhìn không nhảy lúc bắt đầu tự đặt máy quay
    truoc=g.evaluate('(()=>{const c=S.canh[0];return cuaSo(c,ky(c,1))})()');g.evaluate('tay(S.canh[0])');sau=g.evaluate('(()=>{const c=S.canh[0];return cuaSo(c,ky(c,1))})()');ok('chuyển sang tự đặt máy quay không làm nhảy hình',all(abs(truoc[k]-sau[k])<1.5 for k in truoc))
    x,y,_=giua('#khungXem');g.mouse.move(x,y);[g.mouse.wheel(0,-100) for _ in range(6)];g.wait_for_function('!KX.cuon');s1=S(g);ok('lăn chuột phóng',s1['canh'][0]['k'][0]['s']>a['canh'][0]['k'][0]['s']);keo(x,y-60,x+40,y-20);s2=S(g);ok('kéo ảnh',s2['canh'][0]['k'][0]['x']!=s1['canh'][0]['k'][0]['x'])
    g.click('#lui');ok('lùi',S(g)==s1);g.click('#tien');ok('tiến',S(g)==s2);luu(g);ok('tự lưu xuống máy',saved()['canh'][0]['k']==s2['canh'][0]['k'])
    g.click('[data-dc="1"]');g.click('[data-may=trai]');g.wait_for_function('phat');g.evaluate('dung()');g.click('[data-tab=mv]');g.click('[data-dc="0"]');g.click('[data-mv=nay]');g.click('[data-dc="1"]');g.click('[data-mv=xoay]');ok('motion đầu và cuối',S(g)['canh'][0]['mv']==['nay','xoay'])
    g.click('[data-tab=tr]');g.click('[data-dc="0"]');g.click('[data-tr=fade]');g.click('[data-dc="1"]');g.click('[data-tr=swipe_up]');q=S(g);ok('transition đầu và cuối',q['canh'][0]['tr']=='fade' and q['canh'][1]['tr']=='swipe_up');g.evaluate('dung()')
    n=len(q['canh']);tong=g.evaluate('dai()');m=g.locator('#rCanh .c:nth-child(2) .mep').bounding_box();keo(m['x']+4,m['y']+20,m['x']+34,m['y']+20);ok('kéo mép cảnh giữ tổng thời lượng',S(g)['canh'][1]['d']!=q['canh'][1]['d'] and abs(g.evaluate('dai()')-tong)<.02)
    x,y,_=giua('#rCanh .c:nth-child(3)');x2,_,r2=giua('#rCanh .c:nth-child(1)');i3=S(g)['canh'][2]['id'];keo(x,y,r2['x']+4,y);ok('kéo đổi chỗ cảnh',S(g)['canh'][0]['id']==i3)
    g.evaluate('chonCanh(1)');g.click('[data-tab=mv]');g.evaluate('toi(bd(1)+S.canh[1].d/2)');g.click('#tach');ok('tách',len(S(g)['canh'])==n+1);g.click('#xoa');ok('xóa giữ tổng',len(S(g)['canh'])==n and abs(g.evaluate('dai()')-tong)<.05)
    (F/'anh.jpg').write_bytes(ws.picture(5))
    with g.expect_file_chooser() as fc:g.click('#thay')
    fc.value.set_files(str(F/'anh.jpg'));g.wait_for_function("S.canh.some(c=>c.anh.startsWith('t-'))");ok('thay ảnh',True);g.click('[data-tab=cat]');r=g.locator('#oCat [data-c=se]').bounding_box();keo(r['x']+7,r['y']+7,r['x']-40,r['y']-80);g.click('#cxong');ok('cắt ảnh',any(v['crop'][2]<1 and v['anh'][0]=='t' for v in S(g)['canh']))
    g.click('#rChu .t:nth-child(1)');v=g.locator('#vien').bounding_box();keo(v['x']+v['width']/2,v['y']+v['height']/2,v['x']+v['width']/2,v['y']-80);ok('kéo chữ',S(g)['chu']['y']<.7)
    g.fill('#loi','Anh hùng khép cánh cửa lại.');g.click('#dat');ok('chưa đọc lại thì chặn xuất',g.is_visible('#toi'));g.click('#toi');k=S(g);g.click('#doc2');g.wait_for_function("S.cau[0].doc.startsWith('Anh hùng khép')",timeout=60000);z=S(g);d=z['cau'][0]['d']-k['cau'][0]['d'];ok('đọc lại, dồn phần sau',abs((z['cau'][1]['s']-k['cau'][1]['s'])-d)<.04 and z['cau'][0]['wav'].startswith('edit/audio/'))
    g.wait_for_function('phat');g.evaluate('dung()');x,y,r=giua('#khungXem');g.evaluate('chonCanh(1)');keo(r['x']+r['width']*.75,r['y']+r['height']*.05,r['x']+r['width']*.5,r['y']+r['height']*.15);ok('kéo logo',S(g)['logo']['x']==.5)
    luu(g);u=khac(saved(),S(g));ok('máy giữ đúng bản trên màn',not u);u and print(u);saved()!=S(g) and print('chỉ lệch làm tròn');g.reload();g.wait_for_selector('body[data-san]');ok('mở lại còn nguyên, còn lùi được',S(g)==saved() and g.is_enabled('#lui'));g.screenshot(path=ANH/'cuoi.png')
    h=moi();h.evaluate("sua(()=>S.logo.on=false)");luu(h);g.evaluate("sua(()=>S.logo.x=.2)");g.wait_for_selector('#tl1');ok('cửa sổ cũ bị khóa, không ghi đè',saved()['logo']['on'] is False)
    loi=[x for x in loi if '409' not in x];ok('không lỗi trang',not loi);print(loi);b.close()
finally:
  c.close();time.sleep(.5);os.rmdir(root/'tool');shutil.rmtree(F,ignore_errors=True)
print(sum(kq),'/',len(kq));sys.exit(0 if all(kq) else 1)
