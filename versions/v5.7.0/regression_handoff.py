import desktop, tempfile,threading,http.client,json,updater
from pathlib import Path
from unittest.mock import patch,Mock
from transfer import Link
from manager import Manager
def post(path,body,origin='chrome-extension://'+'a'*32):
 c=http.client.HTTPConnection('127.0.0.1',s.server_port,timeout=4)
 c.request('POST','/'+path,body,{'Origin':origin,'Host':'127.0.0.1:49371'})
 r=c.getresponse()
 result=r.status,r.read().decode()
 c.close()
 return result
with tempfile.TemporaryDirectory() as tmp, desktop.ThreadingHTTPServer(('127.0.0.1',0),desktop.Handoff) as s:
 m=desktop.manager=Manager(Path(tmp)/'profile')
 m.links=[Link('local','127.0.0.1',1)]
 m.autoStart=False
 threading.Thread(target=s.serve_forever,daemon=True).start()
 status,body=post('status','1')
 assert status==200 and json.loads(body)['appVersion']==updater.VERSION
 assert post('status','2')[0]==400
 assert post('status','1','https://example.org')[0]==400
 print('extension status',status,json.loads(body))
 def show(self):
  self._window=Mock()
  windows.append(self)
 windows=[]
 plan=dict(names=['local'],mode='auto',strategy='smart',priority={})
 with patch.object(desktop.Popup,'_show',show):
  for action in ['close','cancel','later','start']:
   status,key=post('pending','https://example.org/'+action+'.zip')
   assert status==202 and key
   assert post('decision',key,'chrome-extension://'+'c'*32)[0]==410
   assert post('decision',key)[0]==202
   pop=windows[-1]
   if action=='close':pop._dismiss()
   else:
    assert pop.finish(action,'',tmp,plan,False) is None
    pop._dismiss()
   code=post('decision',key)[0]
   print(action,code,len(m.jobs))
   assert code==(201 if action in ('start','later') else 204)
   assert post('decision',key)[0]==410
  assert len(m.jobs)==2
  saved=next(uid for uid,j in m.jobs.items() if j["state"]=="Saved")
  for host in ("other.example","example.org"):
   status,key=post("pending","https://"+host+"/renewed.zip")
   assert status==202
   pop=windows[-1]
   assert bool(pop.info()["renewals"])==(host=="example.org")
   error=pop.finish("renew","","",{"renew":saved},False)
   if host=="example.org":
    assert not error and post("decision",key)[0]==201
    assert m.jobs[saved]["label"]=="renewed.zip" and m.jobs[saved]["state"]=="Saved"
   else:
    assert error
    pop._dismiss()
  assert len(m.jobs)==2
  job=dict(url="https://example.org/start.bin",name="",folder=tmp,names=["local"],mode="file",caps={},rate=1000,until=1234567890,scheduled=0,later=True,sha="0"*64,mirror="https://cdn.example/backup.bin")
  for override in (dict(sha=""),dict(mirror="http://cdn.example/a"),dict(skip_scan=True)):
   try:m.enqueue(job|override)
   except ValueError:pass
   else:raise AssertionError("Invalid mirror accepted")
  uid=m.enqueue(job)
  assert m.jobs[uid]["until"]==job["until"]
  assert "cdn.example" not in str(m.jobs[uid])
  with patch("os.startfile"):
   m.action(uid,"private_report")
  report=(m.home/(uid+"-private.json")).read_text("utf8")
  assert all(value not in report for value in ("example","start.bin","backup.bin","local",tmp))
  print("Renewal, mirror validation, private report passed")
  assert post('pending','bad')[0]==400
 with patch.object(desktop.Popup,"_show",show):
  origin="chrome-extension://"+"a"*32
  claim=json.dumps(dict(id="b"*32,url="https://example.org/owned.zip",filename="owned.zip"))
  assert post("ownership",json.dumps(dict(id="b"*32)),origin)[0]==404
  assert post("claim",claim,origin)[0]==202
  popup=windows[-1]
  popup.finish("later","",tmp,dict(names=["local"],mode="auto",strategy="smart",priority={"local":2}),False)
  status,uid=post("ownership",json.dumps(dict(id="b"*32)),origin)
  assert status==201 and uid in m.jobs
  count=len(m.jobs)
  assert post("claim",claim,origin)==(201,uid)
  assert len(m.jobs)==count
  desktop.Handoff.claims.clear()
  assert post("ownership",json.dumps(dict(id="b"*32)),origin)==(201,uid)
  saved_job=m.jobs.pop(uid)
  assert post("ownership",json.dumps(dict(id="b"*32)),origin)==(201,uid)
  receipt=m.home/("receipt-"+uid+".json")
  receipt.unlink()
  assert post("ownership",json.dumps(dict(id="b"*32)),origin)==(201,uid)
  receipt.write_text(json.dumps(dict(id=uid)))
  m.jobs[uid]=saved_job
  m.action(uid,"remove")
  assert json.loads(receipt.read_text())["state"]=="removed"
  assert not (m.home/("job-"+uid+".json")).exists()
  desktop.Handoff.claims.clear()
  assert post("ownership",json.dumps(dict(id="b"*32)),origin)[0]==204
  assert post("claim",claim,origin)[0]==204
  assert uid not in m.jobs
  (m.home/"direct-origin.txt").write_text(origin)
  for endpoint,payload in [("review","https://example.org/a"),("pending","https://example.org/a"),("capture","https://example.org/a"),("claim",claim),("ownership",json.dumps(dict(id="b"*32)))]:
   assert post(endpoint,payload,"chrome-extension://"+"c"*32)[0]==400
  assert post("status","1","chrome-extension://"+"c"*32)[0]==200
  # A stale direct-origin pairing must not block the registered browser extension.
  trusted="chrome-extension://"+"d"*32
  with patch.object(desktop.Handoff,"trusted_origins",return_value={origin,trusted}):
   assert post("review","https://example.org/a",trusted)[0]==204
   assert post("ownership",json.dumps(dict(id="b"*32)),trusted)[0]==404
   assert post("review","https://example.org/a","chrome-extension://"+"c"*32)[0]==400
  # Adapters still scanning at startup must keep the handoff pending, not return 400.
  m.autoStart=True
  saved_links=m.links
  m.links=[]
  try:
   fresh=json.dumps(dict(id="e"*32,url="https://example.org/startup.zip",filename="startup.zip"))
   assert post("claim",fresh,origin)[0]==202
   assert post("review","https://example.org/a",origin)[0] in (201,204)
   assert post("capture","https://example.org/a",origin)[0] in (201,204)
  finally:
   m.links=saved_links
   m.autoStart=False
  desktop.Handoff.claims.clear()
  print("Durable ownership, repeated claims and receipt recovery passed")
 m.drain_events()
 s.shutdown()

