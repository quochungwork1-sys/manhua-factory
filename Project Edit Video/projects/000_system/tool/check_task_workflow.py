"""Run available source tests, or installed-runtime checks; never gen real tasks."""
import json,os,subprocess,sys
from pathlib import Path
from workspace import workspace_root
from storage import read,write,stamp


def commands(root,tool):
    if any(tool.glob('test_*.py')):
        return [('source regression',[sys.executable,'-X','utf8','-m','unittest','discover','-s',str(tool),'-p','test_*.py'])]
    if read(root.parent/'.manhua-ui-mode.json',{}).get('mode')=='source':
        return [('recovered runtime',[str(root.parent/'runtime/python/python.exe'),str(tool/'app.py'),'--runtime-check'])]
    return [('installed runtime',[str(root/'ManhuaFactory.exe'),'--runtime-check'])]


def main():
    root=workspace_root(__file__);tool=Path(__file__).resolve().parent
    settings=read(root/'settings.json',{});skill=Path(settings.get('skill_root',root.parent/'manhua-video-edit'))
    env=dict(os.environ,PYTHONUTF8='1')
    env['PYTHONPATH']=os.pathsep.join(map(str,[tool,tool/'cache/build_lib',skill/'scripts',skill/'.runtime']))
    env['PATH']=str(root.parent/'runtime/bin')+os.pathsep+env.get('PATH','')
    results=[]
    for name,command in commands(root,tool):
        try:
            proc=subprocess.run(command,cwd=root,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)
            results.append({'test':name,'passed':proc.returncode==0,'output':(proc.stdout+proc.stderr).strip()})
        except (OSError,subprocess.TimeoutExpired) as exc:
            results.append({'test':name,'passed':False,'output':str(exc)})
    report={'at':stamp(),'passed':all(r['passed'] for r in results),'checks':results,'limits':'Source fixtures or installed runtime only; no generation of real task audio/video.'}
    write(root/'input/000_system/workflow-checks.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
