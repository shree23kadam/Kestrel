import hashlib
import io
import os
import socket
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from transfer import Link, PauseControl, download, Cancelled, BLOCK


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        data = server.data
        query = self.headers.get("Range")
        server.calls.append((self.client_address[0], query))
        if server.mode=="compat":
            if not self.headers.get("User-Agent","").startswith("Kestrel/"):
                self.send_error(402)
                return
            body,mime,coding=server.compat
            partial=query and server.partial
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Encoding",coding)
            if partial:
                self.send_header("Content-Range","bytes 0-0/999")
                body=body[:1]
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if server.mode=="throttleOnce" and query and query!="bytes=0-0":
            with server.throttle_lock:
                reject=not server.throttled
                server.throttled=True
            if reject:
                self.send_response(503)
                self.send_header("Retry-After","1")
                self.send_header("Content-Length","0")
                self.end_headers()
                return
        if server.mode=="throttleProbe":
            self.send_response(503)
            self.send_header("Retry-After","15")
            self.send_header("Content-Length","0")
            self.end_headers()
            return
        if server.mode in ("routed","routedDenied","routedMismatch"):
            adapter=self.client_address[0]
            suffix="A" if adapter=="127.0.0.1" else "B"
            if self.path=="/file":
                if suffix=="B" and server.mode=="routedDenied":
                    self.send_error(403)
                    return
                self.send_response(302)
                self.send_header("Location","/token"+suffix)
                self.send_header("Content-Length","0")
                self.end_headers()
                return
            if self.path!="/token"+suffix:
                self.send_error(403)
                return
        if server.mode=="rejectAll" or (server.mode=="rejectProbe" and query):
            self.send_response(406)
            self.send_header("Content-Length","0")
            self.end_headers()
            return
        if ((server.mode=="denyB" and self.client_address[0]=="127.0.0.2")
            or (server.mode=="denyA" and self.client_address[0]=="127.0.0.1")
            or (server.mode=="denyRanges" and query!="bytes=0-0")):
            self.send_error(403)
            return
        if query and server.mode != "single":
            a, b = map(int, query[6:].split("-"))
            # Simulate a slow middle range so loopback cannot finish before
            # the extraction thread gets scheduled. Leave ZIP metadata free.
            if server.mode == "slowMiddle" and a <= len(data)//2 <= b:
                server.first_output.wait(5)
            self.send_response(206)
            if server.mode == "bad" and b:
                a += 1
            self.send_header("Content-Range", f"bytes {a}-{b}/{len(data)}")
            data = data[a:b+1]
            if server.mode not in ("untagged","dated") and not (server.mode=="untaggedB" and self.client_address[0]=="127.0.0.2"):
                tag = "other" if (b and server.mode == "change") or (server.mode=="routedMismatch" and self.client_address[0]=="127.0.0.2") else "v1"
                self.send_header("ETag", f'"{tag}"')
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        if server.mode in ("named","rejectProbe"):
            self.send_header("Content-Disposition","attachment; filename*=UTF-8''Project%20v2.1.zip")
        if server.mode=="dynamic":
            self.send_header("Content-Type","application/pdf")
        if server.mode=="html":
            self.send_header("Content-Type","text/html")
        if server.mode=="dated":
            self.send_header("Last-Modified","Sun, 01 Jan 2023 00:00:00 GMT")
            self.send_header("Content-Disposition",'attachment; filename="dated.zip"')
        self.end_headers()
        try:
            self.wfile.write(data)
        except OSError:
            pass


def archive(name, data, method=zipfile.ZIP_DEFLATED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=method) as z:
        z.writestr(name, data)
        z.writestr("more/file.txt", b"hello")
    return buf.getvalue()


class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/file"
        cls.payload = os.urandom(6 * BLOCK + 79)
        cls.links = [Link("A", "127.0.0.1", 1 if os.name == "nt" else 0),
                     Link("B", "127.0.0.2", 0)]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dest = Path(tmp.name)
        self.server.calls = []
        self.server.data = self.payload
        self.server.mode = "normal"
        self.stop = threading.Event()
        self.events = []

    def fetch(self, extract=False, expected=""):
        return download(self.url, self.dest, "result", self.links, extract,
                        self.stop, lambda *e: self.events.append(e), expected)

    def test_rescue_does_not_prepend_concurrent_partial_range(self):
        from transfer import Remote, UNIT
        self.links=self.links[:1]
        self.server.data=self.payload[:UNIT-23]
        original=Remote.claim
        def competing_partial(remote,*args):
            claim=original(remote,*args)
            if claim:
                batch,n,prefix=claim
                # A slower copy yielded its validated prefix after this claim.
                with remote.cv:
                    remote.prefix[batch[0][1]]=self.server.data[:8192]
            return claim
        with patch.object(Remote,"claim",competing_partial):
            result=self.fetch()
        self.assertEqual(hashlib.sha256(result.read_bytes()).digest(),hashlib.sha256(self.server.data).digest())

    def test_idle_adapter_can_rescue_trickling_tail(self):
        from transfer import Remote, Policy, UNIT, Future
        import time
        fast,slow=self.links
        p=Policy()
        p.predictive=True
        r=Remote(self.url,64*UNIT,None,self.links,self.stop,lambda *args:None,PauseControl(self.links),p)
        self.addCleanup(r.close)
        with r.cv:
            f=Future()
            r.scheduler.speed.update({fast:10*UNIT,slow:UNIT})
            r.count[fast]=1
            r.inflight[f]=(slow,time.monotonic()-3)
            r.progress[f]=(time.monotonic(),UNIT)
            p.caps[fast.name]=UNIT
            r.rescue(63,f)
            self.assertFalse(r.pending)
            p.caps.clear()
            r.rescue(63,f)
            self.assertEqual(list(r.pending),[(63,f,0)])
            self.assertEqual(r.tail_retries,1)
            r.pending.clear()
            r.inflight.clear()

    def test_origin_sharing_lifecycle(self):
        from transfer import Remote, Policy, UNIT
        def create(url):
            r=Remote(url,UNIT,None,self.links,self.stop,lambda *args:None,PauseControl(self.links),Policy())
            self.addCleanup(r.close)
            return r
        first=create(self.url)
        second=create(self.url+"?second")
        other=create("http://localhost/other")
        self.assertIs(first.origin_jobs,second.origin_jobs)
        self.assertIsNot(first.origin_jobs,other.origin_jobs)
        self.assertEqual(len(first.origin_jobs),2)
        second.close()
        self.assertEqual(len(first.origin_jobs),1)
        first.close()
        self.assertEqual(len(first.origin_jobs),0)

    def test_compact_seed_boundaries(self):
        from transfer import UNIT
        self.links=self.links[:1]
        for size in (UNIT+1, UNIT+UNIT//2, 2*UNIT):
            with self.subTest(size=size):
                self.server.calls.clear()
                self.server.data=self.payload[:size]
                from transfer import Policy
                policy=Policy()
                policy.predictive=True
                result=download(self.url,self.dest,"result",self.links,False,self.stop,lambda *args:None,policy=policy)
                self.assertEqual(result.read_bytes(),self.server.data)
                self.assertEqual(len(self.server.calls),2)
                result.unlink()

    def test_route_forecast_and_lane_replay(self):
        from transfer import route_saving
        from throughput import Feedback
        self.assertEqual(route_saving(10,100,50,.2),0)
        self.assertAlmostEqual(route_saving(1000,100,100,0),5)
        default=Feedback(object(),32,4)
        for i,n in enumerate([0,10,20,31,42]):
            default.update(n*1048576,i)
        self.assertEqual(default.lanes,16)
        f=Feedback(object(),32,4)
        f.gentle=True
        for i,n in enumerate([0,10,20,31,42,53,64]):
            f.update(n*1048576,i)
            if i==4:self.assertEqual(f.lanes,10)
        self.assertEqual(f.lanes,8)
        f.failed('h2')
        self.assertEqual(f.lanes,4)

    def test_ipv6_range_download_and_ipv4_fallback(self):
        class IPv6Server(ThreadingHTTPServer):
            address_family=socket.AF_INET6
        try:
            server=IPv6Server(("::1",0),Handler)
        except OSError as exc:
            self.skipTest(str(exc))
        server.mode="normal"
        server.calls=[]
        server.data=self.payload
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        link=Link("dual","127.0.0.1",0,ipv6="::1",ipv6_index=1 if os.name=="nt" else 0)
        for url,name in ((f"http://[::1]:{server.server_port}/file","ipv6"),(self.url,"ipv4")):
            result=download(url,self.dest,name,[link],False,self.stop,lambda *e:None)
            self.assertEqual(result.read_bytes(),self.payload)
        self.assertTrue(any(ip=="::1" for ip,_ in server.calls))
        self.assertTrue(any(ip=="127.0.0.1" for ip,_ in self.server.calls))

    def test_auto_transport_403_retries_http1(self):
        import transfer as tr
        self.server.data=self.payload+self.payload
        original_connect=tr.connect
        policy=tr.Policy()
        policy.protocol="auto"
        with patch("transfer.connect",side_effect=lambda url,link:original_connect(url.replace("https://","http://",1),link)), \
             patch("throughput.Feedback.choose",return_value="h2"), \
             patch("native240.RangeClient.fetch",side_effect=tr.AccessDenied()) as refused:
            result=download(self.url.replace("http://","https://",1),self.dest,"compatible",self.links,False,
                            self.stop,lambda *e:self.events.append(e),policy=policy)
        self.assertGreater(refused.call_count,0)
        self.assertEqual(result.read_bytes(),self.server.data)
        self.assertFalse(any(e[0]=="denied" for e in self.events))
        self.assertEqual({ip for ip,q in self.server.calls if q and q!="bytes=0-0"},{"127.0.0.1","127.0.0.2"})

    def test_ipv6_route_after_ipv4_denial(self):
        class IPv6Server(ThreadingHTTPServer):
            address_family=socket.AF_INET6
        try:
            server=IPv6Server(("::1",self.server.server_port),Handler)
        except OSError as exc:
            self.skipTest(str(exc))
        server.mode="normal"
        server.calls=[]
        server.data=self.payload
        self.server.mode="denyA"
        threading.Thread(target=server.serve_forever,daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        link=Link("dual","127.0.0.1",0,ipv6="::1",ipv6_index=1 if os.name=="nt" else 0)
        result=download(f"http://localhost:{server.server_port}/file",self.dest,"accepted",[link],False,
                        self.stop,lambda *e:self.events.append(e))
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertEqual(self.server.calls,[("127.0.0.1","bytes=0-0")])
        self.assertTrue(any(q and q!="bytes=0-0" for _,q in server.calls))
        self.assertFalse(any(e[0]=="denied" for e in self.events))

    def test_server_throttle_reduces_lanes_and_keeps_both_links(self):
        self.server.mode="throttleOnce"
        self.server.throttle_lock=threading.Lock()
        self.server.throttled=False
        result=self.fetch()
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertTrue(self.server.throttled)
        self.assertTrue(any(e[0]=="retry" and "503" in e[2] for e in self.events))
        self.assertEqual({ip for ip,q in self.server.calls if q and q!="bytes=0-0"},{"127.0.0.1","127.0.0.2"})

    def test_probe_respects_server_retry_after(self):
        import transfer as tr
        self.server.mode="throttleProbe"
        with self.assertRaises(tr.Throttled) as error:
            self.fetch()
        self.assertEqual(error.exception.delay,15)
        self.assertEqual(len(self.server.calls),1)

    def test_each_adapter_resolves_its_own_redirect(self):
        self.server.mode="routed"
        result=self.fetch()
        self.assertEqual(result.read_bytes(),self.payload)
        received={ip for ip,query in self.server.calls if query and query!="bytes=0-0"}
        self.assertEqual(received,{"127.0.0.1","127.0.0.2"})
        self.assertFalse(any(e[0]=="denied" for e in self.events))

    def test_redirect_denied_uses_authorized_adapter(self):
        self.server.mode="routedDenied"
        result=self.fetch()
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertTrue(any(e[0]=="denied" and e[1]==self.links[1] for e in self.events))

    def test_redirect_validator_mismatch(self):
        self.server.mode="routedMismatch"
        with self.assertRaisesRegex(ValueError,"different file versions"):
            self.fetch()

    def test_file_extension_and_override(self):
        import transfer as tr
        self.server.mode="named"
        for base,want in [("","Project v2.1.zip"),("project","project.zip"),("copy.bin","copy.bin")]:
            result=tr.download(self.url,self.dest,base,self.links,False,self.stop,lambda *args:None)
            self.assertEqual(result.name,want)
            self.assertEqual(result.read_bytes(),self.server.data)

    def test_dynamic_endpoint_range_fallback(self):
        import transfer as tr
        url=self.url.rsplit("/",1)[0]+"/download.php"
        self.server.mode="rejectProbe"
        policy=tr.Policy()
        policy.filename_hint="download.php"
        result=tr.download(url,self.dest,"",self.links,False,self.stop,lambda *args:None,policy=policy)
        self.assertEqual(result.name,"Project v2.1.zip")
        self.assertEqual(result.read_bytes(),self.server.data)
        self.server.mode="dynamic"
        result=tr.download(url,self.dest,"",self.links,False,self.stop,lambda *args:None)
        self.assertEqual(result.name,"Download.pdf")
        self.assertEqual(result.read_bytes(),self.server.data)
        self.server.mode="rejectAll"
        with self.assertRaisesRegex(ValueError,"HTTP 406.*without ranges"):
            tr.download(url,self.dest,"",self.links,False,self.stop,lambda *args:None)
        self.server.mode="html"
        with self.assertRaisesRegex(ValueError,"web page"):
            tr.download(url,self.dest,"",self.links,False,self.stop,lambda *args:None)

    def test_drive_adaptive_stream_and_fallback(self):
        import transfer as tr
        self.server.mode="dated"
        self.server.data=archive("large.bin", self.payload*2, zipfile.ZIP_STORED)
        self.assertGreater(len(self.server.data),16*1024**2)
        for floor, delivery in [(0,"Single stream (adaptive)"),(float("inf"),"Parallel ranges (adaptive)")]:
            reports=[]
            self.server.calls=[]
            policy=tr.Policy(local="drive"+str(floor))
            policy.mode="max"
            policy.protocol="standard"
            with patch.object(tr,"drive_date",return_value="Sun, 01 Jan 2023 00:00:00 GMT"),patch.object(tr,"DRIVE_STREAM_FLOOR",floor):
                result=tr.download(self.url,self.dest,"",self.links,False,self.stop,
                                   lambda *args:reports.append(args),policy=policy)
            self.assertEqual(result.read_bytes(),self.server.data)
            self.assertIn(("delivery",delivery),reports)
            self.assertEqual(sum(r[1] for r in reports if r[0]=="progress"),len(self.server.data))
            self.assertEqual(policy.unique,len(self.server.data))
            self.assertNotIn("checkpoint_ms",{r[0] for r in reports})
            self.assertEqual(sum(q is None for _,q in self.server.calls),1)
            if floor==0:
                self.assertEqual(len(self.server.calls),2)
            else:
                self.assertTrue(any(q and q!="bytes=0-0" for _,q in self.server.calls))

    def test_offset_writer_and_ceiling(self):
        import transfer as tr
        self.server.data=self.payload*7
        self.assertGreater(len(self.server.data),64*1024**2)
        p=tr.Policy(local="offset")
        p.mode="max"
        p.ceiling=2
        p.offset_writes=True
        seen=[]
        result=tr.download(self.url,self.dest,"direct.bin",self.links,False,self.stop,
                           lambda *a:seen.append(getattr(p,"live_requests",0)),policy=p)
        self.assertLessEqual(max(seen),2)
        self.assertEqual(result.read_bytes(),self.server.data)

    def test_large_file_lanes(self):
        import transfer as tr
        self.server.data=self.payload*11
        expected=hashlib.sha256(self.server.data).hexdigest()
        events=[]
        result=tr.download(self.url,self.dest,"large.bin",self.links[:1],False,
                           self.stop,lambda *event:events.append(event),expected)
        self.assertIn(8,[e[2] for e in events if e[0]=="tuning"])
        with result.open("rb") as source:
            self.assertEqual(hashlib.file_digest(source,"sha256").hexdigest(),expected)

    def test_core_pipeline(self):
        import core_pools as cp
        import transfer as tr
        masks=cp.pools()
        if masks:
            self.assertFalse(masks[0]&masks[1])
            for i in (0,1):
                with cp.assigned(i):
                    change=cp.c.windll.kernel32.SetThreadAffinityMask
                    self.assertEqual(change(-2,masks[i]),masks[i])
        data=os.urandom(9*1024**2+13)
        self.server.data=archive("large.bin",data)
        p=tr.Policy()
        p.mode="max"
        out=tr.download(self.url,self.dest,"speed",self.links,"zip",self.stop,lambda *a:None,policy=p)
        self.assertEqual((out/"large.bin").read_bytes(),data)
        self.assertEqual((out/"more/file.txt").read_bytes(),b"hello")

    def test_selected_parallel(self):
        import transfer as tr
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("chosen.bin",self.payload)
            z.writestr("skip.bin",self.payload)
        self.server.data=buf.getvalue()
        p=tr.Policy()
        p.mode="saver"
        p.selection=dict(size=len(self.server.data),tag='"v1"',names=["chosen.bin"])
        out=tr.download(self.url,self.dest,"parallel",self.links,"zip",self.stop,lambda *a:None,policy=p)
        self.assertEqual((out/"chosen.bin").read_bytes(),self.payload)
        self.assertFalse((out/"skip.bin").exists())
        offsets=[(ip,int(q.split("=")[1].split("-")[0])) for ip,q in self.server.calls if q!="bytes=0-0"]
        self.assertEqual(len({ip for ip,x in offsets if x<len(self.payload)}),2)
        self.assertFalse(any(len(self.payload)+tr.UNIT<x<len(self.server.data)-2*tr.UNIT for _,x in offsets))

    def test_denied_range_zip(self):
        self.server.mode="denyB"
        self.server.data=archive("test.bin",self.payload,zipfile.ZIP_STORED)
        result=self.fetch("zip")
        self.assertEqual((result/"test.bin").read_bytes(),self.payload)
        self.assertTrue(any(e[0]=="denied" for e in self.events))

    def test_denied_probe(self):
        self.server.mode="denyA"
        result=self.fetch(expected=hashlib.sha256(self.payload).hexdigest())
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertEqual(sum(ip=="127.0.0.1" for ip,q in self.server.calls),1)

    def test_all_denied(self):
        self.server.mode="denyRanges"
        with self.assertRaisesRegex(ValueError,"403"): self.fetch()

    def test_archive_output_names(self):
        self.server.data=archive("sample.txt",b"test")
        def get(name=""):
            result=download(self.url+"/Example.zip",self.dest,name,self.links,True,self.stop,lambda *a:None)
            self.assertEqual((result/"sample.txt").read_bytes(),b"test")
            return result.name
        self.assertEqual(get(),"Example")
        self.server.mode="named"
        self.assertEqual(get(),"Project v2.1")
        self.assertEqual(get(),"Project v2.1 (1)")
        self.assertEqual(get("Custom"),"Custom")

    def test_trickle(self):
        import transfer as tr
        self.assertTrue(tr.slow_body(16,65536,300000))
        self.assertFalse(tr.slow_body(10,65536,300000))
        self.assertFalse(tr.slow_body(16,700000,300000))
        hit=[]
        def simulate(elapsed,count,left):
            if not hit and left>131072:
                hit.append(count)
                return True
            return False
        with patch.object(tr,"slow_body",simulate):
            result=self.fetch()
        self.assertTrue(hit)
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertTrue(any(int(q[6:].split("-")[0])%tr.UNIT in (hit[0],hit[0]+1) for _,q in self.server.calls if q))

    def test_parallel(self):
        result = self.fetch(expected=hashlib.sha256(self.payload).hexdigest())
        self.assertEqual(result.read_bytes(), self.payload)
        self.assertEqual({ip for ip, q in self.server.calls if q != "bytes=0-0"},
                         {"127.0.0.1", "127.0.0.2"})

    def zarchive(self,data,method=93,damage=False):
        import struct,zlib
        from backports import zstd
        packed=zstd.compress(data)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as f:f.writestr("file.bin",packed)
        raw=bytearray(buf.getvalue())
        cd=raw.rindex(b"PK\x01\x02")
        for loc,base in [(8,14),(cd+10,cd+16)]:
            struct.pack_into("<H",raw,loc,method)
            struct.pack_into("<III",raw,base,zlib.crc32(data)^int(damage),len(packed),len(data))
        return bytes(raw)

    def test_zstandard(self):
        data=self.payload+b"x"*2000000
        self.server.data=self.zarchive(data)
        self.assertEqual((self.fetch(True)/"file.bin").read_bytes(),data)

    def test_legacy_zstandard(self):
        self.server.data=self.zarchive(b"abc",20)
        self.assertEqual((self.fetch(True)/"file.bin").read_bytes(),b"abc")

    def test_zstandard_crc(self):
        self.server.data=self.zarchive(b"abc",damage=True)
        with self.assertRaises(zipfile.BadZipFile):self.fetch(True)
        self.assertFalse(list(self.dest.iterdir()))

    def test_long_signed_name(self):
        from transfer import short_default
        self.assertEqual(short_default("a"*771,True),"Archive")

    def test_zip(self):
        large = self.payload * 3
        self.server.data = archive("nested/large.bin", large)
        self.server.mode = "slowMiddle"
        self.server.first_output = threading.Event()
        def record(*event):
            self.events.append(event)
            if event[0] == "progress":
                self.server.first_output.set()
        result = download(self.url, self.dest, "result", self.links, True, self.stop, record)
        self.assertEqual((result / "nested/large.bin").read_bytes(), large)
        self.assertEqual(sum(e[2] for e in self.events if e[0] == "bytes"), len(self.server.data))
        self.assertLess(next(i for i,e in enumerate(self.events) if e[0] == "progress"),
                        max(i for i,e in enumerate(self.events) if e[0] == "bytes"))
        self.assertEqual((result / "more/file.txt").read_bytes(), b"hello")
        self.assertEqual(list(self.dest.iterdir()), [result])

    def test_corrupt(self):
        self.server.data = archive("sample", b"abcdef", 0).replace(b"abcdef", b"bbcdef")
        with self.assertRaises(zipfile.BadZipFile):
            self.fetch(True)
        self.assertFalse(list(self.dest.iterdir()))

    def test_paths(self):
        for name in ("../escape", "bad:stream", "CON.txt", "C:/exit", "a/../b"):
            self.server.data = archive(name, b"bad")
            with self.assertRaises(ValueError):
                self.fetch(True)
            self.assertFalse(list(self.dest.iterdir()))

    def test_changed_or_bad_range(self):
        for mode in ("change", "bad"):
            self.server.mode = mode
            with self.assertRaises(ValueError):
                self.fetch()
            self.assertFalse(list(self.dest.iterdir()))

    def compat(self,data,mime="application/octet-stream",coding="identity",partial=False):
        self.server.mode="compat"
        self.server.compat=data,mime,coding
        self.server.partial=partial

    def test_encoded_full_streams(self):
        import gzip,zlib,brotli
        raw=b"test compressed body"*90000
        for algorithm,encoded in [("gzip",gzip.compress(raw)),("deflate",zlib.compress(raw)),
                                  ("deflate",zlib.compress(raw)[2:-4]),("br",brotli.compress(raw))]:
            with self.subTest(coding=algorithm):
                self.compat(encoded,coding=algorithm,partial=True)
                result=self.fetch(expected=hashlib.sha256(raw).hexdigest())
                self.assertEqual(result.read_bytes(),raw)
                result.unlink()
                self.compat(encoded[:-2],coding=algorithm)
                with self.assertRaises(ValueError):self.fetch()
                self.assertFalse(list(self.dest.iterdir()))

    def test_dynamic_json_uses_one_full_body(self):
        self.compat(b'{"ok":true}',"application/json",partial=True)
        self.assertEqual(self.fetch().read_bytes(),b'{"ok":true}')
        self.assertEqual([q for ip,q in self.server.calls],["bytes=0-0",None])

    def test_html_masquerading_as_archive(self):
        raw=b"  <!DOCTYPE html><html>error</html>"
        for mime in ("text/html","application/octet-stream"):
            self.compat(raw,mime)
            with self.assertRaisesRegex(ValueError,"web page"):
                download(self.url+".zip",self.dest,"",self.links,False,self.stop,lambda *e:None)
            self.assertFalse(list(self.dest.iterdir()))
        self.compat(raw,"text/html")
        self.assertEqual(self.fetch().read_bytes(),raw)

    def test_specific_http_guidance(self):
        from transfer import http_error
        for code,term in [(401,"Sign in"),(402,"payment"),(410,"expired"),(206,"partial"),(502,"Server error")]:
            with self.subTest(code=code):self.assertIn(term,str(http_error(code)))

    def test_fallback(self):
        self.server.mode = "single"
        self.assertEqual(self.fetch().read_bytes(), self.payload)
        # Consume the ignored range's entire 200 response with a single request.
        self.assertEqual([call[1] for call in self.server.calls],["bytes=0-0"])

    def test_weak_identity(self):
        self.server.mode = "untagged"
        self.assertEqual(self.fetch().read_bytes(), self.payload)
        self.assertEqual(self.server.calls[-1][1], None)

    def test_hash(self):
        with self.assertRaisesRegex(ValueError, "mismatch"):
            self.fetch(expected="0"*64)
        self.assertFalse(list(self.dest.iterdir()))

    def test_existing(self):
        (self.dest/"result").write_text("keep")
        result=self.fetch()
        self.assertEqual(result.name,"result (1)")
        self.assertEqual(result.read_bytes(),self.payload)
        self.assertEqual((self.dest/"result").read_text(), "keep")

    def test_space(self):
        self.server.data = archive("a", b"x"*5000)
        with patch("transfer.shutil.disk_usage") as usage:
            usage.return_value.free = 1024
            with self.assertRaisesRegex(ValueError, "Insufficient"):
                self.fetch(True)
        self.assertFalse(list(self.dest.iterdir()))

    def test_cancel(self):
        def cancel(kind, *args):
            if kind == "progress":
                self.stop.set()
        with self.assertRaises(Cancelled):
            download(self.url, self.dest, "", self.links, False, self.stop, cancel)
        self.assertFalse(list(self.dest.iterdir()))

    def start_controlled(self, callback, extract=False):
        self.control = PauseControl(self.links)
        self.errors = []
        def run():
            try:
                download(self.url, self.dest, "result", self.links, extract,
                         self.stop, callback, control=self.control)
            except Exception as exc:
                self.errors.append(exc)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.stop.set)

    def check_pause(self, extract=False):
        paused = threading.Event()
        progress = []
        def report(kind, value, *rest):
            if kind == "progress":
                progress.append(value)
                if len(progress) == 1:
                    self.control.toggle()
                    paused.set()
        self.start_controlled(report, extract)
        self.assertTrue(paused.wait(5))
        self.thread.join(0.25)
        self.assertTrue(self.thread.is_alive())
        self.assertEqual(len(progress), 1)
        self.assertFalse((self.dest/"result").exists())
        self.control.toggle()
        self.thread.join(10)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.errors, [])
        result = self.dest/"result"
        if extract:
            result = result/"sample"
        self.assertEqual(result.read_bytes(), self.payload)

    def test_pause_file(self):
        self.check_pause()

    def test_pause_zip(self):
        self.server.data = archive("sample", self.payload, 0)
        self.check_pause(True)

    def test_pause_single(self):
        self.server.mode = "single"
        self.check_pause()

    def test_pause_individual(self):
        first, second = self.links
        held = threading.Event()
        def report(kind, value, *rest):
            if kind == "connections":
                self.control.toggle(second)
            elif kind == "progress" and not held.is_set():
                self.control.toggle(first)
                held.set()
        # Exceed the prefetch window so that the resumed adapter must fetch new blocks.
        self.server.data = self.payload * 13  # 156 MiB > Smart read-ahead (128 MiB)
        self.start_controlled(report)
        self.assertTrue(held.wait(5))
        self.assertTrue(self.control.paused())
        self.thread.join(0.25)
        self.assertTrue(self.thread.is_alive())
        self.assertEqual({ip for ip, _ in self.server.calls}, {first.ip})
        self.control.toggle()
        self.control.toggle(second)
        self.assertTrue(self.control.paused())
        self.control.toggle()
        self.assertTrue(self.control.paused(first))
        self.thread.join(10)
        self.assertFalse(self.thread.is_alive())
        self.assertEqual(self.errors, [])
        self.assertIn(second.ip, {ip for ip, _ in self.server.calls})
        self.assertEqual((self.dest/"result").read_bytes(), self.server.data)

    def test_cancel_paused(self):
        held = threading.Event()
        def report(kind, *args):
            if kind == "progress":
                self.control.toggle()
                held.set()
        self.start_controlled(report)
        self.assertTrue(held.wait(5))
        self.stop.set()
        self.thread.join(5)
        self.assertFalse(self.thread.is_alive())
        self.assertIsInstance(self.errors[0], Cancelled)
        self.assertFalse(list(self.dest.iterdir()))



class ThroughputTests(unittest.TestCase):
    def test_parallel_zip_crc(self):
        import transfer as t
        data=os.urandom(200000)
        raw=bytearray(archive("large",data))
        with tempfile.TemporaryDirectory() as folder:
            def decode():
                src=io.BytesIO(raw)
                src.policy=t.Policy()
                src.control=PauseControl([Link("A","127.0.0.1",0)])
                t.unpack(src,Path(folder),threading.Event(),lambda *args:None)
            decode()
            path=Path(folder)/"large"
            self.assertEqual(path.read_bytes(),data)
            path.unlink()
            raw[raw.index(b"PK\x01\x02")+16]^=1
            with self.assertRaises(zipfile.BadZipFile):
                decode()

    def test_feedback_rollback(self):
        from throughput import Feedback
        f=Feedback(object(),8)
        for i in range(5):
            f.update(i*2000000,i*2)
        self.assertEqual(f.lanes,1)
        f.failed("h3")
        self.assertEqual(f.choose(),"standard")


class ZipResumeTests(unittest.TestCase):
    def test_checkpoint_source_and_corruption(self):
        import transfer as t
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"resume.json"
            z=type("Z",(),{"filename":"dir/a.bin"})()
            r=t.ZipResume(path,["src"])
            self.assertEqual(r.get(z),(0,0))
            r.update(z,1024,0xdeadbeef)
            self.assertEqual(t.ZipResume(path,["src"]).get(z),(1024,0xdeadbeef))
            self.assertEqual(t.ZipResume(path,["other"]).get(z),(0,0))
            path.write_text("{not json",encoding="utf8")
            self.assertEqual(t.ZipResume(path,["src"]).get(z),(0,0))
            r.update(z,2048,0x12345678)
            r.drop(z)
            self.assertEqual(t.ZipResume(path,["src"]).get(z),(0,0))

    def test_copy_entry_appends_after_validated_prefix(self):
        import transfer as t, zlib
        data=os.urandom(3*1024*1024)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w",compression=zipfile.ZIP_STORED) as arc:
            arc.writestr("a.bin",data)
        z=zipfile.ZipFile(io.BytesIO(buf.getvalue())).infolist()[0]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"a.bin"
            resume=t.ZipResume(Path(folder)/"resume.json",["src"])
            offset=1024*1024
            path.write_bytes(data[:offset]+b"\x00"*1024)
            ctl=PauseControl([Link("A","127.0.0.1",0)])
            events=[]
            def report(kind,value,*args):
                if kind=="progress":events.append(value)
            with zipfile.ZipFile(io.BytesIO(buf.getvalue())) as arc:
                with arc.open(z) as src:
                    t.copy_entry(src,z,path,ctl,threading.Event(),report,resume,offset,zlib.crc32(data[:offset]))
            self.assertEqual(path.read_bytes(),data)
            self.assertEqual(sum(events),len(data)-offset)
            self.assertEqual(resume.get(z),(len(data),zlib.crc32(data)))

    def test_manager_restore_is_monotonic(self):
        import manager
        mgr=manager.Manager.__new__(manager.Manager)
        mgr.lock=threading.Lock()
        mgr.last={}
        mgr.event=lambda *a:None
        uid="m"*32
        j={"id":uid,"done":5085014347,"verified":5085014347,"stats":{},"retries":0}
        mgr.report_progress(j,uid,"restored",5085014347)
        mgr.report_progress(j,uid,"progress",342884352)
        mgr.report_progress(j,uid,"restored",5085014347+342884352)
        self.assertEqual(j["done"],5085014347+342884352)
        self.assertEqual(j["verified"],5085014347+342884352)
        mgr.report_progress(j,uid,"verified",5085014347)
        self.assertEqual(j["verified"],5085014347+342884352)

