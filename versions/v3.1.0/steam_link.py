"""Steam companion. Only the short-lived route owner needs elevation."""
import base64
import ctypes
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import socket
import threading
import time
import winreg
import psutil

CACHE = re.compile(r'\bcache[0-9]{1,4}-[a-z]{3}[0-9]{1,3}\.steamcontent\.com(?=[ ):/,]|$)',re.ASCII)
RATE = re.compile(r'^\[([0-9: -]+)\] Current download rate: ([0-9.]+) Mbps',re.M)

def locate():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam') as k:
            return Path(winreg.QueryValueEx(k,'SteamPath')[0])/'logs'/'content_log.txt'
    except OSError:
        return None

def parse(text):
    hosts={}
    for line in reversed(text.splitlines()):
        if 'Created download interface' in line or 'Negotiated HTTP' in line or '] stats:' in line:
            m=CACHE.search(line)
            if m:
                hosts.setdefault(m[0],None)
                if len(hosts)>=24: break
    rates=RATE.findall(text)
    endpoints={}
    for name,ip in re.findall(r' - ([\w.-]+) \(([0-9.]+):443 /',text):
        if CACHE.fullmatch(name): endpoints[ip]=name
    return list(hosts),(rates[-1][1]+' Mbps · '+rates[-1][0] if rates else ''),endpoints

def connected(processes,endpoints):
    active={}
    for proc in processes:
        try:
            for s in proc.net_connections(kind='tcp4'):
                if (s.status=='ESTABLISHED' and s.raddr and s.raddr.port==443
                        and s.raddr.ip in endpoints):
                    active[endpoints[s.raddr.ip]]=s.laddr.ip
        except (psutil.Error,OSError): pass
    return active

def select(links,ids):
    chosen=[l for l in links if l.index in ids and l.gateway]
    if not 2<=len(chosen)==len(set(ids))<=4:
        raise ValueError('Choose two to four connected adapters.')
    if len({l.gateway for l in chosen})!=len(chosen):
        raise ValueError('Choose one adapter per gateway. Try Ethernet and USB tethering.')
    return chosen

def assign(hosts,links,bindings):
    counts={l.index:0 for l in links}
    for idx in bindings.values():
        counts[idx]+=1
    for host in hosts:
        if host not in bindings:
            idx=min(counts,key=counts.get)
            counts[idx]+=1
            bindings[host]=idx
    return [dict(host=h,index=bindings[h]) for h in hosts]

def script(links,port,nonce):
    pairs=';'.join(f'{int(l.index)}="{ipaddress.IPv4Address(l.gateway)}"' for l in links)
    pre=f"$allowed=@{{{pairs}}};$port={int(port)};$nonce='{nonce}';$metric={1000+secrets.randbelow(8000)}\n"
    return pre+Path(__file__).with_name('steam_routes.ps1').read_text(encoding='utf8')

def elevate(source):
    data=base64.b64encode(source.encode('utf-16le')).decode('ascii')
    system=ctypes.create_unicode_buffer(512)
    ctypes.windll.kernel32.GetSystemDirectoryW(system,len(system))
    exe=str(Path(system.value)/'WindowsPowerShell/v1.0/powershell.exe')
    execute=ctypes.windll.shell32.ShellExecuteW
    execute.restype=ctypes.c_ssize_t
    if execute(None,'runas',exe,'-NoProfile -NonInteractive -EncodedCommand '+data,system.value,0)<=32:
        raise ValueError('Windows did not start the routing helper.')

class Steam:
    def __init__(self,manager):
        self.manager=manager
        self.path=locate()
        self.hosts=[]
        self.endpoints={}
        self.connected={}
        self.rate=''
        self.stamp=None
        self.lock=threading.RLock()
        self.stop=threading.Event()
        self.thread=None
        self.note='Monitoring only'
        self.routes=[]
        self.running=False
        self.used={}
        self.curves={}
        self.last={}
        self.tick=0
        self.selected=[]
        self.deadline=0

    def sample(self):
        now=time.monotonic()
        if now-self.tick<0.85: return
        processes=[p for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower()=='steam.exe']
        self.running=bool(processes)
        self.path=self.path or locate()
        try:
            stamp=self.path.stat().st_mtime_ns if self.path else None
            if stamp!=self.stamp:
                with self.path.open('rb') as f:
                    f.seek(max(0,f.seek(0,2)-1024*1024))
                    self.hosts,self.rate,self.endpoints=parse(f.read().decode('utf8','replace'))
                self.stamp=stamp
        except OSError:
            self.stamp=None
            self.hosts,self.rate,self.endpoints=[], '',{}
        self.connected=connected(processes,self.endpoints)
        stats=psutil.net_io_counters(pernic=True)
        for l in self.manager.links:
            if l.name not in stats: continue
            total=stats[l.name].bytes_recv
            delta=max(0,total-self.last.get(l.name,total))
            self.last[l.name]=total
            self.curves[l.name]=(self.curves.get(l.name,[])+[round(delta/max(.1,now-self.tick))])[-60:]
        self.tick=now

    def status(self):
        with self.lock:
            self.sample()
            return dict(running=self.running,found=self.stamp is not None,hosts=self.hosts,connected=self.connected,
                        rate=self.rate,curves=self.curves.copy(),note=self.note,routes=self.routes,
                        active=bool(self.thread and self.thread.is_alive()),used=self.used,
                        remaining=max(0,int(self.deadline-time.monotonic())),selected=self.selected)

    def start(self,data):
        with self.lock:
            if data.get('consent') is not True: raise ValueError('Confirm temporary routes and possible data charges.')
            if self.thread and self.thread.is_alive(): raise ValueError('Session already running.')
            self.sample()
            if not self.running or not self.stamp: raise ValueError('Open Steam and check its content log.')
            links=select(self.manager.links,data['ids'])
            limit=int(data['limit'])
            if not 1<=limit<=1048576: raise ValueError('Set a session threshold in MiB.')
            self.selected=[l.index for l in links]
            self.routes=[]
            self.used={}
            self.note='Waiting for administrator approval…'
            self.stop.clear()
            self.deadline=time.monotonic()+1800
            self.thread=threading.Thread(target=self.session,args=(links,limit*1048576),daemon=True)
            self.thread.start()
        return True

    def close(self):
        self.stop.set()
        if self.thread: self.thread.join(5)

    def session(self,links,limit):
        try:
            with socket.socket() as server:
                server.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                server.bind(('127.0.0.1',0))
                server.listen(1)
                server.settimeout(1)
                nonce=secrets.token_hex(24)
                elevate(script(links,server.getsockname()[1],nonce))
                until=time.monotonic()+30
                while not self.stop.is_set() and time.monotonic()<until:
                    try: conn,_=server.accept()
                    except socket.timeout: continue
                    with conn,conn.makefile('rb') as reader:
                        conn.settimeout(15)
                        if reader.readline(128).strip()!=nonce.encode(): continue
                        self.drive(links,limit,conn,reader)
                        return
                self.note='No helper connected. Routing is off.'
        except ValueError as e:
            self.note=str(e)
        except Exception:
            self.note='Helper disconnected. Cleanup unconfirmed. Restart Windows if routes remain.'
        finally:
            self.deadline=0
            self.routes=[]
            self.selected=[]

    def drive(self,links,limit,conn,reader):
        bindings={}
        baseline={}
        reason='Stopped'
        while not self.stop.is_set():
            with self.lock:
                self.sample()
                hosts=self.hosts.copy()
                for host,local in self.connected.items():
                    for link in links:
                        if link.ip==local:
                            bindings[host]=link.index
                hosts=[h for h in hosts if h not in self.connected]
            if time.monotonic()>=self.deadline:
                reason='30-minute session ended'
                break
            if not self.running or not self.stamp or any(l not in self.manager.links for l in links):
                reason='Steam or an adapter became unavailable'
                break
            stats=psutil.net_io_counters(pernic=True)
            if any(l.name not in stats for l in links):
                reason='Adapter counters unavailable'
                break
            self.used={l.name:stats[l.name].bytes_recv-baseline.setdefault(l.name,stats[l.name].bytes_recv) for l in links}
            if any(n<0 or n>=limit for n in self.used.values()):
                reason='Adapter threshold reached or counter reset'
                break
            conn.sendall(json.dumps(assign(hosts,links,bindings)).encode()+b'\n')
            reply=reader.readline(512)
            if reply.startswith(b'closed '):
                self.note='Helper ended. '+('Routes cleared.' if reply.strip()==b'closed 0' else 'Check routes.')
                return
            if reply.strip()==b'failed':
                reason='Windows route check failed'
                break
            self.routes=json.loads(reply)
            self.note='Routing enabled' if self.routes else 'Waiting for eligible Steam caches'
            self.stop.wait(2)
        self.note='Removing temporary routes…'
        conn.sendall(b'stop\n')
        reply=reader.readline(512).strip()
        self.note=reason+('. Routes cleared.' if reply==b'closed 0' else '. Cleanup unconfirmed. Restart Windows if needed.')
