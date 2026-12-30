import hashlib
import http.server
import io
import json
import os
import shutil
import socketserver
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import advanced
import transfer as tr


class RangeLogHandler(http.server.BaseHTTPRequestHandler):
    payload = b""
    etag = '"v1"'
    requests_log = []

    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.payload)))
        self.send_header("ETag", self.etag)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()

    def do_GET(self):
        rng = self.headers.get("Range")
        self.__class__.requests_log.append((self.path, rng))
        if rng and rng.startswith("bytes="):
            start_s, end_s = rng[6:].split("-")
            start = int(start_s)
            end = int(end_s) if end_s else len(self.payload) - 1
            chunk = self.payload[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(self.payload)}")
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("ETag", self.etag)
            self.end_headers()
            self.wfile.write(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.payload)))
            self.send_header("ETag", self.etag)
            self.end_headers()
            self.wfile.write(self.payload)


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class PreflightVerifyTests(unittest.TestCase):
    def setUp(self):
        self.payload = os.urandom(3 * 1024 * 1024)
        self.sha = hashlib.sha256(self.payload).hexdigest()
        RangeLogHandler.payload = self.payload
        RangeLogHandler.etag = '"v1"'
        RangeLogHandler.requests_log = []
        self.srv = ThreadedServer(("127.0.0.1", 0), RangeLogHandler)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.links = [tr.Link("lo", "127.0.0.1", 1)]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def _url(self, path="/file.bin"):
        return f"http://127.0.0.1:{self.port}{path}"

    def _seed_stage(self, folder, uid, data, blocks=None, ahead=None, url=None, offset=None):
        tmp = Path(folder) / (".kestrel-" + uid)
        tmp.mkdir(parents=True, exist_ok=True)
        stage = tmp / "output"
        stage.write_bytes(data)
        u = url or self._url()
        sig = [hashlib.sha256(u.encode()).hexdigest(), '"v1"', len(self.payload), False, "file.bin", self.sha]
        res = hashlib.sha256(u.encode()).hexdigest()
        off = len(data) if offset is None else offset
        h = hashlib.sha256(data[:off]).hexdigest()
        state = {
            "source": sig,
            "offset": off,
            "hash": h,
            "resource": res,
            "blocks": blocks or {},
            "ahead": ahead or {},
        }
        tr.atomic(tmp / "state.json", state)
        return tmp, stage, tmp / "state.json"

    def test_exact_full_staged_file_makes_zero_range_requests(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "1" * 32
            self._seed_stage(folder, uid, self.payload)
            events = []
            stop = threading.Event()
            ctl = tr.PauseControl(self.links)
            policy = tr.Policy({}, {}, 0, uid)
            policy.protection = "off"
            out = tr.download(self._url(), folder, "file.bin", self.links, False, stop, lambda *a: events.append(a), self.sha, ctl, policy)
            self.assertEqual(out.read_bytes(), self.payload)
            get_reqs = [r for r in RangeLogHandler.requests_log if r[1] is not None and r[1] != "bytes=0-0"]
            self.assertEqual(get_reqs, [])
            self.assertIn(("phase", "verify"), events)

    def test_valid_prefix_corrupt_tail_fetches_only_tail(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "2" * 32
            split = 1024 * 1024
            prefix_hash = hashlib.sha256(self.payload[:split]).hexdigest()
            corrupt = self.payload[:split] + b"\x00" * (len(self.payload) - split)
            self._seed_stage(folder, uid, corrupt, blocks={str(split): prefix_hash}, offset=len(self.payload))
            stop = threading.Event()
            ctl = tr.PauseControl(self.links)
            policy = tr.Policy({}, {}, 0, uid)
            policy.protection = "off"
            out = tr.download(self._url(), folder, "file.bin", self.links, False, stop, lambda *a: None, self.sha, ctl, policy)
            self.assertEqual(out.read_bytes(), self.payload)
            ranges = [r[1] for r in RangeLogHandler.requests_log if r[1] and r[1] != "bytes=0-0"]
            self.assertTrue(ranges)
            for r in ranges:
                start = int(r[6:].split("-")[0])
                self.assertGreaterEqual(start, split)

    def test_corrupt_prefix_rolls_back_to_last_good_checkpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "3" * 32
            b1 = 1024 * 1024
            b2 = 2 * 1024 * 1024
            h1 = hashlib.sha256(self.payload[:b1]).hexdigest()
            h2 = hashlib.sha256(self.payload[:b2]).hexdigest()
            corrupt = bytearray(self.payload[:b2])
            corrupt[b1 + 10] ^= 0xFF
            _, stage, meta = self._seed_stage(folder, uid, bytes(corrupt), blocks={str(b1): h1, str(b2): h2}, offset=b2)
            state = json.loads(meta.read_text())
            events = []
            plan = tr.VerifyPlan.verify(stage, len(self.payload), state, threading.Event(), tr.PauseControl(self.links), lambda *a: events.append(a), self.sha, meta)
            self.assertEqual(plan.verified_prefix, b1)
            self.assertIn(("repair", b1), events)

    def test_wrong_size_or_etag_refuses_adoption(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "4" * 32
            self._seed_stage(folder, uid, self.payload)
            RangeLogHandler.etag = '"v2"'
            stop = threading.Event()
            ctl = tr.PauseControl(self.links)
            policy = tr.Policy({}, {}, 0, uid)
            policy.protection = "off"
            with self.assertRaises(ValueError):
                tr.download(self._url(), folder, "file.bin", self.links, False, stop, lambda *a: None, "", ctl, policy)

    def test_opt_in_destination_adoption_requires_consent(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "file.bin"
            dest.write_bytes(self.payload)
            uid1 = "5" * 32
            p1 = tr.Policy({}, {}, 0, uid1)
            p1.protection = "off"
            p1.adopt_consent = lambda _p: False
            out1 = tr.download(self._url(), folder, "file.bin", self.links, False, threading.Event(), lambda *a: None, self.sha, tr.PauseControl(self.links), p1)
            self.assertNotEqual(out1.name, "file.bin")  # publish created file (1).bin
            self.assertTrue(len(RangeLogHandler.requests_log) > 0)

            RangeLogHandler.requests_log = []
            uid2 = "6" * 32
            p2 = tr.Policy({}, {}, 0, uid2)
            p2.protection = "off"
            p2.adopt_consent = lambda _p: True
            out2 = tr.download(self._url(), folder, "file.bin", self.links, False, threading.Event(), lambda *a: None, self.sha, tr.PauseControl(self.links), p2)
            self.assertEqual(out2, dest)
            self.assertEqual([r for r in RangeLogHandler.requests_log if r[1] and r[1] != "bytes=0-0"], [])

    def test_cancel_during_verify_stops_cleanly(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "7" * 32
            _, stage, meta = self._seed_stage(folder, uid, self.payload)
            state = json.loads(meta.read_text())
            stop = threading.Event()
            stop.set()
            with self.assertRaises(tr.Cancelled):
                tr.VerifyPlan.verify(stage, len(self.payload), state, stop, tr.PauseControl(self.links), lambda *a: None, self.sha, meta)

    def test_expired_url_with_same_expected_sha_adopts_stage(self):
        with tempfile.TemporaryDirectory() as folder:
            uid = "8" * 32
            self._seed_stage(folder, uid, self.payload, url=self._url("/old-token?exp=1"))
            policy = tr.Policy({}, {}, 0, uid)
            policy.protection = "off"
            out = tr.download(self._url("/new-token?exp=2"), folder, "file.bin", self.links, False, threading.Event(), lambda *a: None, self.sha, tr.PauseControl(self.links), policy)
            self.assertEqual(out.read_bytes(), self.payload)
            self.assertEqual([r for r in RangeLogHandler.requests_log if r[1] and r[1] != "bytes=0-0"], [])

    def test_zip_partial_extraction_receipts_reused(self):
        with tempfile.TemporaryDirectory() as folder:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("hello.txt", "world")
            zbytes = buf.getvalue()
            zsha = hashlib.sha256(zbytes).hexdigest()
            RangeLogHandler.payload = zbytes
            uid = "9" * 32
            root = Path(folder) / (".kestrel-" + uid)
            root.mkdir()
            (root / "archive.zip").write_bytes(zbytes)
            out_dir = root / "strict-extracted"
            out_dir.mkdir()
            (out_dir / "hello.txt").write_bytes(b"world")
            tr.atomic(root / "state.json", {
                "advanced": uid,
                "parts": {"archive.zip": zsha},
                "extracted": {"hello.txt": [5, hashlib.sha256(b"world").hexdigest()]},
            })
            policy = tr.Policy({}, {}, 0, uid)
            policy.protection = "off"
            policy.requested_mode = "zip"
            with patch("transfer.unpack", side_effect=AssertionError("should reuse verified receipts")):
                res = advanced.download([self._url("/archive.zip")], folder, "out", self.links, threading.Event(), lambda *a: None, zsha, tr.PauseControl(self.links), policy)
            self.assertEqual((res / "hello.txt").read_bytes(), b"world")


if __name__ == "__main__":
    unittest.main()
