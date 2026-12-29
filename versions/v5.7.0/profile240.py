import datetime,json,threading,time,math
from pathlib import Path
from transfer import atomic

class Ledger:
    def __init__(self,path):
        self.path=Path(path)
        self.lock=threading.RLock()
        self.data=json.loads(self.path.read_text(encoding="utf8")) if self.path.exists() else {}
        self.res={}
        self.routes={}
        self.next={}
        self.cap=0
        self.dirty=False

    def routers(self,links):
        # Only use the existing neighbour cache. No external IP service.
        import hashlib,subprocess,re,os
        if not any(l.gateway for l in links):
            with self.lock:self.routes={}
            return
        try:
            raw=subprocess.check_output([str(Path(os.environ["SystemRoot"])/"System32"/"arp.exe"),"-a"],creationflags=subprocess.CREATE_NO_WINDOW,timeout=3).decode("ascii","ignore")
        except (AttributeError,OSError,subprocess.SubprocessError,RuntimeError):
            with self.lock:self.routes={}
            return
        routes={}
        for link in links:
            if not link.gateway:continue
            section=re.search(r"(?m)^.*?\b"+re.escape(link.ip)+r"\s+---[^\n]*\n((?:[ \t]+[^\n]*\n)*)",raw)
            if section:
                entry=re.search(r"(?im)^\s*"+re.escape(link.gateway)+r"\s+([0-9a-f-]{17})\s",section[1])
                if entry:routes[link.name]=hashlib.sha256(entry[1].lower().encode()).hexdigest()[:16]
        with self.lock:
            self.routes={l.name:routes[l.name] for l in links if l.name in routes and
                all(m.name in routes for m in links if m.gateway==l.gateway)}

    def row(self,key):
        r=self.data.setdefault(key,{})
        today=str(datetime.date.today())
        if r.get('month')!=today[:7]:r.update(month=today[:7],monthly=0)
        if r.get('day')!=today:r.update(day=today,daily=0)
        return r

    def configure(self,key,settings):
        with self.lock:
            vals={k:float(settings.get(k,0)) for k in ('speed','dayLimit','monthLimit')}
            if not all(math.isfinite(v) and 0<=v<=1e10 for v in vals.values()):raise ValueError("Enter nonnegative limits.")
            self.row(key).update(vals,group=str(settings.get('group','')).strip()[:48])
            self.dirty=True
            self.flush()

    def remaining(self,key):
        with self.lock:
            r=self.row(key)
            return min([2**63]+[int(r[k]*1048576)-r[f] for k,f in [('dayLimit','daily'),('monthLimit','monthly')] if r.get(k)])-self.res.get(key,0)

    def release(self,key,n,received):
        self.res[key]-=n
        r=self.row(key)
        r['monthly']+=received
        r['daily']+=received
        self.dirty=True

    def observe(self,l,s):
        with self.lock:
            self.row(l.name).update(bps=s.speed[l],latency=s.delay[l],variation=s.jitter[l],stamp=time.time(),gateway=l.gateway)
            self.dirty=True

    def seed(self,l,s):
        with self.lock:
            r=self.row(l.name)
            s.groups[l]=r.get('group') or self.routes.get(l.name) or l.gateway or l
            if r.get('gateway')==l.gateway and time.time()-r.get('stamp',0)<3600:
                s.speed[l]=r['bps']
                s.delay[l]=r['latency']
                s.jitter[l]=r['variation']
                s.width[l]=min(8,max(1,int(r['bps']*.45/524288)))

    def flush(self):
        with self.lock:
            if self.dirty:
                atomic(self.path,self.data)
                self.dirty=False
