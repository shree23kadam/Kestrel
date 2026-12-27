from test_defender import *
import hashlib,io,tarfile,zipfile,json
cases=[]
def tar():
 b=io.BytesIO()
 with tarfile.open(fileobj=b,mode='w') as z:
  t=tarfile.TarInfo('sample.txt');t.size=3;z.addfile(t,io.BytesIO(b'abc'))
 return b.getvalue()
z=archive('sample.txt',b'abc')
for level in ['off','standard','strict']:
 for mode,filename,data,label,opts in [
 ('auto','sample.zip',z,'auto-zip',{}),('zip','sample.zip',z,'selected',dict(selection=dict(tag='"v1"',size=len(z),names=['sample.txt']))),
 ('tar','sample.tar',tar(),'tar',{}),('auto','sample.tar',tar(),'auto-tar',{}),
 ('file','blank.txt',b'','zero',{}),('auto','readme.txt',b'abc','txt',{}),
 ('auto','download.php',b'abc','hint',dict(filename_hint='test.pdf')),
 ('auto','sample.zip',z,'sha-upper',dict(sha=hashlib.sha256(z).hexdigest().upper())),
 ('auto','sample.zip',z,'sha-wrong',dict(sha='0'*64)),
 ('zip','sample.zip',z[:len(z)//2],'truncated',{}),
 ('zip','sample.zip',archive('café/日本語.txt',b'abc'),'unicode',{}),
 ('auto','sample.zip',z,'duplicate',{}),('auto','report.v2.pdf',b'abc','multi-dot',{}),
 ('auto','sample.zip',z,'single',{}),('auto','sample.zip',z,'no-tag',{}),
 ('advanced','sample.zip',z,'advanced',{})]:
  t=Protection();t.setUp()
  try:
   t.server.data=data;t.server.mode={'single':'single','no-tag':'untagged'}.get(label,'normal')
   if label=='duplicate': (t.root/'sample').mkdir(); (t.root/'sample'/'keep').write_bytes(b'ok')
   p=dict(url=f'http://127.0.0.1:{t.server.server_port}/'+filename,folder=str(t.root),name='',mode=mode,names=['local'],caps={},sha='',rate=0,scheduled=0,protection=level)
   p.update(opts)
   with patch('defender.scan',wraps=defender.scan) as scan:
    uid=t.manager.enqueue(p);t.manager.tick(1);end=time.time()+15
    while uid in t.manager.live and time.time()<end:time.sleep(.04)
    j=t.manager.jobs[uid];r=Path(j['result']) if j.get('result') else None
    out=sorted(str(f.relative_to(r)) for f in r.rglob('*') if f.is_file()) if r and r.is_dir() else (r.read_bytes()==data if r else j['message'].replace(str(t.root),'TEMP')[:110])
    if label=='duplicate':assert (t.root/'sample'/'keep').read_bytes()==b'ok'
    print(level,label,j['state'],scan.call_count,r.name if r else '-',out,flush=True)
  except Exception as e: print(level,label,'ERROR',str(e),flush=True)
  finally:t.doCleanups()
