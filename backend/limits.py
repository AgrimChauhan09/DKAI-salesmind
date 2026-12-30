"""Request limits for the online version. Counts are in memory, so they start again when the server restarts."""
import threading, time

class Limit:
    """At most `count` uses per key within `seconds`. No count means no limit."""
    def __init__(self,count,seconds): self.count,self.seconds,self.used,self.lock = count,seconds,{},threading.Lock()
    def take(self,key):
        if not self.count: return True
        now = time.time()
        with self.lock:
            for k in [k for k,v in self.used.items() if v[-1]<now-self.seconds]: del self.used[k]
            recent = [t for t in self.used.get(key,[]) if t>now-self.seconds]
            if len(recent)>=self.count: return False
            self.used[key] = recent+[now]
            return True
