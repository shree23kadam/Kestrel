import json,secrets,threading,webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
panel=None
PAGE=b"""<!doctype html><meta charset=utf-8><meta name=referrer content=no-referrer><title>TwinPort Live</title>
<style>body{font:16px system-ui;background:#101626;color:#ebefff;max-width:800px;margin:7vh auto;padding:24px}div{background:#19223a;margin:12px 0;border-radius:16px;padding:20px;overflow-wrap:anywhere}button{background:#bdcdff;border:0;border-radius:8px;padding:10px 15px;margin:10px;cursor:pointer}progress{display:block;width:100%;margin-top:12px}</style>
<h1>TwinPort Live</h1><button id=copy>Copy private tunnel link</button><small>Private session &middot; Live queue</small><main></main>
<script>
const full=location.href,token=location.hash.slice(1);document.getElementById('copy').onclick=()=>navigator.clipboard.writeText(full);history.replaceState(null,'','/')
async function send(cmd){let r=await fetch('/queue',{method:'POST',headers:{Authorization:'Bearer '+token},body:JSON.stringify(cmd)});if(!r.ok)throw Error();return r.json()}
async function draw(){const main=document.querySelector('main')
try{const jobs=await send(null);main.replaceChildren();if(!jobs.length)main.textContent='No current transfers'
for(const j of jobs){let d=document.createElement('div');d.textContent=j.label+' / '+j.state+' / '+(j.done/1048576).toFixed(1)+' MiB'
let p=document.createElement('progress');p.max=j.total||1;if(j.total)p.value=j.done;d.append(p)
let b=document.createElement('button');b.textContent=j.state==='Running'?'Pause':'Resume';b.onclick=async()=>{b.disabled=true;await send([j.id,j.state]);draw()};d.append(b);main.append(d)}}
catch{main.textContent='Session unavailable. Reopen from TwinPort.'}}
draw();setInterval(draw,2000)</script>"""
def serve(manager):
    key=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def answer(self,mime,data):
            self.send_response(200)
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.send_header('Content-Type',mime)
            self.end_headers()
            self.wfile.write(data)
        def do_GET(self):
            if self.path!='/':return self.send_error(404)
            self.answer('text/html',PAGE)
        def do_POST(self):
            try:
                n=int(self.headers['Content-Length'])
                if not 0<n<512:raise ValueError()
                raw=self.rfile.read(n)
                if self.path!='/queue' or not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+key):return self.send_error(403)
                cmd=json.loads(raw)
                with manager.lock:
                    if cmd:
                        uid,expected=cmd
                        if manager.jobs[uid]['state']!=expected:raise ValueError()
                        manager.action(uid,{'Running':'pause','Paused':'pause','Saved':'resume'}[expected])
                    rows=[{k:j[k] for k in ('id','state','label','total','done')} for j in manager.jobs.values() if j['state'] in ('Running','Paused','Saved')]
                self.answer('application/json',json.dumps(rows).encode())
            except Exception:self.send_error(400)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    return server,f"http://127.0.0.1:{server.server_port}/#{key}"
def open_panel(manager):
    global panel
    if not panel:panel=serve(manager)
    webbrowser.open(panel[1])
