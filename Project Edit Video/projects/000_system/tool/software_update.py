"""Release discovery and verified downloads; no embedded GitHub credentials."""
import hashlib,json,re,urllib.request,urllib.error
from pathlib import Path
from urllib.parse import urlsplit
from app_version import VERSION,REPOSITORY
from https_trust import context as tls_context

ASSET='ManhuaFactory-Update.zip'

def version(value):
    if not re.fullmatch(r'v?\d+\.\d+\.\d+\.\d+',value):raise ValueError('Phiên bản cập nhật không hợp lệ')
    return tuple(map(int,value.lstrip('v').split('.')))

def request(url):
    parts=urlsplit(url)
    if parts.scheme!='https' or parts.hostname not in {'api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'}:
        raise ValueError('Nguồn cập nhật không hợp lệ')
    return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'ManhuaFactory/'+VERSION}),timeout=30,context=tls_context())

def latest():
    try:
        with request(f'https://api.github.com/repos/{REPOSITORY}/releases/latest') as response:
            data=json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code==404:raise ValueError('Chưa có bản phát hành trên GitHub') from exc
        raise
    tag=data['tag_name'];version(tag)
    assets=data.get('assets',[])
    asset=next((item for item in assets if item['name']==ASSET),None)
    if not asset:raise ValueError('Bản phát hành chưa có gói cập nhật')
    expected=asset.get('digest','')
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',expected):raise ValueError('GitHub chưa cung cấp SHA-256 của gói cập nhật')
    url=asset['browser_download_url']
    if not url.startswith(f'https://github.com/{REPOSITORY}/releases/download/{tag}/'):raise ValueError('Sai kho phát hành')
    return {'version':tag.lstrip('v'),'newer':version(tag)>version(VERSION),'notes':data.get('body',''),
            'url':url,'sha256':expected.split(':')[1],'size':asset['size']}

def download(release,folder):
    if not 0<release['size']<300*1024*1024:raise ValueError('Kích thước gói cập nhật không hợp lệ')
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    target=folder/ASSET;temporary=folder/(ASSET+'.part');size=0;digest=hashlib.sha256()
    with request(release['url']) as response,temporary.open('wb') as stream:
        while chunk:=response.read(1024*1024):
            size+=len(chunk)
            if size>release['size']:raise ValueError('Gói tải về vượt kích thước khai báo')
            stream.write(chunk);digest.update(chunk)
    if size!=release['size'] or digest.hexdigest()!=release['sha256']:raise ValueError('SHA-256 gói cập nhật không khớp')
    from update_runner import verify
    verify(temporary)
    temporary.replace(target)
    return target
