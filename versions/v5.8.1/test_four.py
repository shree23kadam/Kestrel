import tempfile, unittest, threading
from unittest.mock import Mock,patch
from manager import Manager
from transfer import Policy
class Four(unittest.TestCase):
    def test_capture(self):
        from transfer import Link
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            origin="chrome-extension://"+"a"*32
            url="https://example.org/test.zip"
            self.assertFalse(m.capture(origin,url))
            (m.home/"direct-origin.txt").write_text(origin)
            self.assertFalse(m.capture(origin[:-1]+"b",url))
            m.links=[]
            with self.assertRaises(ValueError):m.capture(origin,url)
            m.links=[Link("wired","127.0.0.1",1)]
            m.folder=home
            with self.assertRaises(ValueError):m.capture(origin,"file:///test")
            m.defaults(dict(autoStart=True,showDone=False))
            restored=Manager(home)
            self.assertTrue(restored.autoStart)
            self.assertFalse(restored.showDone)
            self.assertTrue(m.capture(origin,url))
            j,=m.jobs.values()
            self.assertEqual(j["scheduled"],0)
            self.assertEqual((j["names"],j["mode"],j["state"]),(["wired"],"auto","Queued"))

    def test_legacy_file_preference_and_browser_hint(self):
        from transfer import Link
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            m.defaults(dict(output="file",autoStart=True,browserPlan=dict(mode="file",names=["wired"],strategy="smart")))
            self.assertEqual(m.output,"auto")
            self.assertEqual(m.browserPlan["mode"],"auto")
            self.assertFalse(m.autoStart)
            m.links=[Link("wired","127.0.0.1",1)]
            m.folder=home
            origin="chrome-extension://"+"a"*32
            (m.home/"direct-origin.txt").write_text(origin)
            self.assertTrue(m.capture(origin,"https://example.org/download.php","actual.pdf"))
            j,=m.jobs.values()
            self.assertEqual(j["filename_hint"],"actual.pdf")
            self.assertEqual(j["name"],"")
            self.assertEqual(j["label"],"actual.pdf")

    def test_browser_plan(self):
        from transfer import Link
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            origin="chrome-extension://"+"a"*32
            (m.home/"direct-origin.txt").write_text(origin)
            plan=dict(mode="zip",names=["a","b"],strategy="max",priority={"a":2,"b":3})
            m.defaults(dict(autoStart=True,folder=home,browserPlan=plan))
            m=Manager(home)
            m.links=[Link("a","127.0.0.1",1)]
            self.assertFalse(m.capture(origin,"https://example.org/test.zip"))
            self.assertFalse(m.jobs)
            m.links.append(Link("b","127.0.0.2",2))
            self.assertTrue(m.capture(origin,"https://example.org/test.zip"))
            j,=m.jobs.values()
            self.assertEqual(plan,{k:j[k] for k in plan})

    def test_keep_healthy_stream(self):
        from transfer import Link
        a,b=Link("phone","127.0.0.1",1),Link("wired","127.0.0.2",2)
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            stop=threading.Event()
            m.live["x"]=(stop,None,[a,b])
            m.jobs["x"]=dict(names=["phone","wired"],state="Running",stats={"wired":{"denied":True}})
            with patch("transfer.adapters",side_effect=[[a],[a,b],[b],[b]]):
                m.refresh()
                self.assertFalse(stop.is_set())
                m.live["x"]=(stop,None,[a])
                m.refresh()
                self.assertFalse(stop.is_set())
                m.refresh()
                self.assertFalse(stop.is_set())
                m.refresh()
                self.assertTrue(stop.is_set(),m.error)

    def test_removal_choices(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            uid="a"*32
            root=Path(home)
            for state in ("Complete","Saved"):
                p=root/("test.zip" if state=="Complete" else ".kestrel-"+uid)
                if state=="Complete":p.write_bytes(b"test")
                else:
                    p.mkdir()
                    (p/"state.json").write_text("{}")
                j=dict(id=uid,state=state,folder=home,result=str(p),label=p.name)
                m.jobs[uid]=j
                m.action(uid,"remove",{"delete":False})
                self.assertTrue(p.exists())
                m.jobs[uid]=j
                arg=dict(delete=True,target=str(p),state=state)
                with self.assertRaises(ValueError):m.action(uid,"remove",dict(arg,target=home))
                with patch("manager.recycle_output",side_effect=OSError("busy")):
                    with self.assertRaises(OSError):m.action(uid,"remove",arg)
                self.assertIn(uid,m.jobs)
                with patch("manager.recycle_output",side_effect=lambda path:path.rename(root/(state+".trash"))) as recycle:
                    m.action(uid,"remove",arg)
                    recycle.assert_called_once_with(p)
                self.assertNotIn(uid,m.jobs)

    def test_settings(self):
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            m.defaults(dict(limit=3,cap=2.5,folder=home,output="auto"))
            m.defaults(dict(limit=4))
            data=Manager(home)
            self.assertEqual((data.limit,data.ledger.cap,data.output,data.folder),(4,2.5,"auto",home))
            for v in [-1,.01,float("nan"),float("inf")]:
                with self.assertRaises(ValueError): m.defaults(dict(cap=v))
    def test_shared_rate(self):
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            m.defaults(dict(cap=1))
            stop=Mock()
            stop.wait.return_value=False
            with patch("transfer.time.monotonic",return_value=50):
                for i in (1,2):
                    p=Policy()
                    p.attach(m.ledger)
                    p.pace(524288,stop,Mock(name="interface"))
                    stop.wait.assert_called_with(i*.5)

    def test_theme_survives_restart(self):
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            for theme in ("dark","light"):
                m.defaults({"theme":theme})
                m.defaults({"cap":3})
                m=Manager(home)
                self.assertEqual(m.theme,theme)
            with self.assertRaises(ValueError): m.defaults({"theme":"invalid"})
            self.assertEqual(Manager(home).theme,"light")

    def test_rescan(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as home:
            m=Manager(home)
            link=SimpleNamespace(name="Wi-Fi",gateway="",ip="192.0.2.1")
            with patch("transfer.adapters",side_effect=[[],[link],OSError("offline"),[]]):
                self.assertEqual(m.refresh(),{"links":[]})
                self.assertEqual(m.refresh()["links"][0]["name"],"Wi-Fi")
                self.assertEqual(m.refresh(),{"error":"offline"})
                self.assertEqual(m.links,[link])
                self.assertEqual(m.refresh(),{"links":[]})

class SpeedChanges(unittest.TestCase):
    def test_drive_headers(self):
        import transfer as t
        stamp="Wed, 02 Nov 2022 18:09:08 GMT"
        h={"Last-Modified":stamp,"Date":"Wed, 02 Nov 2022 18:10:08 GMT","Content-Range":"bytes 0-3/10"}
        response=Mock()
        response.getheader=h.get
        url="https://drive.usercontent.google.com/download"
        self.assertEqual(t.drive_date(url,response),stamp)
        self.assertIsNone(t.drive_date(url.replace(".com",".com.fake"),response))
        t.validate_range(206,h,0,3,10,"date:"+stamp)
        h["Last-Modified"]=h["Date"]
        self.assertIsNone(t.drive_date(url,response))
        with self.assertRaises(ValueError):t.validate_range(206,h,0,3,10,"date:"+stamp)
        h["ETag"]='W/"42"'
        self.assertIsNone(t.drive_date(url,response))

    def test_name_sources(self):
        import transfer as t
        from email.message import Message
        h=Message()
        h["Content-Disposition"]="attachment; filename=old; filename*=UTF-8''new%20file.pdf"
        self.assertEqual(t.response_name(h),"new file.pdf")
        h.replace_header("Content-Disposition",'attachment; filename="../bad.exe"')
        self.assertEqual(t.response_name(h),"")
        self.assertEqual(t.file_name("data",Policy(),"https://x/get","https://x/a.tar.gz"),"data.tar.gz")

    def test_drive_share(self):
        from transfer import drive_source
        link="https://drive.google.com/file/d/test_123456789/view?usp=sharing"
        self.assertEqual(drive_source(link)[1],"test_123456789")
        self.assertIsNone(drive_source(link.replace("google.com","google.com.bad"))[1])
