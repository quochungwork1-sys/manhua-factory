"""Prepare NEW project source versions using TabPack's safe joining geometry.

This is not byte-compatible with browser JPEG/WebP encoders; never replaces
legacy project archives or rewrites an approved task manifest.
"""
from pathlib import Path
from io import BytesIO
import hashlib,json,re,zipfile
from PIL import Image

def digest(data):return hashlib.sha256(data).hexdigest()

def normalize(source,destination):
    source=Path(source);destination=Path(destination)
    raw_sha=digest(source.read_bytes());mapping_path=destination.with_suffix('.source-map.json')
    if destination.exists():
        old=json.loads(mapping_path.read_text(encoding='utf-8'))
        if old['source_sha256']!=raw_sha or old['output_sha256']!=digest(destination.read_bytes()):
            raise ValueError('Source version conflict: '+str(destination))
        return old
    with zipfile.ZipFile(source) as z:
        names=[i.filename for i in z.infolist() if not i.is_dir()]
        assert names and len(names)==len(set(n.casefold() for n in names))
        assert all(re.fullmatch(r'\d+\.(?:jpg|jpeg|png|webp|gif)',n,re.I) for n in names),'Unverified raw member reading order'
        numbers=[int(n.split('.')[0]) for n in names]
        assert numbers==list(range(numbers[0],numbers[0]+len(numbers))),'Missing/out-of-order raw member'
        assert z.testzip() is None,'Invalid source CRC'
        entries=[(n,z.read(n)) for n in names]
    output=[];group=[];warnings=[]
    def emit_single(item):
        n,data,im=item
        output.append({'data':data,'format':im.format,'size':im.size,'members':[n],'source_sha256':[digest(data)]})
    def flush():
        nonlocal group
        if not group:return
        current=group;group=[]
        try:
            if len(current)==1:emit_single(current[0]);return
            fmt=current[0][2].format;w=current[0][2].width;h=sum(t[2].height for t in current)
            canvas=Image.new('RGBA' if fmt!='JPEG' else 'RGB',(w,h),(255,255,255,255) if fmt!='JPEG' else (255,255,255))
            y=0
            for _,_,im in current:canvas.paste(im.convert(canvas.mode),(0,y));y+=im.height
            out=BytesIO();kwargs={'quality':98} if fmt in {'JPEG','WEBP'} else {}
            if fmt=='WEBP':kwargs['method']=0
            canvas.save(out,format=fmt,**kwargs);canvas.close();data=out.getvalue()
            with Image.open(BytesIO(data)) as final:
                final.load();assert final.format==fmt and final.size==(w,h)
            output.append({'data':data,'format':fmt,'size':(w,h),'members':[n for n,_,_ in current],'source_sha256':[digest(d) for _,d,_ in current]})
        except Exception as e:
            warnings.append('Join failed; kept originals: '+str(e))
            for item in current:emit_single(item)
        finally:
            for _,_,im in current:im.close()
    for n,data in entries:
        im=Image.open(BytesIO(data));im.load();item=(n,data,im)
        joinable=im.format in {'JPEG','PNG','WEBP'} and not getattr(im,'is_animated',False) and 0<im.width<=8192 and 0<im.height<=1500 and im.width*im.height<=16000000
        if not joinable:
            flush();emit_single(item);im.close();continue
        if group and (len(group)>=3 or im.width!=group[0][2].width or im.format!=group[0][2].format or (sum(t[2].height for t in group)+im.height)>3000 or im.width*(sum(t[2].height for t in group)+im.height)>16000000):flush()
        group.append(item)
    flush()
    assert [n for o in output for n in o['members']]==names
    digits=max(3,len(str(len(output))));exts={'JPEG':'jpg','PNG':'png','WEBP':'webp','GIF':'gif'}
    destination.parent.mkdir(parents=True,exist_ok=True)
    temp=destination.with_name(destination.name+'.partial')
    audit=[]
    with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_STORED) as z:
        for index,o in enumerate(output,1):
            name=str(index).zfill(digits)+'.'+exts[o['format']]
            z.writestr(name,o['data']);audit.append({'output':name,'size':o['size'],'sha256':digest(o['data']),'source_members':o['members'],'source_sha256':o['source_sha256']})
    with zipfile.ZipFile(temp) as z:assert z.testzip() is None and len(z.namelist())==len(output)
    temp.rename(destination)
    report={'source':str(source),'source_sha256':raw_sha,'output':str(destination),'output_sha256':digest(destination.read_bytes()),'source_images':len(entries),'output_images':len(output),'encoder':'Pillow, new source version; not browser-byte-compatible','encoder_options':{'quality':98,'webp_method':0},'warnings':warnings,'members':audit}
    mapping_path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('destination',type=Path);a=p.parse_args()
    r=normalize(a.source,a.destination)
    print(json.dumps({k:v for k,v in r.items() if k!='members'},ensure_ascii=True))
