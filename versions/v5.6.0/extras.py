"""Windows opt-ins. No clipboard reads or power requests on startup."""
import os,sys,ctypes,time,subprocess,configparser,winreg
from pathlib import Path
from urllib.parse import urlsplit

MENU=r"Software\Classes\SystemFileAssociations\.url\shell\Kestrel560"

def explorer(enabled):
    if enabled:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,MENU) as key:
            winreg.SetValue(key,"",winreg.REG_SZ,"Review in Kestrel 5.6.0")
            winreg.SetValue(key,"command",winreg.REG_SZ,'"'+sys.executable+'" --shortcut "%1"')
    else:
        for suffix in ("\\command",""):
            try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER,MENU+suffix)
            except FileNotFoundError: pass

def valid(value):
    try:
        u=urlsplit(value)
        return len(value)<16000 and u.scheme in ("http","https") and u.hostname and u.username is None and not any(c.isspace() for c in value)
    except ValueError: return False

def shortcut(path):
    p=Path(path)
    if p.suffix.lower()!=".url" or p.stat().st_size>65536: raise ValueError()
    cp=configparser.ConfigParser(interpolation=None)
    raw=p.read_bytes()
    cp.read_string(raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig"))
    url=cp["InternetShortcut"]["URL"]
    if not valid(url): raise ValueError()
    return url

def clipboard():
    user,kernel=ctypes.windll.user32,ctypes.windll.kernel32
    if not user.OpenClipboard(None): return ""
    try:
        user.GetClipboardData.restype=ctypes.c_void_p
        kernel.GlobalLock.restype=ctypes.c_void_p
        h=ctypes.c_void_p(user.GetClipboardData(13))
        if not h: return ""
        ptr=kernel.GlobalLock(h)
        if not ptr: return ""
        try:
            if kernel.GlobalSize(h)>32768: return ""
            text=ctypes.wstring_at(ptr).strip()
            return batch(text)
        finally: kernel.GlobalUnlock(h)
    finally: user.CloseClipboard()

def arm(m,request):
    with m.lock:
        if not request:
            m.power=m.deadline=m.power_info=None
            return
        if m.power:raise ValueError("Cancel the current completion action first.")
        ids={uid for uid,j in m.jobs.items() if j["state"] in ("Queued","Running","Paused")}
        if request is True:request=dict(id=next(iter(ids)),action="Shut down",all=True)
        uid=request["id"]
        action=request["action"]
        if uid not in ids or action not in ("Sleep","Hibernate","Shut down","Restart"):
            raise ValueError("Choose an ongoing download and a power action.")
        m.power_info=dict(action=action,all=bool(request.get("all")),id=uid,
                          force=action in ("Shut down","Restart") and bool(request.get("force")))
        m.power=ids if m.power_info["all"] else {uid}
        m.deadline=None

def check_power(m):
    with m.lock:
        if not m.power or m.exit.is_set():return
        states=[m.jobs.get(i,{}).get("state") for i in m.power]
        if any(s not in ("Queued","Running","Paused","Complete") for s in states) or (
            m.power_info["all"] and any(i not in m.power and j["state"] in ("Running","Queued","Paused","Stopping") for i,j in m.jobs.items())):
            return arm(m,False)
        if not all(s=="Complete" for s in states) or m.power.intersection(m.live):
            m.deadline=None
            return
        if not m.deadline:m.deadline=time.monotonic()+60
        if time.monotonic()<m.deadline:return
        info=m.power_info
        arm(m,False)
    action=info["action"]
    if action in ("Sleep","Hibernate"):
        import ctypes
        if not ctypes.windll.powrprof.SetSuspendState(int(action=="Hibernate"),0,0):
            raise OSError("Windows could not "+action.lower())
    else:
        args=[os.path.join(os.environ["SystemRoot"],"System32","shutdown.exe"),
              "/s" if action=="Shut down" else "/r","/t","0"]
        if info["force"]:args.append("/f")
        subprocess.run(args,creationflags=subprocess.CREATE_NO_WINDOW,check=True)

def batch(text):
    links=list(dict.fromkeys(v.strip() for v in text.splitlines() if v.strip()))
    return "\n".join(links) if len(links)<=100 and all(valid(v) for v in links) else ""


