"""Windows opt-ins. No clipboard reads or power requests on startup."""
import os,sys,ctypes,time,subprocess,configparser,winreg
from pathlib import Path
from urllib.parse import urlsplit

MENU=r"Software\Classes\SystemFileAssociations\.url\shell\Kestrel412"

def explorer(enabled):
    if enabled:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,MENU) as key:
            winreg.SetValue(key,"",winreg.REG_SZ,"Review in Kestrel 4.0.12")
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

def arm(m,enabled):
    with m.lock:
        ids={uid for uid,j in m.jobs.items() if j["state"] in ("Queued","Running","Paused")}
        if enabled and not ids: raise ValueError("Start or queue a download first.")
        m.power=ids if enabled else None
        m.deadline=None

def check_power(m):
    with m.lock:
        if not m.power or m.exit.is_set(): return
        if any(uid not in m.jobs or m.jobs[uid]["state"] in ("Saved","Failed","Stopping") for uid in m.power) or any(
                uid not in m.power and j["state"]!="Complete" for uid,j in m.jobs.items() if j["state"] in ("Queued","Running","Paused","Stopping")):
            arm(m,False)
        elif all(m.jobs[uid]["state"]=="Complete" for uid in m.power) and not m.live:
            if not m.deadline: m.deadline=time.monotonic()+60
            elif time.monotonic()>=m.deadline:
                arm(m,False)
                subprocess.run([os.path.join(os.environ["SystemRoot"],"System32","shutdown.exe"),"/s","/t","0"],
                               creationflags=subprocess.CREATE_NO_WINDOW,check=True)

def batch(text):
    links=list(dict.fromkeys(v.strip() for v in text.splitlines() if v.strip()))
    return "\n".join(links) if len(links)<=100 and all(valid(v) for v in links) else ""


