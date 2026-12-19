"""Bounded retries for transient TTS service and download failures."""
import time
import requests

def get(url,**kwargs):
    for attempt in range(4):
        try:
            response=requests.get(url,**kwargs)
            response.raise_for_status()
            return response
        except (requests.ConnectionError,requests.Timeout,requests.HTTPError) as exc:
            response=getattr(exc,'response',None)
            retry=response is None or response.status_code in {408,429,500,502,503,504}
            if not retry or attempt==3:raise
            print(f'TTS tạm lỗi; thử lại {attempt+1}/3',flush=True)
            time.sleep((2,5,10)[attempt])
