import base64
import ctypes
import json
import os
import sys
import threading
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from manager import Manager
import extras
from transfer import atomic

ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ["LOCALAPPDATA"])/"Kestrel"/"5.8.6"
TEST="--smoke" in sys.argv


@lru_cache(maxsize=2)
def interface_html(name):
    html=(ROOT/name).read_text(encoding="utf8")
    logo=(ROOT/"Browser"/"wordmark.svg").read_bytes()
    html=html.replace("__KESTREL_LOGO__", "data:image/svg+xml;base64,"+base64.b64encode(logo).decode("ascii"))
    fonts={
        "__KESTREL_TEXT_FONT__":"BarlowSemiCondensed-Regular.ttf",
        "__KESTREL_SEMIBOLD_FONT__":"BarlowSemiCondensed-SemiBold.ttf",
    }
    for marker,filename in fonts.items():
        font=(ROOT/"Browser"/"fonts"/filename).read_bytes()
        html=html.replace(marker,base64.b64encode(font).decode("ascii"))
    return html


def startup(enable=None):
    import winreg, subprocess
    path=r"Software\Microsoft\Windows\CurrentVersion\Run"
    args=[sys.executable]
    if not getattr(sys,"frozen",False): args.append(str(ROOT/"desktop.py"))
    cmd=subprocess.list2cmdline(args+["--startup"])
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,path,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE) as key:
        if enable is True: winreg.SetValueEx(key,"Kestrel4",0,winreg.REG_SZ,cmd)
        elif enable is False:
            try: winreg.DeleteValue(key,"Kestrel4")
            except FileNotFoundError: pass
        try: return winreg.QueryValueEx(key,"Kestrel4")[0]==cmd
        except FileNotFoundError: return False

_UPDATE_CACHE={"ts":0,"data":None}
def _update_cache():
    global _UPDATE_CACHE
    import time
    now=time.time()
    if now-_UPDATE_CACHE["ts"] < 600 and _UPDATE_CACHE["data"] is not None:
        return _UPDATE_CACHE["data"]
    # Refresh in background; return current cached (possibly None) without blocking.
    def _refresh():
        global _UPDATE_CACHE
        try:
            from updater import latest, VERSION, version_tuple
            rel=latest()
            available = rel is not None and version_tuple(rel["version"])>version_tuple(VERSION)
            _UPDATE_CACHE["data"]={"version": (rel["version"] if rel else VERSION), "available": available}
            _UPDATE_CACHE["ts"]=time.time()
        except Exception:
            _UPDATE_CACHE["ts"]=time.time()
            if _UPDATE_CACHE["data"] is None:
                _UPDATE_CACHE["data"]={"version": None, "available": False}
    if _UPDATE_CACHE["data"] is None:
        _refresh()
    else:
        threading.Thread(target=_refresh,daemon=True).start()
    return _UPDATE_CACHE["data"]

class Bridge:
    updating=threading.Lock()
    def dispatch(self,action,payload=None):
        try:
            if action=="reviewed":
                manager.reviewing=False
                return True
            if action=="check_update":
                import updater
                release=updater.latest()
                return {"available":bool(release),"version":release["version"] if release else "","release":release}
            if action=="update_info":
                import updater
                rem=updater.UpdateReminder(manager.home/"update-reminder.json")
                return {"cached":_update_cache(),"reminder":rem.data}
            if action=="update_decision":
                import updater
                if not isinstance(payload,dict): raise ValueError("Invalid update decision.")
                ver=payload.get("version","")
                act=payload.get("action","")
                updater.version_tuple(ver)
                rem=updater.UpdateReminder(manager.home/"update-reminder.json")
                if act=="remind":
                    rem.snooze(24)
                    return True
                if act=="skip":
                    rem.skip(ver)
                    return True
                if act=="close":
                    return True
                if act=="install":
                    return self.dispatch("install_update",ver)
                raise ValueError("Unknown update action.")
            if action=="show_update_popup":
                if not isinstance(payload,dict) or not payload.get("version"):
                    raise ValueError("No release details available.")
                _show_update_popup(payload)
                return True
            if action=="install_update":
                import updater
                if not getattr(sys,"frozen",False):
                    raise ValueError("Install Kestrel to use automatic updates.")
                if not self.updating.acquire(blocking=False):
                    raise ValueError("An update is already in progress.")
                try:
                    release=updater.latest()
                    if not release or release["version"]!=payload:
                        raise ValueError("The latest release changed. Check again.")
                    installer=updater.download(release)
                    updater.launch(installer,release["version"],startup())
                    threading.Timer(.6,request_quit).start()
                    return True
                except Exception:
                    self.updating.release()
                    raise
            if action=="startup": return {"enabled":startup(payload)}
            if action=="defaults": return manager.defaults(payload)
            if action=="clear_pending_popup": manager.pending_popup=None; return True
            if action=="scan": return manager.refresh()
            if action=="snapshot": return manager.snapshot()
            if action=="remove_history": return manager.remove_history(payload)
            if action=="preview":
                from transfer import preview
                link=next((l for l in manager.links if l.name==payload[1]),None)
                if not link:raise ValueError("Choose an available connection.")
                return preview(payload[0],link,manager.ledger)
            if action=="torrent_preview":
                from native240 import torrent_preview
                return torrent_preview(payload[0],[l for l in manager.links if l.name in payload[1]],manager.ledger)
            if action=="torrent":
                chosen=window.create_file_dialog(webview.FileDialog.OPEN,file_types=("Torrent (*.torrent)",))
                return chosen[0] if chosen else ""
            if action=="profile":
                manager.ledger.configure(*payload)
                return True
            if action=="dashboard":
                import dashboard240
                dashboard240.open_panel(manager)
                return True
            if action=="queue":
                manager.enqueue_form(payload)
            elif action=="job": manager.action(*payload)
            elif action=="watch":
                manager.sequence=ctypes.windll.user32.GetClipboardSequenceNumber()
                manager.watch=bool(payload)
            elif action=="power": extras.arm(manager,payload)
            elif action=="menu": extras.explorer(payload)
            elif action=="folder":
                chosen=window.create_file_dialog(webview.FileDialog.FOLDER)
                return chosen[0] if chosen else ""
            elif action=="reports": os.startfile(str(manager.home))
            elif action=="refresh": threading.Thread(target=manager.refresh,daemon=True).start()
            elif action=="limit":
                manager.defaults({"limit":payload})
            elif action=="hide":
                if not tray.visible: raise ValueError("Tray icon unavailable.")
                window.hide()
            elif action=="extension":
                import shutil
                target=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Kestrel"/"Browser" if getattr(sys,"frozen",False) else ROOT/"Browser"
                if not (target/"manifest.json").is_file():
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copytree(ROOT/"Browser",target,dirs_exist_ok=True)
                os.startfile(str(target))
            elif action=="repair_capture":
                return repair_browser_capture()
            return True
        except Exception as e:
            return {"error":str(e)}


class Popup:
    def __init__(self,url="",job=None,hint=""):
        self.handoff=""
        self.hint=hint
        self.url=url
        self.job=job
        self._lock=threading.Lock()
        self.used=False
        self._decision=202

    def _dismiss(self):
        with self._lock:
            if self._decision==202:self._decision=204

    def info(self):
        from urllib.parse import unquote
        from transfer import short_default, browser_filename, url_filename
        if self.job:
            p=Path(self.job["result"])
            name,folder=p.name,str(p.parent)
            site=self.job["host"]
            if p.is_file(): site+=f"  ·  {p.stat().st_size:,} bytes"
        else:
            u=urlsplit(self.url)
            name=browser_filename(self.hint,self.url) or short_default(url_filename(self.url) or "Download",False)
            folder,site=manager.folder,u.hostname
        with manager.lock:
            renewals=[] if self.job else [{"id":k,"label":v["label"]} for k,v in manager.jobs.items()
                if v["state"] in ("Failed","Saved") and v["mode"] in ("auto","file","zip","tar") and v["host"]==site]
        return dict(renewals=renewals,url=self.url,name=name,folder=folder,site=site,theme=manager.theme,
                    done=bool(self.job),protection=manager.protection,plan=manager.browserPlan or dict(mode=manager.output,strategy="smart"),
                    links=self.adapters())

    def adapters(self):
        return [a.name for a in manager.links]

    def browse(self):
        v=self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return v[0] if v else ""

    def defer_to_app(self,name,folder,adapter):
        manager.pending_popup=dict(url=self.url,name=name.strip(),folder=folder,plan=adapter if isinstance(adapter,dict) else {})
        self._decision=204
        self._dismiss()
        try: self._window.destroy()
        except Exception: pass
        return True

    def preview(self,url,adapter):
        from transfer import preview
        link=next((l for l in manager.links if l.name==adapter),None)
        if not link:return {"supported":False,"reason":"Choose an available connection."}
        try:
            return preview(url,link,manager.ledger)
        except Exception as exc:
            return {"supported":False,"reason":str(exc)}

    def finish(self,action,name,folder,adapter,remember):
        with self._lock:
            if self.used:return
            try:
                if self.job:
                    if remember:manager.defaults(dict(showDone=False))
                    p=Path(self.job["result"])
                    if action=="later":os.startfile(str(p.parent))
                    if action=="start":os.startfile(str(p))
                elif action=="renew":
                    with manager.lock:
                        uid=adapter["renew"]
                        if self.handoff:raise ValueError("Use a new job for browser capture.")
                        if not any(row["id"]==uid for row in self.info()["renewals"]):raise ValueError("Job changed. Reopen download.")
                        manager.action(uid,"replace",{"url":self.url})
                    self._decision=201
                elif action in ("later","start"):
                    if self.handoff and time.monotonic()>self.claim_deadline:raise ValueError("Browser request expired. Retry from the extension.")
                    names=list(dict.fromkeys(adapter["names"]))
                    if not names or not set(names).issubset(self.adapters()):
                        raise ValueError("Choose an available connection.")
                    mode,strategy=adapter["mode"],adapter["strategy"]
                    force_type=adapter.get("forceType")
                    if adapter.get("force") and force_type in ("zip","tar","rar","7z","targz","gz","tarxz","tarbz2","tarzst"):
                        mode=force_type
                    priority={n:max(1,min(4,int(adapter["priority"].get(n,2)))) for n in names}
                    plan=dict(mode=mode,strategy=strategy,names=names,priority=priority)
                    if adapter.get("selection"): plan["selection"]=adapter["selection"]
                    manager.enqueue(dict(handoff=self.handoff,url=self.url,folder=folder,name=name.strip(),filename_hint=self.hint,**plan,
                        sha="",caps={},rate=0,scheduled=0,later=action=="later",skip_scan=bool(adapter.get("skip_scan")),protection=adapter.get("protection",manager.protection)))
                    self._decision=201
                    self.used=True
                    if remember:manager.defaults(dict(autoStart=True,folder=folder,browserPlan=plan))
                self.used=True
            except Exception as exc:
                if not self.used:return str(exc)
        self._dismiss()
        self._window.destroy()

    def _show(self):
        self._window=webview.create_window("Kestrel  ·  "+("Download complete" if self.job else "Download file"),
            html=interface_html("popup.html"),js_api=self,
            width=552,height=370 if self.job else 690,resizable=True,on_top=True,hidden=TEST)
        self._window.events.closed += self._dismiss
        return self._window

def repair_browser_capture(target=None,native_manifest=None,profile_home=None,open_browsers=True):
    import shutil, subprocess
    from urllib.request import Request, urlopen
    from updater import VERSION
    local=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))
    target=Path(target) if target else local/"Programs"/"Kestrel"/"Browser"
    native_manifest=Path(native_manifest) if native_manifest else local/"Programs"/"Kestrel"/"Native"/"com.kestrel.launcher.json"
    profile_home=Path(profile_home) if profile_home else manager.home
    source=ROOT/"Browser"
    if not (source/"manifest.json").is_file():
        raise ValueError("Missing extension source files.")
    target.mkdir(parents=True,exist_ok=True)
    if source.resolve()!=target.resolve():
        shutil.copytree(source,target,dirs_exist_ok=True)
    host_exe=native_manifest.parent/"KestrelHost.exe"
    if host_exe.is_file():
        try: subprocess.run([str(host_exe),"--register"],creationflags=subprocess.CREATE_NO_WINDOW,timeout=10,check=False)
        except Exception: pass
    origin=""
    if native_manifest.is_file():
        try:
            data=json.loads(native_manifest.read_text(encoding="utf8"))
            for item in data.get("allowed_origins",[]):
                cand=str(item).rstrip("/")
                if re.fullmatch(r"chrome-extension://[a-p]{32}",cand):
                    origin=cand
                    break
        except Exception: pass
    if not origin:
        origin=Handoff.shared_browser_origin() or "chrome-extension://hfkdpflagbeleengbepeocphilpoagdp"
    profile_home.mkdir(parents=True,exist_ok=True)
    (profile_home/"direct-origin.txt").write_text(origin,encoding="utf8")
    ext_id=origin.split("://",1)[1]
    if open_browsers:
        for exe in ("brave.exe","chrome.exe","msedge.exe"):
            try: subprocess.Popen([exe,f"chrome://extensions/?id={ext_id}"],creationflags=subprocess.CREATE_NO_WINDOW)
            except OSError: pass
    connected=False
    app_ver=VERSION
    try:
        req=Request("http://127.0.0.1:49371/status",data=b"1",headers={"Origin":origin,"Host":"127.0.0.1:49371"},method="POST")
        with urlopen(req,timeout=2) as resp:
            if resp.status==200:
                info=json.loads(resp.read().decode("utf8"))
                connected=info.get("protocol")==1
                app_ver=info.get("appVersion",VERSION)
    except Exception:
        pass
    guidance=f"Shared folder ready ({target}). In Extensions, enable Developer mode and click Load unpacked (or Reload) if the toolbar icon does not open."
    return {"ok":True,"origin":origin,"target":str(target),"connected":connected,"appVersion":app_ver,"guidance":guidance}


def completions(seen):
    while True:
        time.sleep(.6)
        with manager.lock:
            fresh=[dict(j) for uid,j in manager.jobs.items() if j["state"]=="Complete" and uid not in seen]
        for job in fresh:
            seen.add(job["id"])
            if manager.showDone:
                try:Popup(job=job)._show()
                except Exception:manager.logging_error="Could not display completion window."


_UPDATE_POPUP_LOCK=threading.Lock()
_ACTIVE_UPDATE_POPUP=None


class UpdatePopup:
    def __init__(self,release):
        self.release=dict(release)
        self._window=None
        self._closed=False

    def info(self):
        import updater
        ver=self.release.get("version","")
        return {"version":ver,"theme":manager.theme,"notesUrl":f"https://github.com/{updater.REPO}/releases/tag/v{ver}"}

    def decide(self,action):
        import updater
        ver=self.release.get("version","")
        rem=updater.UpdateReminder(manager.home/"update-reminder.json")
        if action=="remind":
            rem.snooze(24)
        elif action=="skip":
            rem.skip(ver)
        elif action=="update":
            res=Bridge().dispatch("install_update",ver)
            if isinstance(res,dict) and res.get("error"):
                return res["error"]
        elif action!="close":
            return "Unknown update action."
        self._dismiss()
        try: self._window.destroy()
        except Exception: pass
        return ""

    def _dismiss(self):
        global _ACTIVE_UPDATE_POPUP
        self._closed=True
        with _UPDATE_POPUP_LOCK:
            if _ACTIVE_UPDATE_POPUP is self:
                _ACTIVE_UPDATE_POPUP=None

    def _show(self):
        import webview
        self._window=webview.create_window("Kestrel  ·  Update available",
            html=interface_html("update.html").replace("<body>",f'<body class="{manager.theme}">'),
            js_api=self,width=552,height=270,resizable=True,on_top=True,hidden=TEST)
        self._window.events.closed += self._dismiss
        return self._window


def _show_update_popup(release):
    global _ACTIVE_UPDATE_POPUP
    with _UPDATE_POPUP_LOCK:
        if _ACTIVE_UPDATE_POPUP is not None and not _ACTIVE_UPDATE_POPUP._closed:
            return _ACTIVE_UPDATE_POPUP
        pop=UpdatePopup(release)
        _ACTIVE_UPDATE_POPUP=pop
    return pop._show()


def _auto_update_loop():
    import updater
    time.sleep(5)
    while not manager.exit.is_set():
        try:
            rem=updater.UpdateReminder(manager.home/"update-reminder.json")
            now=time.time()
            if now-rem.data.get("lastCheck",0)>=86400:
                rel=updater.latest()
                rem.record_check(now)
                if rel and rem.should_prompt(rel["version"],now) and getattr(window,"hidden",False) is False:
                    _show_update_popup(rel)
        except Exception:
            pass
        if manager.exit.wait(21600):
            break

class Handoff(BaseHTTPRequestHandler):
    pending={}
    guard=threading.Lock()

    def _reply(self,status,body=b""):
        self.send_response(status)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if body:self.wfile.write(body)

    def log_message(self,*args): pass
    claims={}

    def claim(self,origin,message):
        import hashlib,re
        from transfer import safe_name
        token=message["id"]
        if not re.fullmatch(r"[a-f0-9]{32}",token) or not re.fullmatch(r"chrome-extension://[a-p]{32}",origin):
            raise ValueError()
        uid=hashlib.sha256((origin+token).encode()).hexdigest()[:32]
        with self.guard:
            with manager.lock:
                receipt=manager.home/("receipt-"+uid+".json")
                if receipt.exists() and json.loads(receipt.read_text()).get("state")=="removed":
                    self.claims.pop(uid,None)
                    return self._reply(204)
                if uid in manager.jobs or receipt.exists() or (manager.home/("job-"+uid+".json")).exists():
                    self.claims.pop(uid,None)
                    return self._reply(201,uid.encode())
            for stale,entry in list(self.claims.items()):
                if getattr(entry,"claim_deadline",0)<time.monotonic():
                    entry._dismiss()
                    self.claims.pop(stale,None)
            if uid in self.claims:
                popup=self.claims[uid]
                if popup._decision==204:
                    self.claims.pop(uid,None)
                    return self._reply(204)
                return self._reply(202)
            if self.path=="/ownership":return self._reply(404)
            url=message["url"]
            u=urlsplit(url)
            if u.scheme not in ("http","https") or not u.hostname or u.username is not None or any(ord(c)<32 for c in url):
                raise ValueError()
            hint=safe_name(message["filename"]) if message.get("filename") else ""
            if manager.autoStart:
                try:
                    if manager.capture(origin,url,hint,uid):return self._reply(201,uid.encode())
                except ValueError as exc:
                    if str(exc)=="No adapter":return self._reply(202)
                    raise
            popup=Popup(url,hint=hint)
            popup.handoff=uid
            popup.claim_deadline=time.monotonic()+600
            self.claims[uid]=popup
            try:popup._show()
            except Exception:
                self.claims.pop(uid,None)
                raise
            return self._reply(202)

    @staticmethod
    def shared_browser_origin():
        # Derive the same extension ID the native launcher computes from the fixed shared Browser folder path.
        import hashlib
        try:
            path=str(Path(os.environ["LOCALAPPDATA"])/"Programs"/"Kestrel"/"Browser")
            path=path[0].upper()+path[1:]
            digest=hashlib.sha256(path.encode("utf-16-le")).digest()
            chars="".join(chr(ord("a")+(b>>4))+chr(ord("a")+(b&15)) for b in digest[:16])
            candidate="chrome-extension://"+chars
            import re
            if re.fullmatch(r"chrome-extension://[a-p]{32}",candidate): return candidate
        except Exception: pass
        return ""
    @staticmethod
    def trusted_origins():
        import re
        origins=set()
        if getattr(sys,"frozen",False):
            native=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Kestrel"/"Native"/"com.kestrel.launcher.json"
            try:
                for item in json.loads(native.read_text()).get("allowed_origins",[]):
                    item=item.rstrip("/")
                    if re.fullmatch(r"chrome-extension://[a-p]{32}",item): origins.add(item)
            except (OSError,ValueError): pass
        # Universal extension: in an installed (frozen) build, also trust the ID derived from the
        # fixed shared Browser folder, so automatic capture survives a stale direct-origin.txt.
        # In dev/test (non-frozen) mode, keep the legacy behavior of trusting only explicit pairing.
        if getattr(sys,"frozen",False):
            derived=Handoff.shared_browser_origin()
            if derived: origins.add(derived)
        try:
            item=(manager.home/"direct-origin.txt").read_text().strip()
            if re.fullmatch(r"chrome-extension://[a-p]{32}",item): origins.add(item)
        except (OSError,AttributeError): pass
        return origins

    def do_POST(self):
        try:
            import re
            origin=self.headers.get("Origin","")
            n=int(self.headers.get("Content-Length",0))
            valid=bool(re.fullmatch(r"chrome-extension://[a-p]{32}",origin))
            shortcut=self.path=="/review" and origin=="chrome-extension://shortcut"
            if not ((valid or shortcut) and self.path in ("/review","/capture","/pending","/decision","/status","/ownership","/claim","/update")
                    and self.headers.get("Host")=="127.0.0.1:49371" and 0<n<16384):
                raise ValueError()
            value=self.rfile.read(n).decode()
            if self.path!="/status" and not shortcut:
                trusted=self.trusted_origins()
                if trusted and origin not in trusted: raise ValueError()
            if self.path=="/status":
                if value!="1":raise ValueError()
                from updater import VERSION
                payload={"protocol":1,"minProtocol":1,"maxProtocol":1,"ownership":2,"appVersion":VERSION,"types":["http","https"]}
                try:
                    cached=_update_cache()
                    if cached is not None:
                        payload["latestVersion"]=cached.get("version")
                        payload["updateAvailable"]=bool(cached.get("available"))
                except Exception: pass
                return self._reply(200,json.dumps(payload).encode())
            if self.path=="/update":
                import updater
                rel=updater.latest()
                if rel:
                    _show_update_popup(rel)
                return self._reply(204)
            if self.path in ("/ownership","/claim"):
                return self.claim(origin,json.loads(value))
            with self.guard:
                for key,(deadline,_) in list(self.pending.items()):
                    if deadline < time.monotonic():self.pending.pop(key)
                if self.path=="/decision":
                    key=(origin,value)
                    entry=self.pending.get(key)
                    status=entry[1]._decision if entry else 410
                    if status!=202:self.pending.pop(key,None)
            if self.path=="/decision":return self._reply(status)
            hint=""
            if value.startswith("{"):
                from transfer import safe_name
                message=json.loads(value)
                hint=safe_name(message["filename"])
                value=message["url"]
            u=urlsplit(value)
            if u.scheme not in ("http","https") or not u.hostname or u.username is not None:
                raise ValueError()
            if any(ord(c)<32 for c in value): raise ValueError()
            if self.path!="/review" and manager.autoStart:
                try:
                    if manager.capture(origin,value,hint):return self._reply(201)
                except ValueError as exc:
                    if str(exc)!="No adapter":raise
            popup=Popup(value,hint=hint)
            popup._show()
            if self.path=="/pending":
                import uuid
                token=uuid.uuid4().hex
                with self.guard:self.pending[origin,token]=(time.monotonic()+610,popup)
                return self._reply(202,token.encode())
            self._reply(204)
        except Exception:
            self.send_error(400)


def background():
    global tray, request_quit
    import pystray
    from PIL import Image
    def quit_app(*args):
        window.events.closing -= hide_main
        for w in list(webview.windows):w.destroy()
    request_quit=quit_app
    def hide_main():
        if tray.visible:
            window.hide()
            return False
    def show(*args):
        window.show()
        window.restore()
    tray=pystray.Icon("Kestrel 5",Image.open(ROOT/"mark.ico"),"Kestrel 5.8.6",
                      menu=pystray.Menu(pystray.MenuItem("Open Kestrel",show,default=True),
                                        pystray.MenuItem("Save and quit",quit_app)))
    if not TEST:window.events.closing += hide_main
    threading.Thread(target=tray.run,daemon=True).start()
    if "--startup" in sys.argv:
        for _ in range(30):
            if tray.visible: break
            time.sleep(.1)
        if not tray.visible: window.show()
    if not TEST:
        seen={uid for uid,j in manager.jobs.items() if j["state"]=="Complete"}
        threading.Thread(target=completions,args=(seen,),daemon=True).start()
        if "--startup" not in sys.argv:
            threading.Thread(target=_auto_update_loop,daemon=True).start()
    for fn in (manager.monitor,manager.loop):
        threading.Thread(target=fn,daemon=True).start()
    try:
        server=ThreadingHTTPServer(("127.0.0.1",49371),Handoff)
        threading.Thread(target=server.serve_forever,daemon=True).start()
    except OSError:
        manager.logging_error="Browser handoff port is in use."
    if TEST:
        for dialog in (Popup("https://example.org/test.zip"),Popup(job=dict(result=str(ROOT/"index.html"),host="example.org"))):
            child=dialog._show()
            for _ in range(100):
                time.sleep(.1)
                try:
                    if child.evaluate_js("document.body.dataset.ready==='yes' && document.fonts.status==='loaded' && Array.from(document.fonts).some(f=>f.family.includes('Kestrel Text')&&f.status==='loaded') && document.getElementById('start').innerText") == ("Open" if dialog.job else "Start download"):break
                except Exception:pass
            else:
                child.destroy()
                window.destroy()
                return
            if not dialog.job and not child.evaluate_js("""(()=>{
                render(['Ethernet','Wi-Fi'],{});boxes()[1].click();
                el('mode').value='auto';el('strategy').value='max';
                el('protection').value='strict';el('skipScan').checked=true;let p=plan();return p.protection==='strict' && p.skip_scan && p.names.length===2 && p.mode==='auto' && p.strategy==='max'
                && typeof inspectZip==='function' && typeof modeChanged==='function' && typeof clearPreview==='function' && typeof toggleAll==='function' && window._popupUrl==='https://example.org/test.zip'
                && document.getElementById('start').getBoundingClientRect().bottom<=innerHeight
            })()"""):
                child.destroy()
                window.destroy()
                return
            child.destroy()
        if not window.evaluate_js("(()=>{prefTab(2);let ok=!document.querySelectorAll('.prefpage')[2].hidden && !!document.getElementById('autoStart') && !!document.getElementById('repairCapture');prefTab(0);return ok})()"):
            window.destroy()
            return
        for _ in range(80):
            time.sleep(.25)
            try:
                if window.evaluate_js("document.body.dataset.ready==='yes'"):
                    checks=window.evaluate_js("""(()=>{
                      edit(); $('mode').value='auto'; modeChanged();
                      const wordmark=document.querySelector('.wordmark');
                      const fontsOK=wordmark.alt==='Kestrel' && wordmark.complete && wordmark.naturalWidth===795 && wordmark.naturalHeight===222 && getComputedStyle(document.querySelector('h1')).fontFamily.includes('Kestrel Text') && Array.from(document.fonts).some(f=>f.family.includes('Kestrel Text')&&f.weight==='600'&&f.status==='loaded');
                      $('jobProtection').value='strict';$('skipScan').checked=true;const securityOK=$('jobProtection').value==='strict' && $('skipScan').checked && !!$('protectionMode');
                      const ok=fontsOK && securityOK && $('rescan').type==='button' && $('modal').open && $('passrow').hidden && $('strategy').options.length===6;
                      $('strategy').value='custom';strategyChanged();
                      const cards=card({id:'x',state:'Complete',mode:'file',strategy:'smart',used:{A:123},active:[],names:['A'],stats:{},caps:{},curves:{A:[12,15]},size:123,done:123,total:123,seconds:1});
                      closeDialog();
                      go('Settings');
                      const visible=!$('settings').hidden;profiles();const profileOK=$('profiles').open;$('profiles').close();go('Downloads');
                      edit();$('mode').value='zip';modeChanged();const zipOK=!$('zipOptions').hidden;closeDialog();
                      const orig=state.jobs;state.jobs=[{id:'lanetest',editable:true,names:['A'],stats:{}}];editLanes('lanetest');const laneOK=$('lanes').open&&$('laneRows').querySelector('button').textContent==='Remove';$('lanes').close();state.jobs=orig;if(!laneOK)return false;
                      showFiles({entries:[['A/B/one',10],['A/B/two',20],['A/C',5],['top',7]],size:40,read:2});
                      const zr=$('zipRows'),dirs=zr.querySelectorAll('details'),all=zr.querySelector('.zbar input');
                      if(dirs.length!==2||dirs[0].open||selection().length!==4)return false;
                      dirs[0].querySelector('summary').click();
                      if(!dirs[0].open||dirs[1].open)return false;
                      dirs[1].querySelector('input').click();
                      if(selection().length!==2||!all.indeterminate||!dirs[0].querySelector('input').indeterminate)return false;
                      zr.querySelector('.zbar button').click();
                      zr.querySelector('input[data-file]').click();
                      if(!dirs[1].open||selection().length!==3||!dirs[1].querySelector('input').indeterminate)return false;
                      zr.querySelectorAll('.zbar button')[1].click();
                      if(dirs[0].open||selection().length!==3)return false;
                      all.click();all.click();
                      if(selection().length)return false;
                      clearPreview();
                      askRemove({state:'Paused',label:'Test',removePath:'sample'},true);
                      if($('confirmRemove').textContent!=='Cancel download'||$('deleteFiles').checked)return false;
                      $('cancelRemove').click();
                      askRemove({state:'Complete',label:'Test',removePath:'sample.zip'});
                      const keep=$('removal').open && !$('deleteFiles').checked;
                      $('deleteFiles').click();
                      const del=$('confirmRemove').textContent==='Remove and delete';
                      $('cancelRemove').click();
                      const historyJob={id:'history1',label:'Demo',state:'Complete',mode:'file',used:{},active:[],names:[],stats:{},caps:{},curves:{},size:12,done:12,total:12,seconds:1};
                      state.jobs=[historyJob,{...historyJob,id:'history2',state:'Failed'},{...historyJob,id:'queue1',state:'Queued'}];
                      go('History');$('historyAll').click();
                      if(historySelection.size!==2||$('removeHistory').disabled||!$('history-history1').checked)return false;
                      $('history-history1').click();render();
                      if(historySelection.size!==1||!$('historyAll').indeterminate||$('history-history1').checked||!$('history-history2').checked)return false;
                      state.jobs=orig;go('Downloads');
                      return adapterInfo('LAN',[{names:['LAN'],stats:{LAN:{denied:true}}}]).includes('403') && keep && del && $('sampleTime') && $('cap') && $('startup') && document.querySelector('aside footer #checkUpdate')?.offsetWidth > 0 && profileOK && zipOK && ok && visible && cards.includes('Received') && $('ceiling').value==='32' && document.querySelector('.wordmark').naturalWidth>0 && cards.includes('polyline')
                    })()""")
                    if not checks: raise RuntimeError("Interface check failed")
                    stamp=window.evaluate_js("document.getElementById('sampleTime').textContent")
                    for _ in range(18):
                        time.sleep(.2)
                        if window.evaluate_js("document.getElementById('sampleTime').textContent")!=stamp: break
                    else: raise RuntimeError("Live refresh failed")
                    expected="light" if "--verify-light" in sys.argv else "dark" if "--verify-dark" in sys.argv else manager.theme
                    if manager.theme!=expected or window.evaluate_js("document.body.classList.contains('dark')")!=(expected=="dark"):
                        raise RuntimeError("Restored theme mismatch")
                    if "--toggle" in sys.argv:
                        window.evaluate_js("document.querySelector('#tools button').click()")
                        for _ in range(40):
                            time.sleep(.05)
                            if manager.theme!=expected and window.evaluate_js("document.body.classList.contains('dark')")==(manager.theme=="dark"): break
                        else: raise RuntimeError("Theme switch failed")
                    (HOME/"smoke.txt").write_text(window.evaluate_js("document.body.innerText")+"\nControls, settings and history charts passed.",encoding="utf8")
                    break
            except Exception: pass
        window.destroy()


if __name__=="__main__":
    if "--self-test" in sys.argv:
        import unittest, test_transfer, test_v2, test_advanced, test_new, test_240, test_four, test_defender, test_updater
        HOME.mkdir(exist_ok=True,parents=True)
        with (HOME/"self-test.log").open("w") as output:
            suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in [test_transfer,test_v2,test_advanced,test_new,test_240,test_four,test_defender,test_updater])
            result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)
    import webview
    incoming=""
    if len(sys.argv)==3 and sys.argv[1]=="--shortcut":
        try: incoming=extras.shortcut(sys.argv[2])
        except Exception:
            ctypes.windll.user32.MessageBoxW(None,"Choose a valid HTTP or HTTPS shortcut.","Kestrel",0)
            sys.exit(1)
    mutex=ctypes.windll.kernel32.CreateMutexW(None,False,"Local\\Kestrel560Smoke" if TEST else "Local\\Kestrel_4_0_0")
    if ctypes.windll.kernel32.GetLastError()==183:
        if incoming:
            import http.client
            try:
                conn=http.client.HTTPConnection("127.0.0.1",49371,timeout=2)
                pairing=HOME.parent/"4.0.0"/"direct-origin.txt"
                origin=pairing.read_text().strip() if pairing.is_file() else "chrome-extension://shortcut"
                conn.request("POST","/review",incoming.encode(),{"Origin":origin})
                if conn.getresponse().status==204: sys.exit(0)
            except OSError: pass
        ctypes.windll.user32.MessageBoxW(None,"Kestrel is already running. Check the system tray.","Kestrel",0)
        sys.exit(0)
    manager=Manager(HOME.parent/"4.0.0" if not TEST else HOME/"smoke")
    manager.pending=incoming
    # Universal extension: keep the native launcher pointed at this running build.
    try:
        if getattr(sys,"frozen",False):
            import hashlib,subprocess
            exe=Path(sys.executable)
            h=hashlib.sha256(exe.read_bytes()).hexdigest()
            native=Path(os.environ["LOCALAPPDATA"])/"Programs"/"Kestrel"/"Native"/"KestrelHost.exe"
            if native.is_file():
                reg_path=None; reg_hash=None
                try:
                    import winreg
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\\Kestrel\\Launcher") as k:
                        reg_path=winreg.QueryValueEx(k,"Path")[0]; reg_hash=winreg.QueryValueEx(k,"Hash")[0]
                except Exception: pass
                if reg_path!=str(exe) or reg_hash!=h:
                    subprocess.run([str(native),"--register",str(exe),h],creationflags=0x08000000,timeout=30)
    except Exception: pass
    tray=None
    window=webview.create_window("Kestrel  ·  5.8.6",html=interface_html("index.html").replace("<body>",f'<body class="{manager.theme}">'),
        js_api=Bridge(),width=1160,height=790,min_size=(780,540),background_color="#0b1526" if manager.theme=="dark" else "#eff4f7",hidden=TEST or "--startup" in sys.argv)
    try:
        webview.start(background,icon=str(ROOT/"mark.ico"),gui="edgechromium",private_mode=False,storage_path=str(manager.home/"web"))
    finally:
        if tray: tray.stop()
        manager.shutdown()


