import ctypes
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from manager import Manager
import extras
from transfer import atomic

ROOT=Path(__file__).resolve().parent
HOME=Path(os.environ["LOCALAPPDATA"])/"Kestrel"/"4.0.9"
TEST="--smoke" in sys.argv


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

class Bridge:
    def dispatch(self,action,payload=None):
        try:
            if action=="reviewed":
                manager.reviewing=False
                return True
            if action=="startup": return {"enabled":startup(payload)}
            if action=="defaults": return manager.defaults(payload)
            if action=="scan": return manager.refresh()
            if action=="snapshot": return manager.snapshot()
            if action=="preview":
                from transfer import preview
                link=next((l for l in manager.links if l.name==payload[1]),None)
                if not link:raise ValueError("Choose an available connection.")
                return preview(payload[0],link,manager.ledger)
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
                urls=payload["url"].splitlines()
                if not 1<=len(urls)<=100 or (len(urls)>1 and not extras.batch(payload["url"])):raise ValueError("Check the URLs. Queue at most 100 links.")
                for url in dict.fromkeys(urls): manager.enqueue(dict(payload,url=url.strip()))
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
                target=Path(sys.executable).parent/"Browser" if getattr(sys,"frozen",False) else ROOT/"Browser"
                if not (target/"manifest.json").is_file(): target=HOME/"Browser"
                if not target.exists(): shutil.copytree(ROOT/"Browser",target)
                os.startfile(str(target))
            return True
        except Exception as e:
            return {"error":str(e)}


class Handoff(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        try:
            origin=self.headers.get("Origin","")
            n=int(self.headers.get("Content-Length",0))
            if not (origin.startswith("chrome-extension://") and self.path in ("/review","/capture")
                    and self.headers.get("Host")=="127.0.0.1:49371" and 0<n<16384):
                raise ValueError()
            value=self.rfile.read(n).decode()
            u=urlsplit(value)
            if u.scheme not in ("http","https") or not u.hostname or u.username is not None:
                raise ValueError()
            if any(ord(c)<32 for c in value): raise ValueError()
            with manager.lock:
                direct=self.path=="/capture" and manager.capture(origin,value)
                if not direct and (manager.pending or manager.reviewing):
                    return self.send_error(409)
                if not direct:
                    manager.pending=value
                    manager.reviewing=True
            self.send_response(201 if direct else 204)
            self.end_headers()
            try:
                window.show()
                window.restore()
            except Exception:
                pass
        except Exception:
            self.send_error(400)


def background():
    global tray
    import pystray
    from PIL import Image
    def show(*args):
        window.show()
        window.restore()
    tray=pystray.Icon("Kestrel 4",Image.open(ROOT/"mark.ico"),"Kestrel 4.0.9",
                      menu=pystray.Menu(pystray.MenuItem("Open Kestrel",show,default=True),
                                        pystray.MenuItem("Save and quit",lambda:window.destroy())))
    threading.Thread(target=tray.run,daemon=True).start()
    if "--startup" in sys.argv:
        for _ in range(30):
            if tray.visible: break
            time.sleep(.1)
        if not tray.visible: window.show()
    for fn in (manager.monitor,manager.loop):
        threading.Thread(target=fn,daemon=True).start()
    try:
        server=ThreadingHTTPServer(("127.0.0.1",49371),Handoff)
        threading.Thread(target=server.serve_forever,daemon=True).start()
    except OSError:
        manager.logging_error="Browser handoff port is in use."
    if TEST:
        for _ in range(80):
            time.sleep(.25)
            try:
                if window.evaluate_js("document.body.dataset.ready==='yes'"):
                    checks=window.evaluate_js("""(()=>{
                      edit(); $('mode').value='auto'; modeChanged();
                      const ok=$('rescan').type==='button' && $('modal').open && !$('passrow').hidden && $('strategy').options.length===6;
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
                      return adapterInfo('LAN',[{names:['LAN'],stats:{LAN:{denied:true}}}]).includes('403') && keep && del && $('sampleTime') && $('cap') && $('startup') && profileOK && zipOK && ok && visible && cards.includes('Unique this attempt') && cards.includes('polyline')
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
        import unittest, test_transfer, test_v2, test_advanced, test_new, test_240, test_four
        HOME.mkdir(exist_ok=True,parents=True)
        with (HOME/"self-test.log").open("w") as output:
            suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromModule(m) for m in [test_transfer,test_v2,test_advanced,test_new,test_240,test_four])
            result=unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
        sys.exit(0 if result.wasSuccessful() else 1)
    import webview
    incoming=""
    if len(sys.argv)==3 and sys.argv[1]=="--shortcut":
        try: incoming=extras.shortcut(sys.argv[2])
        except Exception:
            ctypes.windll.user32.MessageBoxW(None,"Choose a valid HTTP or HTTPS shortcut.","Kestrel",0)
            sys.exit(1)
    mutex=ctypes.windll.kernel32.CreateMutexW(None,False,"Local\\Kestrel409Smoke" if TEST else "Local\\Kestrel_4_0_0")
    if ctypes.windll.kernel32.GetLastError()==183:
        if incoming:
            import http.client
            try:
                conn=http.client.HTTPConnection("127.0.0.1",49371,timeout=2)
                conn.request("POST","/review",incoming.encode(),{"Origin":"chrome-extension://shortcut"})
                if conn.getresponse().status==204: sys.exit(0)
            except OSError: pass
        ctypes.windll.user32.MessageBoxW(None,"Kestrel is already running. Check the system tray.","Kestrel",0)
        sys.exit(0)
    manager=Manager(HOME.parent/"4.0.0" if not TEST else HOME/"smoke")
    manager.pending=incoming
    tray=None
    window=webview.create_window("Kestrel  ·  4.0.9",html=(ROOT/"index.html").read_text(encoding="utf8").replace("<body>",f'<body class="{manager.theme}">'),
        js_api=Bridge(),width=1160,height=790,min_size=(780,540),background_color="#0c101c" if manager.theme=="dark" else "#F5F7FC",hidden=TEST or "--startup" in sys.argv)
    try:
        webview.start(background,icon=str(ROOT/"mark.ico"),gui="edgechromium",private_mode=False,storage_path=str(manager.home/"web"))
    finally:
        if tray: tray.stop()
        manager.shutdown()


