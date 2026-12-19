"""Still-only crop/camera review, arbitrary source aspect ratios; no TTS or video render."""
import argparse,math,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFilter,ImageOps
from thumbnail_package import shot_image
from storage import read


def interpolate(keys,t,easing):
    a,b=next(((a,b) for a,b in zip(keys,keys[1:]) if a['at']<=t<=b['at']),(keys[-2],keys[-1]))
    u=(t-a['at'])/(b['at']-a['at'])
    if easing=='speed_ramp':u=u-math.sin(2*math.pi*u)/(2*math.pi)
    elif easing=='smooth':u=u*u*(3-2*u)
    return {field:a[field]+(b[field]-a[field])*u for field in ['scale','x','y']}


def edge_warnings(image):
    warnings=[]
    for name,rows in [('top',range(min(16,image.height))),('bottom',range(image.height-1,max(-1,image.height-17),-1))]:
        count=0
        for y in rows:
            pixels=list(image.crop((0,y,image.width,y+1)).getdata())
            if sum(min(pixel[:3])>240 for pixel in pixels)/image.width<.98:break
            count+=1
        if count>=2:warnings.append(f'{name}: {count}+ nearly white full-width edge rows; inspect gutter/panel boundary')
    return warnings


def preview(image,shot,t,foreground_fit='framed'):
    # Same portrait fit/canvas/zoompan geometry as edit_render; no runtime clamp.
    target_h=1280 if foreground_fit=='full_frame' and shot.get('fit')=='safe_fill' else 900
    factor=(min if shot.get('fit')=='contain' else max)(720/image.width,target_h/image.height)
    if shot.get('ending_cover'):
        factor=min(720/image.width,1280/image.height)*.90/max(k['scale'] for k in shot['keyframes'])
    elif shot.get('fit')=='contain' and shot.get('protected_region')==[0,0,1,1]:
        factor=min(720/image.width,1280/image.height)*.94/max(k['scale'] for k in shot['keyframes'])
    rounding=math.floor if shot.get('fit')=='contain' else math.ceil
    fw,fh=[max(2,rounding(v*factor/2)*2) for v in image.size]
    units=math.ceil(max(fw/9,fh/16,720/9,1280/16));cw,ch=9*units,16*units
    keys=shot.get('keyframes')
    if not keys:raise ValueError('Author 2–3 explicit camera keys before review')
    k=interpolate(keys,t,shot.get('easing','speed_ramp'));vw,vh=720/k['scale'],1280/k['scale']
    x,y=(cw-vw)*k['x'],(ch-vh)*k['y'];ox,oy=(cw-fw)/2,(ch-fh)/2
    # Render preview directly at 216x384, avoiding huge panorama canvases.
    bg=ImageOps.fit(image,(216,384)).filter(ImageFilter.GaussianBlur(8))
    fg=image.transform((216,384),Image.Transform.EXTENT,( (x-ox)/fw*image.width,(y-oy)/fh*image.height,(x+vw-ox)/fw*image.width,(y+vh-oy)/fh*image.height),Image.Resampling.BICUBIC)
    mask=Image.new('L',image.size,255).transform((216,384),Image.Transform.EXTENT,((x-ox)/fw*image.width,(y-oy)/fh*image.height,(x+vw-ox)/fw*image.width,(y+vh-oy)/fh*image.height),Image.Resampling.BICUBIC)
    bg.paste(fg,(0,0),mask)
    warnings=[]
    if shot.get('protected_region'):
        l,u,r,b=shot['protected_region'];protected=[ox+l*fw,oy+u*fh,ox+r*fw,oy+b*fh]
        if protected[0]<x-.5 or protected[1]<y-.5 or protected[2]>x+vw+.5 or protected[3]>y+vh+.5:warnings.append('protected_region leaves authored viewport before clamp')
    return bg,{'at':round(t,3),'view_source':[round((x-ox)/fw*image.width,1),round((y-oy)/fh*image.height,1),round(vw/fw*image.width,1),round(vh/fh*image.height,1)],'warnings':warnings}


def review(path,output=None):
    path=Path(path).resolve();job=read(path);project=path.parent
    out=Path(output) if output else project/'review';out.mkdir(parents=True,exist_ok=True)
    frozen=read(project/'render-profile.json',None)
    foreground_fit=(frozen.get('foreground_fit','framed') if frozen is not None else 'full_frame' if job.get('editorial',{}).get('camera_contract')=='portrait_full_frame_v1' else 'framed')
    report=[];sheets=[]
    for start in range(0,len(job['shots']),5):
        sheet=Image.new('RGB',(900,425*min(5,len(job['shots'])-start)),'#ddd');draw=ImageDraw.Draw(sheet)
        for row,shot in enumerate(job['shots'][start:start+5]):
            from production_policy import ending_cover
            if ending_cover(job,shot):shot={**shot,'ending_cover':True}
            index=start+row;im=shot_image(project,shot);tile=ImageOps.contain(im,(210,384));sheet.paste(tile,((216-tile.width)//2,row*425+32));draw.text((5,row*425+5),f'{index:02} crop {im.width}x{im.height}',fill='black')
            samples=[]
            for col,t in enumerate([0,.5,1],1):
                still,audit=preview(im,shot,t,foreground_fit);samples.append(audit);sheet.paste(still,(col*225,row*425+32));draw.text((col*225,row*425+5),f'{t:.0%} {shot.get("motion")}',fill='black')
            dense=[preview(im,shot,t/16,foreground_fit)[1] for t in range(17)]
            report.append({'shot':index,'size':list(im.size),'aspect':round(im.width/im.height,3),'purpose':shot.get('purpose'),'crop_warnings':edge_warnings(im),'samples':dense})
        target=out/f'camera-{start//5+1:02}.jpg';sheet.save(target);sheets.append(str(target))
    (out/'camera-review.json').write_text(json.dumps({'note':'Static authored geometry, before timing/rate adjustment and protected-region clamp; inspect source and these stills. No audio timing verified.','shots':report},ensure_ascii=False,indent=2),encoding='utf-8')
    return {'shots':len(report),'sheets':sheets,'warnings':sum(len(r['crop_warnings'])+sum(bool(s['warnings']) for s in r['samples']) for r in report)}


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('job',type=Path);p.add_argument('--output',type=Path);a=p.parse_args();print(json.dumps(review(a.job,a.output),ensure_ascii=False))
