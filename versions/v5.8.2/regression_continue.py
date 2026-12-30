import hashlib
import http.server
import os
import socketserver
import tempfile
import threading
from pathlib import Path

import manager
import transfer as tr


class RangeHandler(http.server.BaseHTTPRequestHandler):
    payload = b""
    ranges = []

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.send_header("ETag", '"reg-v1"')
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        if rng and rng != "bytes=0-0":
            self.__class__.ranges.append(rng)
        if rng and rng.startswith("bytes="):
            s, e = rng[6:].split("-")
            start = int(s)
            end = int(e) if e else len(self.payload) - 1
            chunk = self.payload[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(self.payload)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("ETag", '"reg-v1"')
            self.end_headers()
            self.wfile.write(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.payload)))
            self.send_header("ETag", '"reg-v1"')
            self.end_headers()
            self.wfile.write(self.payload)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def main():
    payload = os.urandom(3 * 1024 * 1024)
    sha = hashlib.sha256(payload).hexdigest()
    RangeHandler.payload = payload
    srv = Server(("127.0.0.1", 0), RangeHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/bundle.bin"
    links = [tr.Link("lo", "127.0.0.1", 1)]
    try:
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as dest:
            # 1. Pre-seed partial staged file (1 MiB good, 2 MiB missing/corrupt)
            RangeHandler.ranges = []
            uid = "a" * 32
            tmp = Path(dest) / (".kestrel-" + uid)
            tmp.mkdir()
            split = 1024 * 1024
            (tmp / "output").write_bytes(payload[:split] + b"\x00" * (len(payload) - split))
            sig = [hashlib.sha256(url.encode()).hexdigest(), '"reg-v1"', len(payload), False, "bundle.bin", sha]
            tr.atomic(tmp / "state.json", {
                "source": sig,
                "offset": len(payload),
                "hash": hashlib.sha256(payload).hexdigest(),
                "resource": hashlib.sha256(url.encode()).hexdigest(),
                "blocks": {str(split): hashlib.sha256(payload[:split]).hexdigest()},
                "ahead": {},
            })
            pol = tr.Policy({}, {}, 0, uid)
            pol.protection = "off"
            out = tr.download(url, dest, "bundle.bin", links, False, threading.Event(), lambda *a: None, sha, tr.PauseControl(links), pol)
            assert out.read_bytes() == payload
            assert RangeHandler.ranges and all(int(r[6:].split("-")[0]) >= split for r in RangeHandler.ranges)
            print("PASS partial preflight verify fetched only missing tail")

            # 2. Pre-seed complete staged file -> 0 data range requests
            RangeHandler.ranges = []
            uid2 = "b" * 32
            tmp2 = Path(dest) / (".kestrel-" + uid2)
            tmp2.mkdir()
            (tmp2 / "output").write_bytes(payload)
            tr.atomic(tmp2 / "state.json", {
                "source": sig,
                "offset": len(payload),
                "hash": sha,
                "resource": hashlib.sha256(url.encode()).hexdigest(),
                "blocks": {},
                "ahead": {},
            })
            pol2 = tr.Policy({}, {}, 0, uid2)
            pol2.protection = "off"
            out2 = tr.download(url, dest, "bundle.bin", links, False, threading.Event(), lambda *a: None, sha, tr.PauseControl(links), pol2)
            assert out2.read_bytes() == payload
            assert RangeHandler.ranges == []
            print("PASS complete preflight verify made 0 data range requests")
    finally:
        srv.shutdown()
        srv.server_close()


if __name__ == "__main__":
    main()
