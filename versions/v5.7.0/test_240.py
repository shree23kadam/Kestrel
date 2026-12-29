import unittest,tempfile,threading,json,http.client
from pathlib import Path
from test_transfer import Handler,ThreadingHTTPServer,archive
import transfer as t,extras
from profile240 import Ledger
from native240 import RangeClient
from dashboard240 import serve

class Features(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        self.link=t.Link('test','127.0.0.1',0)
        self.ledger=Ledger(self.dir/'ledger.json')
    def server(self):
        s=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        s.mode="good"
        s.calls=[]
        s.data=archive("large.bin",b"one"*50)
        threading.Thread(target=s.serve_forever,daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        return f'http://127.0.0.1:{s.server_port}/zip',s
    def test_allowances(self):
        a,b=t.Policy(),t.Policy()
        for p in (a,b):p.attach(self.ledger)
        l=self.link
        self.ledger.configure(l.name,dict(dayLimit=1,monthLimit=2))
        a.book(l,1048576)
        with self.assertRaises(t.BudgetError):b.book(l,1)
        a.account(l,1048576,100)
        self.ledger.flush()
        self.assertEqual(Ledger(self.ledger.path).remaining(l.name),1048476)
        self.ledger.row(l.name).update(day="2000-01-01",monthly=2097151)
        self.assertEqual(b.remaining(l),1)
    def test_group(self):
        l=self.link
        self.ledger.configure(l.name,dict(group='router'))
        s=t.Scheduler([l])
        s.observe(l,10000000,.5,.2)
        self.ledger.observe(l,s)
        fresh=t.Scheduler([l])
        self.ledger.seed(l,fresh)
        self.assertEqual(fresh.groups[l],'router')
        self.assertGreater(fresh.width[l],1)
    def test_batch(self):
        self.assertEqual(extras.batch("https://a\nhttps://b\nhttps://a"),"https://a\nhttps://b")
        self.assertFalse(extras.batch("https://a\nsecret"))
    def test_select(self):
        url,s=self.server()
        v=t.preview(url,self.link,self.ledger)
        self.assertEqual(len(v['entries']),2)
        p=t.Policy()
        p.attach(self.ledger)
        p.selection=dict(size=v['size'],tag=v['tag'],names=['more/file.txt'])
        def get():return t.download(url,self.dir,"demo",[self.link],"zip",threading.Event(),lambda *a:None,policy=p)
        out=get()
        self.assertEqual((out/'more/file.txt').read_bytes(),b"hello")
        self.assertFalse((out/'large.bin').exists())
        p.selection["size"]+=1
        with self.assertRaises(ValueError):get()
    def test_native(self):
        import libtorrent as lt
        from curl_cffi import Curl
        self.assertTrue(lt.parse_magnet_uri('magnet:?xt=urn:btih:'+'1'*40))
        self.assertIn(b'nghttp3',Curl().version())
        url,s=self.server()
        c=RangeClient()
        self.addCleanup(c.close)
        for mode in ('h2','h3'):
            data=bytearray()
            c.fetch(url,self.link,mode,0,9,len(s.data),'"v1"',lambda chunk:data.extend(chunk) or len(chunk))
            self.assertEqual(data,s.data[:10])
        with self.assertRaises(ValueError):c.fetch(url,self.link,'h2',0,9,len(s.data),'"v2"',len)
    def test_panel(self):
        class M:
            lock=threading.RLock()
            jobs={}
        server,url=serve(M())
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        for token,status in [('wrong',403),(url.split('#')[1],200)]:
            conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            conn.request('POST','/queue','null',{'Authorization':'Bearer '+token})
            self.assertEqual(conn.getresponse().status,status)
            conn.close()

    def test_offline_torrent(self):
        import libtorrent as lt,hashlib
        from native240 import torrent
        payload=b"test content"*5000
        info={b"name":b"demo.bin",b"length":len(payload),b"piece length":65536,b"pieces":hashlib.sha1(payload).digest()}
        source=self.dir/"test.torrent"
        source.write_bytes(lt.bencode({b"info":info}))
        path=self.dir/".kestrel-local"/"pieces"
        path.mkdir(parents=True)
        (path/"demo.bin").write_bytes(payload)
        p=t.Policy(local="local")
        p.attach(self.ledger)
        stop=threading.Event()
        timer=threading.Timer(12,stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        result=torrent(str(source),self.dir,"verified",self.link,stop,t.PauseControl([self.link]),lambda *a:None,p,offline=True)
        self.assertEqual((result/"demo.bin").read_bytes(),payload)

    def test_selected_torrent_files(self):
        import libtorrent as lt,hashlib
        from native240 import torrent,torrent_preview
        first=b'a'*65536
        second=b'b'*65536
        info={b"name":b"bundle",b"files":[{b"length":len(first),b"path":[b"first.bin"]},
            {b"length":len(second),b"path":[b"second.bin"]}],b"piece length":65536,
            b"pieces":hashlib.sha1(first).digest()+hashlib.sha1(second).digest()}
        source=self.dir/"selection.torrent"
        source.write_bytes(lt.bencode({b"info":info}))
        preview=torrent_preview(str(source),[self.link],self.ledger)
        self.assertEqual(len(preview["files"]),2)
        stage=self.dir/".kestrel-selection"/"pieces"/"bundle"
        stage.mkdir(parents=True)
        (stage/"first.bin").write_bytes(first)
        (stage/"second.bin").write_bytes(second)
        policy=t.Policy(local="selection")
        policy.attach(self.ledger)
        policy.torrent_files=dict(files=[0],hash=preview["hash"])
        stop=threading.Event()
        timer=threading.Timer(12,stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        result=torrent(str(source),self.dir,"selected",self.link,stop,t.PauseControl([self.link]),lambda *a:None,policy,offline=True)
        self.assertEqual((result/"bundle"/"first.bin").read_bytes(),first)
        self.assertFalse((result/"bundle"/"second.bin").exists())

    def test_gateway_cache(self):
        from unittest.mock import patch
        links=[t.Link('wifi','10.0.0.2',1,'10.0.0.1'),t.Link('lan','10.0.0.3',2,'10.0.0.1')]
        raw=b"Interface: 10.0.0.2 --- 0x1\r\n  10.0.0.1  00-aa-bb-cc-dd-ee  dynamic\r\nInterface: 10.0.0.3 --- 0x2\r\n  10.0.0.1  00-aa-bb-cc-dd-ff  dynamic\r\n"
        with patch('subprocess.check_output',return_value=raw):self.ledger.routers(links)
        self.assertNotEqual(self.ledger.routes['wifi'],self.ledger.routes['lan'])
        with patch('subprocess.check_output',side_effect=OSError()):self.ledger.routers(links)
        self.assertEqual(self.ledger.routes,{})

    def test_pacing(self):
        import time
        a=t.Policy()
        a.attach(self.ledger)
        self.ledger.configure(self.link.name,dict(speed=1))
        then=time.monotonic()
        a.pace(131072,threading.Event(),self.link)
        self.assertGreaterEqual(time.monotonic()-then,.11)

class PlannerTests(unittest.TestCase):
    def test_packaged_planner(self):
        import sys
        if getattr(sys,'frozen',False):self.assertIsNotNone(t.NATIVE)
        self.assertEqual(t.batch_size(16,64,4),16)
        self.assertEqual(t.batch_size(16,9,4),3)
        self.assertEqual(t.batch_size(16,1,4),1)

    def test_native_matches_portable(self):
        from unittest.mock import patch
        links=[t.Link(str(i),'127.0.0.1',0,'router') for i in range(3)]
        def simulate():
            s=t.Scheduler(links)
            history=[]
            for i in range(40):
                for j,l in enumerate(links):
                    s.observe(l,t.UNIT,(j+1)*(.001 if i<16 else 2),.08)
                s.balance(lambda l:True)
                history.append((dict(s.width),dict(s.count)))
            return history
        result=simulate()
        self.assertEqual(result[15][0][links[0]],16)
        with patch.object(t,'NATIVE',None):self.assertEqual(simulate(),result)

    def test_contiguous_refills(self):
        with tempfile.TemporaryDirectory() as tmp,ThreadingHTTPServer(('127.0.0.1',0),Handler) as s:
            s.mode='good'
            s.calls=[]
            s.data=bytes(range(256))*262144+b'end'
            threading.Thread(target=s.serve_forever,daemon=True).start()
            try:
                path=t.download(f'http://127.0.0.1:{s.server_port}/test',tmp,'test',[t.Link('L','127.0.0.1',0)],False,threading.Event(),lambda *a:None,policy=t.Policy(local='test'))
                self.assertEqual(path.read_bytes(),s.data)
                ranges=sorted(tuple(map(int,q[6:].split('-'))) for l,q in s.calls)
                cursor=0
                for start,end in ranges:
                    self.assertEqual(start,cursor)
                    cursor=end+1
                self.assertEqual(cursor,len(s.data))
                self.assertLess(len(ranges),100)
            finally:s.shutdown()

@unittest.skipUnless(t.NATIVE,'Windows x64')
class NativePipeline(unittest.TestCase):
    setUp=Features.setUp
    server=Features.server
    def test_async_resume(self):
        url,s=self.server()
        s.data=bytes(range(256))*40000+b'fin'
        stop=threading.Event()
        def run(cb):
            return t.download(url,self.dir,'result',[self.link],False,stop,cb,policy=t.Policy(local='resume'))
        def interrupt(k,*a):
            if k=='progress':stop.set()
        with self.assertRaises(t.Cancelled):run(interrupt)
        self.assertFalse((self.dir/'result').exists())
        stop.clear()
        events=[]
        path=run(lambda *args:events.append(args))
        self.assertIn(('restored',t.UNIT),events)
        self.assertEqual(path.read_bytes(),s.data)

    def test_short_write_never_published(self):
        from unittest.mock import patch
        url,s=self.server()
        s.data=b'x'*(9*1024**2)
        real=t.NATIVE.finish
        def short(h,r,n):return real(h,r,n+1)
        with patch.object(t.NATIVE,'finish',short):
            with self.assertRaises(OSError):
                t.download(url,self.dir,'bad',[self.link],False,threading.Event(),lambda *a:None,policy=t.Policy(local='short'))
        self.assertFalse((self.dir/'bad').exists())
        self.assertEqual(json.loads((self.dir/'.kestrel-short'/'state.json').read_text())['offset'],0)

    def test_native_socket_partial(self):
        import socket
        a,b=socket.socketpair()
        with a,b:
            a.sendall(b"abc")
            buf=bytearray(65536)
            with t.BulkSocket(fileno=b.detach()) as reader:
                reader.settimeout(1)
                self.assertEqual(reader.recv_into(buf),3)
                self.assertEqual(buf[:3],b"abc")
