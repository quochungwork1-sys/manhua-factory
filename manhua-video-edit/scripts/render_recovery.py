"""Round numerical noise and recover one generated-PNG decoder failure."""
import math,os
from pathlib import Path
from PIL import Image

def camera_keys(keys,max_scale):
    result=[]
    for key in keys:
        item=dict(key)
        for field in ('at','scale','x','y'):
            value=float(item[field])
            if not math.isfinite(value):raise ValueError('Camera key must be finite')
            item[field]=round(value,12)
        if not 1<=item['scale']<=max_scale or not 0<=item['x']<=1 or not 0<=item['y']<=1 or not 0<=item['at']<=1:
            raise ValueError('Camera key outside safe range')
        result.append(item)
    return result

def render_scene(run,command,log,generated_pngs):
    try:return run(command,log)
    except RuntimeError as exc:
        message=str(exc)
        if 'inflate returned error' not in message or '[png @' not in message:raise
        # These paths are generated foreground/background rasters, never source
        # images. Decode completely before replacing anything; corrupt pixels
        # are not accepted or guessed.
        log=Path(log)
        if log.exists():log.with_suffix('.first-attempt.log').write_bytes(log.read_bytes())
        for value in generated_pngs:
            path=Path(value);temporary=path.with_name(path.stem+f'.retry-{os.getpid()}.png')
            with Image.open(path) as image:
                image.load();image.save(temporary,format='PNG')
            os.replace(temporary,path)
        retry=[]
        for arg in command:
            if str(arg)=='-i':retry.extend(['-threads','1'])
            retry.append(arg)
        log.with_suffix('.recovery.txt').write_text('PNG inflate decoder failure; fully decoded and losslessly rewrote generated rasters; retry once with one decoder thread.\n'+message,encoding='utf-8')
        return run(retry,log)
