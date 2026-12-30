import io
import json
import tarfile
import tempfile
import time
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import transfer as t
from test_transfer import Handler,archive
from manager import Manager


class Scheduling(unittest.TestCase):
    def setUp(self):
        self.w=t.Link("Wi-Fi","127.0.0.1",0,"A")
        self.e=t.Link("Ethernet","127.0.0.2",0,"A")
        self.u=t.Link("Tether","127.0.0.3",0,"B")
        self.s=t.Scheduler([self.w,self.e,self.u])

    def test_shared_pool(self):
        for _ in range(9):
            for l,elapsed in [(self.w,.8),(self.e,.2),(self.u,.08)]:
                self.s.observe(l,t.UNIT,elapsed,.05)
        self.s.balance(lambda l:True)
        self.assertEqual(self.s.count,{self.w:1,self.e:3,self.u:4})
        self.s.balance(lambda l:l!=self.e)
        self.assertEqual(self.s.count[self.w],4)
        self.s.balance(lambda l:True)
        self.assertEqual(self.s.count[self.w],1)

    def test_recovery_after_slowdown(self):
        for _ in range(12): self.s.observe(self.u,t.UNIT,.04,.02)
        self.assertEqual(self.s.width[self.u],16)
        self.assertGreaterEqual(self.s.timeout(self.u),1.25)
        self.s.observe(self.u,t.UNIT,4,.5)
        self.assertEqual(self.s.width[self.u],16)
        for _ in range(30): self.s.observe(self.u,t.UNIT,3,.8)
        self.assertEqual(self.s.width[self.u],1)
        self.assertEqual(self.s.timeout(self.u),5)

    def test_unknown_gateways(self):
        links=[t.Link(str(i),"127.0.0.1",0) for i in range(3)]
        s=t.Scheduler(links)
        for l in links:
            for _ in range(10): s.observe(l,t.UNIT,.2,.1)
        s.balance(lambda l:True)
        self.assertTrue(all(s.count[l]==4 for l in links))


class Recovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        threading.Thread(target=cls.server.serve_forever,daemon=True).start()
        cls.url=f"http://127.0.0.1:{cls.server.server_port}/test"
        cls.links=[t.Link("A","127.0.0.1",1),t.Link("B","127.0.0.2",0)]
        cls.payload=b"abcd"*3000000

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dest=Path(work.name)
        self.server.data=self.payload
        self.server.mode="normal"
        self.server.calls=[]
        self.stop=threading.Event()
        self.events=[]

    def run_job(self,mode=False,interrupted=False,policy=None):
        def on(kind,*args):
            self.events.append((kind,*args))
            if interrupted and kind=="progress" and args[0]>0:
                self.stop.set()
        self.stop.clear()
        return t.download(self.url,self.dest,"result",self.links,mode,self.stop,on,
                          policy=policy or t.Policy(local="test"))

    def test_resume(self):
        with self.assertRaises(t.Cancelled): self.run_job(interrupted=True)
        self.events.clear()
        self.assertEqual(self.run_job().read_bytes(),self.payload)
        self.assertEqual(next(e[1] for e in self.events if e[0]=="restored"),t.UNIT)

    def test_bad_checkpoint(self):
        with self.assertRaises(t.Cancelled): self.run_job(interrupted=True)
        (self.dest/".kestrel-test"/"output").write_bytes(b"z"*t.UNIT)
        self.assertEqual(self.run_job().read_bytes(),self.payload)

    def test_changed_source(self):
        with self.assertRaises(t.Cancelled): self.run_job(interrupted=True)
        self.server.data+=b"x"
        with self.assertRaisesRegex(ValueError,"Source changed"):self.run_job()

    def test_zip_resume(self):
        self.server.data=archive("first",b"completed",0)
        with self.assertRaises(t.Cancelled): self.run_job("zip",True)
        self.events=[]
        self.assertEqual((self.run_job("zip")/"more/file.txt").read_bytes(),b"hello")
        self.assertNotIn(("entry","first"),self.events)

    def test_zip_numbered(self):
        self.server.data=archive("first",b"new",0)
        old=self.dest/"Acer.1.0"
        old.mkdir()
        (old/"first").write_bytes(b"original")
        (self.dest/"Acer.1.0 (1)").write_bytes(b"unrelated")
        result=t.download(self.url,self.dest,old.name,self.links,"zip",self.stop,lambda *args:None)
        self.assertEqual(result.name,"Acer.1.0 (2)")
        self.assertEqual((result/"first").read_bytes(),b"new")
        self.assertEqual((old/"first").read_bytes(),b"original")
        self.assertEqual((self.dest/"Acer.1.0 (1)").read_bytes(),b"unrelated")

    def test_publish_race(self):
        from concurrent.futures import ThreadPoolExecutor
        barrier=threading.Barrier(4)
        def finish(i):
            stage=self.dest/str(i)
            stage.write_text(str(i))
            barrier.wait(timeout=5)
            return t.publish(stage,self.dest/"a.b.zip",False)
        with ThreadPoolExecutor(4) as workers:
            results=list(workers.map(finish,range(4)))
        self.assertEqual({p.name for p in results},{"a.b.zip","a.b (1).zip","a.b (2).zip","a.b (3).zip"})
        self.assertEqual([p.read_text() for p in results],list("0123"))

    def test_resume_collision(self):
        with self.assertRaises(t.Cancelled): self.run_job(interrupted=True)
        (self.dest/"result").write_text("keep")
        result=self.run_job()
        self.assertEqual(result.name,"result (1)")
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertIn(("restored",t.UNIT),self.events)
        self.assertEqual((self.dest/"result").read_text(),"keep")

    def test_tar(self):
        for i,mode in enumerate(["w:gz","w:xz","w:bz2","w"]):
            stream=io.BytesIO()
            with tarfile.open(mode=mode,fileobj=stream) as tar:
                info=tarfile.TarInfo("folder/name")
                info.size=4
                tar.addfile(info,io.BytesIO(b"data"))
            self.server.data=stream.getvalue()
            result=self.run_job("tar")
            self.assertEqual((result/"folder/name").read_bytes(),b"data")
            result.rename(self.dest/str(i))

    def test_limit(self):
        policy=t.Policy({"A":t.UNIT,"B":t.UNIT})
        with self.assertRaises(t.BudgetError): self.run_job(policy=policy)
        self.assertLessEqual(sum(policy.used.values()),2*t.UNIT)

    def test_one_budget(self):
        policy=t.Policy({"A":t.UNIT})
        self.assertEqual(self.run_job(policy=policy).read_bytes(),self.payload)
        self.assertLessEqual(policy.used.get("A",0),t.UNIT)

    def test_throttle(self):
        self.server.data=b"a"*t.UNIT
        start=time.monotonic()
        self.run_job(policy=t.Policy(rate=t.UNIT*2))
        self.assertGreaterEqual(time.monotonic()-start,.48)

    def add(self,m,name):
        return m.enqueue(dict(url=self.url+"?secret=private",name=name,mode="file",sha="",names=["A","B"],
                              folder=str(self.dest),caps={},rate=0,scheduled=time.time()+600))

    def wait_for_jobs(self,manager):
        deadline=time.monotonic()+120
        while manager.live and time.monotonic()<deadline:
            time.sleep(.05)
        if manager.live:
            manager.shutdown()
            self.fail("Local transfer did not finish in 120s")
        for job in manager.jobs.values():
            self.assertEqual(job["state"],"Complete",job["message"])

    def test_live_connections(self):
        self.exercise_connections("file")

    def test_live_zip_connections(self):
        self.server.data=archive("live",self.payload,0)
        self.exercise_connections("zip")

    def exercise_connections(self,mode):
        m=Manager(self.dest/"state")
        m.links=self.links
        uid=self.add(m,"live.bin")
        j=m.jobs[uid]
        j.update(mode=mode,names=["A"],rate=3*1048576)
        m.action(uid,"resume")
        m.tick(1)
        for _ in range(300):
            if j["done"]:break
            time.sleep(.02)
        self.assertGreater(j["done"],0)
        with self.assertRaises(ValueError):m.action(uid,"detach","A")
        self.server.mode="denyB"
        with self.assertRaises(t.AccessDenied):m.action(uid,"attach","B")
        self.server.mode="untaggedB"
        with self.assertRaises(ValueError):m.action(uid,"attach","B")
        self.server.mode="normal"
        m.action(uid,"attach","B")
        m.action(uid,"detach","A")
        self.wait_for_jobs(m)
        self.assertEqual(j["attempts"],1)
        self.assertGreater(j["used"]["B"],10)
        result=Path(j["result"])
        self.assertEqual((result/"live" if mode=="zip" else result).read_bytes(),self.payload)

    def test_cancel_download(self):
        m=Manager(self.dest/"state")
        m.links=self.links
        for state in ("Queued","Running","Paused"):
            uid=self.add(m,state)
            target=self.dest/(".kestrel-"+uid)
            with m.lock:
                if state!="Queued":
                    m.action(uid,"resume")
                    m.tick(1)
                    if state=="Paused": m.action(uid,"pause")
                with self.assertRaises(ValueError):
                    m.action(uid,"cancel",dict(state=state,target=str(self.dest),delete=True))
                m.action(uid,"cancel",dict(state=state,target=str(target),delete=False))
            self.wait_for_jobs(m)
            self.assertNotIn(uid,m.jobs)
            self.assertFalse((m.home/("job-"+uid+".json")).exists())

    def test_queue(self):
        m=Manager(self.dest/"state")
        m.links=self.links
        ids=[self.add(m,n) for n in ["one","two"]]
        m.tick(1)
        self.assertFalse(m.live)
        self.assertNotIn("secret",m.snapshot())
        for i in ids: m.action(i,"resume")
        m.tick(1)
        self.wait_for_jobs(m)
        self.assertFalse(m.live)
        for i in ids:
            self.assertEqual(m.jobs[i]["state"],"Complete")
            self.assertNotIn("secret",(m.home/(i+"-report.json")).read_text())
        self.assertEqual(len(Manager(m.home).jobs),2)

    def test_reopen(self):
        m=Manager(self.dest/"state")
        m.links=self.links
        uid=self.add(m,"reopen")
        m.jobs[uid]["rate"]=t.UNIT
        m.action(uid,"resume")
        m.tick(1)
        time.sleep(.3)
        m.shutdown()
        new=Manager(m.home)
        self.assertEqual(new.jobs[uid]["state"],"Saved")
        new.links=self.links
        new.action(uid,"limits",dict(names=["A"],caps={},rate=0))
        new.action(uid,"resume")
        new.tick(1)
        self.wait_for_jobs(new)
        self.assertEqual((self.dest/"reopen").read_bytes(),self.payload)

