import base64,hashlib,json,tempfile,threading,time,unittest
from unittest.mock import patch
from pathlib import Path
from test_transfer import Handler,ThreadingHTTPServer,archive
import transfer as t,extras
from manager import Manager, event_writer

SAMPLE="UEsDBDMAAQBjADMAjl0AAAAAJQAAAAkAAAAIAAsAbm90ZS50eHQBmQcAAgBBRQMAAGG5BaQO6zNmKsCi789aaotLnfpbMj3M0IBfPtsRwlsgOuy+4b5QSwECPwAzAAEAYwAzAI5dAAAAACUAAAAJAAAACAAvAAAAAAAAACAAAAAAAAAAbm90ZS50eHQKACAAAAAAAAEAGABrToovMIvdAQAAAAAAAAAAAAAAAAAAAAABmQcAAgBBRQMAAFBLBQYAAAAAAQABAGUAAABWAAAAAAA="
class Updates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=cls.s.serve_forever,daemon=True).start()
        cls.url=f"http://127.0.0.1:{cls.s.server_port}/example.zip"
        cls.links=[t.Link("A","127.0.0.1",1),t.Link("B","127.0.0.2",0)]

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.s.calls=[]
        self.s.mode="normal"
        self.s.data=b"t"*t.UNIT
        self.p=t.Policy(local="test")
        self.ctl=t.PauseControl(self.links)
        self.stop=threading.Event()
        timer=threading.Timer(8,self.stop.set)
        timer.start()
        self.addCleanup(timer.cancel)
        self.events=[]
        self.m=Manager(self.root/"profile")
        # Start the log worker before tests mock Thread.start for transfers.
        event_writer.submit(lambda: None).result()
        self.addCleanup(self.m.drain_events)
        self.m.links=self.links
        self.m.limit=1

    def fetch(self,mode=False,url=None,cb=None):
        return t.download(url or self.url,self.root,"result",self.links,mode,self.stop,
                          cb or (lambda *args:self.events.append(args)),"",self.ctl,self.p)

    def queue(self,**kwargs):
        d=dict(url=self.url,folder=str(self.root),name="",mode="file",names=["A","B"],caps={},sha="",rate=0,scheduled=0)
        return self.m.enqueue(dict(d,**kwargs))

    def test_pause_headers(self):
        observed=[]
        def report(k,*a):
            if k=="http":
                self.ctl.toggle()
                def resume():
                    observed.append(sum(self.p.used.values()))
                    self.ctl.toggle()
                threading.Timer(.3,resume).start()
        self.assertEqual(self.fetch(cb=report).read_bytes(),self.s.data)
        self.assertEqual(observed,[1])

    def test_paused_probe(self):
        self.ctl.toggle(self.links[0])
        self.s.mode="single"
        self.assertEqual(self.fetch().read_bytes(),self.s.data)
        self.assertEqual(set(ip for ip,q in self.s.calls),{"127.0.0.2"})

    def test_split_exact(self):
        self.p.caps={"A":300000,"B":t.UNIT-300000}
        self.assertEqual(self.fetch().read_bytes(),self.s.data)
        self.assertEqual(self.p.caps,self.p.used)
        self.assertEqual((self.p.probes,self.p.unique,self.p.duplicates),(1,t.UNIT,0))

    def test_short_by_one(self):
        self.p.caps={"A":300000,"B":t.UNIT-300001}
        with self.assertRaises(t.BudgetError):self.fetch()
        self.assertFalse((self.root/"result").exists())

    def test_one_byte(self):
        self.s.data=b"x"
        self.p.caps={"A":1,"B":1}
        self.assertEqual(self.fetch().read_bytes(),b"x")
        self.assertEqual(len(self.s.calls),1)

    def test_auto_zip(self):
        self.s.data=archive("inside",b"ok")
        self.assertEqual((self.fetch("auto")/"inside").read_bytes(),b"ok")

    def test_strict_untagged(self):
        self.s.mode="untagged"
        self.p.strict=True
        with self.assertRaisesRegex(ValueError,"ETag"):self.fetch()
        self.assertFalse((self.root/"result").exists())

    def test_modes(self):
        for mode in ("smart","max","stable","saver","custom","failover"):
            self.p=t.Policy()
            self.p.mode=mode
            self.p.caps={"A":1000} if mode=="saver" else {}
            self.s.data=b"a"*2000000
            self.assertEqual(self.fetch().read_bytes(),self.s.data)
            if mode=="saver": self.assertNotIn("A",self.p.used)
            if mode=="failover": self.assertNotIn("B",self.p.used)

    def test_interval_union(self):
        l=self.links[0]
        for start,size in [(10,20),(0,5),(2,40),(10,1)]:
            self.p.book(l,size)
            self.p.account(l,size,size,start)
        self.assertEqual((self.p.unique,self.p.duplicates),(42,24))

    def test_repair_refresh(self):
        self.s.data=b"1234"*1000000
        completed=0
        def report(k,*a):
            nonlocal completed
            if k=="progress":
                completed+=a[0]
                if completed>=2621440:self.stop.set()
            self.events.append(k)
        with self.assertRaises(t.Cancelled): self.fetch(cb=report)
        self.stop.clear()
        self.events.clear()
        with (self.root/".kestrel-test"/"output").open("r+b") as f:
            f.seek(1600000)
            f.write(b"xxx")
        self.assertEqual(self.fetch(url=self.url+"?new").read_bytes(),self.s.data)
        self.assertIn(("repair",1048576),self.events)

    def test_refresh_different_resource(self):
        def report(k,*a):
            if k=="progress":self.stop.set()
        with self.assertRaises(t.Cancelled):self.fetch(cb=report)
        self.stop.clear()
        with self.assertRaisesRegex(ValueError,"Source changed"):self.fetch(url=self.url+"2")

    def test_slots(self):
        for action,arg in (("pause",None),("link","A")):
            m=self.m=Manager(self.root/action)
            m.limit=1
            m.links=self.links[:1]
            a,b=self.queue(),self.queue()
            with patch("manager.threading.Thread.start"):
                m.tick(1)
                m.action(a,action,arg)
                m.tick(1)
                m.action(a,action,arg)
                self.assertTrue(m.live[a][1].paused())
                m.action(b,"pause")
                m.tick(1)
                self.assertFalse(m.live[a][1].paused())

    def test_save_error(self):
        a,b=self.queue(),self.queue()
        with patch("manager.threading.Thread.start"),patch.object(self.m,"save",side_effect=[OSError("full"),None,None,None]):
            self.m.tick(1)
        self.assertEqual(set(self.m.live),{b})
        self.assertEqual(self.m.jobs[a]["state"],"Failed")

    def test_refresh_adapter(self):
        a=self.queue()
        with patch("manager.threading.Thread.start"),patch("transfer.adapters",return_value=self.links[:1]):
            self.m.tick(1)
            self.m.action(a,"link","B")
            self.m.refresh()
            self.assertFalse(self.m.live[a][0].is_set())
            self.m.refresh()
            self.assertTrue(self.m.live[a][0].is_set())
            self.assertEqual(self.m.jobs[a]["held"],["B"])

    def test_secret(self):
        a=self.queue(mode="auto")
        self.m.action(a,"replace",dict(url=self.url+"?token=secret",password="Testing123"))
        self.m.summary(self.m.jobs[a])
        for file in self.m.home.glob("*"):
            self.assertNotIn(b"Testing123",file.read_bytes())
            self.assertNotIn(b"token=secret",file.read_bytes())

    def test_encrypted(self):
        self.s.data=base64.b64decode(SAMPLE)
        a=self.queue(mode="auto",password="Testing123")
        self.m.tick(1)
        while a in self.m.live and not self.stop.wait(.05):pass
        job=self.m.jobs[a]
        self.assertEqual(job["state"],"Complete",job["message"])
        self.assertEqual((Path(job["result"])/"note.txt").read_bytes(),b"test data")

    def test_auto_plain_digest(self):
        uid=self.queue(mode="auto",name="plain.bin",sha=hashlib.sha256(self.s.data).hexdigest())
        self.m.tick(1)
        while uid in self.m.live and not self.stop.wait(.05): pass
        self.assertEqual((self.root/"plain.bin").read_bytes(),self.s.data)

    def test_auto_no_ranges(self):
        self.s.mode="single"
        self.s.data=archive("inside",b"ok")
        uid=self.queue(mode="auto")
        self.m.tick(1)
        while uid in self.m.live and not self.stop.wait(.05): pass
        self.assertEqual((Path(self.m.jobs[uid]["result"])/"inside").read_bytes(),b"ok")

    def test_power_cancel(self):
        uid=self.queue()
        extras.arm(self.m,True)
        self.queue()
        self.assertIsNone(self.m.power)

    def test_remove_selected_history_keeps_files(self):
        complete,failed,queued=[self.queue(name=name) for name in ('one.bin','two.bin','three.bin')]
        output=self.root/'one.bin'
        output.write_bytes(b'completed file')
        self.m.jobs[complete].update(state='Complete',result=str(output))
        self.m.jobs[failed].update(state='Failed')
        for uid in (complete,failed):self.m.save(self.m.jobs[uid])
        with self.assertRaises(ValueError):self.m.remove_history([complete,queued])
        self.assertEqual(set(self.m.jobs),{complete,failed,queued})
        with self.assertRaises(ValueError):self.m.remove_history([complete,'missing'])
        result=self.m.remove_history([complete,failed,complete])
        self.assertEqual(result,{'removed':[complete,failed],'failed':[]})
        self.assertEqual(set(self.m.jobs),{queued})
        self.assertEqual(output.read_bytes(),b'completed file')
        self.assertFalse((self.m.home/f'job-{complete}.json').exists())
        self.assertFalse((self.m.home/f'job-{failed}.json').exists())
        self.assertTrue((self.m.home/f'job-{queued}.json').exists())

    def test_reassign_at_headers(self):
        def report(k,*a):
            if k=="http" and not self.events:
                self.events.append(a[0])
                self.ctl.toggle(a[0])
        self.assertEqual(self.fetch(cb=report).read_bytes(),self.s.data)
        self.assertLessEqual(self.p.used.get(self.events[0].name,0),1)

    def test_stalled_owner(self):
        self.s.data=b"z"*t.UNIT
        first=threading.Event()
        def wait_one(k,*a):
            if k=="http" and not first.is_set():
                first.set()
                time.sleep(2.6)
            self.events.append(k)
        self.assertEqual(self.fetch(cb=wait_one).read_bytes(),self.s.data)
        self.assertIn("rescue",self.events)
        self.assertEqual(self.p.duplicates,0)

    def test_wrong_password_retry(self):
        self.s.data=base64.b64decode(SAMPLE)
        uid=self.queue(mode="advanced",password="wrong-pass")
        self.m.tick(1)
        while uid in self.m.live and not self.stop.wait(.05): pass
        self.assertEqual(self.m.jobs[uid]["state"],"Failed")
        before=len(self.s.calls)
        self.m.action(uid,"replace",dict(url="",password="Testing123"))
        self.m.action(uid,"resume")
        self.m.tick(1)
        while uid in self.m.live and not self.stop.wait(.05): pass
        self.assertEqual(self.m.jobs[uid]["state"],"Complete",self.m.jobs[uid]["message"])
        self.assertEqual(before,len(self.s.calls))

    def test_power_mock(self):
        a=self.queue()
        with patch("extras.subprocess.run") as call:
            extras.arm(self.m,True)
            self.m.jobs[a]["state"]="Complete"
            extras.check_power(self.m)
            call.assert_not_called()
            self.m.deadline=time.monotonic()-2
            extras.check_power(self.m)
            call.assert_called_once()
            self.assertIsNone(self.m.power)

    def test_shortcut(self):
        p=self.root/"a.url"
        p.write_text("[InternetShortcut]\nURL="+self.url+"?v=20%20")
        self.assertEqual(extras.shortcut(p),self.url+"?v=20%20")
        self.assertFalse(extras.valid("file:///example"))
