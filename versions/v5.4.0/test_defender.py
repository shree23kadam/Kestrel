import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import defender
from manager import Manager
from test_transfer import Handler, ThreadingHTTPServer, archive
from transfer import Link


class Protection(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        server.mode="normal"
        server.data=archive("sample.txt",b"Benign Defender verification")
        server.calls=[]
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.server=server
        self.manager=Manager(self.root/"profile")
        self.addCleanup(self.manager.drain_events)
        self.manager.links=[Link("local","127.0.0.1",1)]

    def submit(self,protection,skip=False,mode="zip",**options):
        self.manager.defaults({"protection":protection})
        job=self.manager.enqueue(dict(url=f"http://127.0.0.1:{self.server.server_port}/sample.zip",
            folder=str(self.root),name="",mode=mode,names=["local"],caps={},sha="",rate=0,
            scheduled=0,skip_scan=skip,**options))
        self.manager.tick(1)
        deadline=time.monotonic()+25
        while job in self.manager.live and time.monotonic()<deadline:
            time.sleep(.05)
        return self.manager.jobs[job]

    def test_direct_zip_without_ranges(self):
        self.server.mode="single"
        self.verify("off",0,mode="zip")

    def verify(self,level,count,skip=False,mode="zip",**options):
        with patch("defender.scan",wraps=defender.scan) as scan:
            job=self.submit(level,skip,mode,**options)
            self.assertEqual(job["state"],"Complete",job["message"])
            self.assertEqual(scan.call_count,count)
            if count==2:
                self.assertEqual(scan.call_args_list[0].args[0].name,"sample.zip")
            self.assertEqual((Path(job["result"])/"sample.txt").read_bytes(),b"Benign Defender verification")
            self.assertFalse(list(self.root.glob(".kestrel-*")))
            self.assertEqual(Manager(self.manager.home).protection,level)

    def test_off(self):
        self.verify("off",0)

    def test_exclusion(self):
        self.verify("strict",0,True)
        self.verify("strict",2)

    def test_standard(self):
        self.verify("standard",1)

    def test_strict_auto(self):
        self.verify("strict",2,mode="auto")

    def test_strict_selection(self):
        self.verify("strict",2,selection=dict(tag='"v1"',size=len(self.server.data),names=["sample.txt"]))

    def test_blocked(self):
        with patch("defender.scan",side_effect=defender.ScanError("Scan failed")):
            job=self.submit("standard")
        self.assertEqual(job["state"],"Failed")
        self.assertFalse((self.root/"sample").exists())
        self.manager.action(job["id"],"skip_scan")
        self.assertTrue(Manager(self.manager.home).jobs[job["id"]]["skip_scan"])

    def test_unavailable(self):
        with patch("defender.executable",return_value=None):
            job=self.submit("strict")
        self.assertEqual(job["state"],"Failed")
        self.assertFalse(list(self.root.rglob("sample.txt")))
