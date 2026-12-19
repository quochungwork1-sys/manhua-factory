"""Keep implementation and durable runtime under projects/000_system."""
from workspace import workspace_root
import ast,json,os,re,shutil
from pathlib import Path

def prepare_code(tool):
    changed=[]
    for p in tool.glob('*.py'):
        text=p.read_text(encoding='utf-8-sig')
        if 'workspace_root(__file__)' not in text:continue
        text=text.replace('workspace_root(__file__)','workspace_root(__file__)')
        tree=ast.parse(text);lines=text.splitlines(keepends=True)
        at=tree.body[0].end_lineno if tree.body and isinstance(tree.body[0],ast.Expr) and isinstance(tree.body[0].value,ast.Constant) and isinstance(tree.body[0].value.value,str) else 0
        while at<len(lines) and lines[at].startswith('from __future__'):at+=1
        lines.insert(at,'from workspace import workspace_root\n');p.write_text(''.join(lines),encoding='utf-8');changed.append(p.name)
    return changed

def consolidate(root):
    root=Path(root).resolve();system=root/'projects/000_system';runtime=system/'runtime';runtime.mkdir(parents=True,exist_ok=True)
    # Do not place the marker until all old paths have been transferred.
    for base,names in [(root,['settings.json','output-layout.json','queue.json','planning-status.json']),(root/'input/000_system',['history.json','execution.json','manual-packages.json'])]:
        for name in names:
            for path in base.glob(name+'*'):
                if path.is_file():
                    target=runtime/path.name
                    if target.exists():raise FileExistsError(target)
                    path.rename(target)
    for name in ['BAT-DAU.txt','QUY-TRINH.txt','PLANNER.md','RA-SOAT-WORKFLOW.txt','FEEDBACK-2026-11-12.txt']:
        p=root/name
        if p.exists():
            dest=system/'legacy-docs'/p.name;dest.parent.mkdir(exist_ok=True);p.rename(dest)
    for name in ['revision-review','__pycache__']:
        p=root/name
        if p.exists():p.rename(system/name)
    old=root/'input/000_system'
    for p in list(old.glob('GPT-UPLOAD-LOG*')):
        dest=system/'legacy-logs'/p.name;dest.parent.mkdir(exist_ok=True);p.rename(dest)
    (system/'layout.json').write_text(json.dumps({'version':2,'workflow':'task-v2','tool':'projects/000_system/tool','runtime':'projects/000_system/runtime'},indent=2),encoding='utf-8')
    tool=root/'tool';target=system/'tool'
    if not tool.is_junction():
        tool.rename(target)
        import subprocess
        # Native PowerShell creates the compatibility junction, never a shell delete.
        script="New-Item -ItemType Junction -Path '"+str(tool).replace("'","''")+"' -Target '"+str(target).replace("'","''")+"' | Out-Null"
        subprocess.run(['powershell.exe','-NoProfile','-Command',script],check=True,creationflags=0x08000000)
        import ctypes;ctypes.windll.kernel32.SetFileAttributesW(str(tool),2)
    return {'system':str(system),'tool':str(target)}

if __name__=='__main__':
    tool=Path(__file__).resolve().parent
    print('Updated root resolution:',prepare_code(tool))
