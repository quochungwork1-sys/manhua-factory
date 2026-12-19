"""Keep earlier MP4 generations beside their canonical replacement."""
import re
from pathlib import Path

def keep_previous(output):
    output=Path(output)
    if not output.exists():return None
    pattern=re.compile(re.escape(output.stem)+r'_old(\d+)\.mp4$',re.I)
    numbers=[int(m[1]) for p in output.parent.iterdir() if (m:=pattern.fullmatch(p.name))]
    number=max(numbers,default=0)+1
    while True:
        target=output.with_name(output.stem+f'_old{number}.mp4')
        if target.exists():number+=1;continue
        try:output.rename(target);return target
        except FileExistsError:number+=1
