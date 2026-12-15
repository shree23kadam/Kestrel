import advanced, tempfile, threading, unittest, os, hashlib
from test_transfer import Handler,archive,ThreadingHTTPServer
from pathlib import Path
import transfer as t

class Advanced(unittest.TestCase):
    def test_names(self):
        for names in (["a.part01.rar","a.part02.rar"],["a.7z.001","a.7z.002"],["a.rar","a.r00"]):
            self.assertEqual(advanced.parts(["https://example.com/"+x for x in names]),names)
        with self.assertRaises(ValueError):
            advanced.parts(["https://example.com/x.7z.001","https://example.com/x.7z.003"])
    def test_extract(self):
        payload=os.urandom(1400000)
        with ThreadingHTTPServer(("127.0.0.1",0),Handler) as s,tempfile.TemporaryDirectory() as tmp:
            s.data=archive("test.bin",payload)
            s.mode="normal"
            s.calls=[]
            threading.Thread(target=s.serve_forever,daemon=True).start()
            links=[t.Link("local","127.0.0.1",1)]
            try:
                for bad in [False,True]:
                    if bad:s.data=archive("../escape",b"bad")
                    def run():
                        return advanced.download([f"http://127.0.0.1:{s.server_port}/sample.zip"],tmp,"",links,
                          threading.Event(),lambda *a:None,hashlib.sha256(s.data).hexdigest(),t.PauseControl(links),t.Policy(local="a"*32))
                    if bad:
                        with self.assertRaises(ValueError):run()
                    else:
                        self.assertEqual((run()/"test.bin").read_bytes(),payload)
                    self.assertFalse((Path(tmp)/"escape").exists())
            finally:s.shutdown()
