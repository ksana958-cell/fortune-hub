"""Single paced FIFO shared by the library, monitor and manual import."""
import time,threading,queue
from concurrent.futures import Future
from urllib.error import HTTPError
class SteamQueue:
    def __init__(self,call,interval=.65):
        self.call=call;self.interval=interval;self.q=queue.Queue(128);self.cache={};self.pause=0
        threading.Thread(target=self.worker,daemon=True).start()
    def __call__(self,path,**params):
        f=Future();self.q.put((f,path,params),timeout=2)
        try:return f.result(timeout=22)
        except TimeoutError:f.cancel();raise
    def worker(self):
        last=0
        while True:
            f,path,p=self.q.get()
            try:
                if not f.set_running_or_notify_cancel():continue
                k=(path,tuple(sorted(p.items())));now=time.monotonic();cached=self.cache.get(k)
                if cached and now-cached[0]<60:r=cached[1]
                else:
                    if now<self.pause:raise HTTPError('https://api.steampowered.com/',429,'cooldown',{},None)
                    time.sleep(max(0,last+self.interval-now));last=time.monotonic()
                    try:r=self.call(path,**p)
                    except HTTPError as e:
                        if e.code==429:self.pause=time.monotonic()+300
                        raise
                    self.cache[k]=(time.monotonic(),r)
                    if len(self.cache)>512:self.cache.pop(next(iter(self.cache)))
                f.set_result(r)
            except Exception as e:f.set_exception(e)
            finally:self.q.task_done()
