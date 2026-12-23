import desktop, tempfile,threading,http.client,json,updater
from pathlib import Path
from unittest.mock import patch,Mock
from transfer import Link
from manager import Manager
def post(path,body,origin='chrome-extension://test'):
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
 assert status==200 and json.loads(body)=={'protocol':1,'appVersion':updater.VERSION}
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
   assert post('decision',key,'chrome-extension://other')[0]==410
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
  assert post('pending','bad')[0]==400
 m.drain_events()
 s.shutdown()
