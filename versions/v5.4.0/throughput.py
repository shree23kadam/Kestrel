"""Feedback for large, uncapped HTTP range jobs."""
import threading
import time

_history={}
_lock=threading.Lock()


class Feedback:
    def __init__(self,key,limit,initial=1):
        self.key=key
        self.limit=limit
        with _lock:
            stamp,lanes,protocol=_history.get(key,(0,initial,None))
        if time.monotonic()-stamp>900:
            lanes,protocol=initial,None
        self.lanes=min(limit,lanes)
        self.protocol=protocol
        self.scores={}
        self.trials=["standard","h2","h3"]*2
        self.started=None
        self.sample=None
        self.best=0
        self.best_lanes=self.lanes
        self.steady=0

    def choose(self):
        if self.protocol:
            return self.protocol
        if self.trials:
            return self.trials.pop(0)
        return max(self.scores,key=self.scores.get,default="standard")

    def observe(self,protocol,rate):
        if self.protocol or not protocol:
            return
        prior=self.scores.get(protocol)
        self.scores[protocol]=rate if prior is None else (prior+rate)/2
        if not self.trials and len(self.scores)==3:
            self.protocol=max(self.scores,key=self.scores.get)
            with _lock:
                if len(_history)>=128:_history.pop(next(iter(_history)))
                _history[self.key]=(time.monotonic(),self.lanes,self.protocol)

    def failed(self,protocol):
        if protocol and protocol!="standard":
            self.protocol="standard"
        self.lanes=max(1,self.lanes//2)
        self.started=None
        self.sample=None
        self.best=0
        self.best_lanes=self.lanes
        self.steady=0

    def update(self,received,now):
        if self.started is None:
            self.started=now
            self.initial=received
            return
        elapsed=now-self.started
        if elapsed<.8 or received-self.initial<1048576:
            return
        rate=(received-self.initial)/elapsed
        self.started=now
        self.initial=received
        if self.sample is None:
            self.sample=rate
            return
        rate=(self.sample+rate)/2
        self.sample=None
        if self.steady:
            self.steady-=1
            if rate>=self.best*.75 and self.steady:
                return
            self.best=0
        if rate>self.best*1.05:
            step=2 if getattr(self,"gentle",False) and self.lanes>=8 and self.best and rate<1.15*self.best else self.lanes
            self.best=rate
            self.best_lanes=self.lanes
            self.lanes=min(self.limit,self.lanes+step)
        else:
            self.lanes=self.best_lanes
            self.steady=6
        with _lock:
            if len(_history)>=128:
                _history.pop(next(iter(_history)))
            _history[self.key]=(now,self.best_lanes,self.protocol)
