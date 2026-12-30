"""Disposable-data regression for per-entry streaming ZIP resume and monotonic progress."""
import hashlib
import http.server
import io
import json
import os
import socketserver
import tempfile
import threading
import zipfile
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
        self.send_header("ETag", '"zip-resume-v1"')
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
            self.send_header("ETag", '"zip-resume-v1"')
            self.end_headers()
            self.wfile.write(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(self.payload)))
            self.send_header("ETag", '"zip-resume-v1"')
            self.end_headers()
            self.wfile.write(self.payload)


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def build_zip():
    entries = {
        "alpha.bin": os.urandom(2 * 1024 * 1024),
        "beta.bin": os.urandom(3 * 1024 * 1024),
        "gamma.bin": os.urandom(2 * 1024 * 1024),
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    return buf.getvalue(), entries


def run_extract(url, dest, uid, stop_at=None, report_events=None):
    links = [tr.Link("lo", "127.0.0.1", 1)]
    ctl = tr.PauseControl(links)
    pol = tr.Policy({}, {}, 0, uid)
    pol.local = uid
    pol.protection = "off"
    progress = [0]

    def report(kind, value, *data):
        if report_events is not None:
            report_events.append((kind, value))
        if kind == "progress":
            progress[0] += value
            if stop_at is not None and progress[0] >= stop_at:
                raise tr.Cancelled()

    return tr.download(url, dest, "bundle.zip", links, "zip", threading.Event(),
                       report, "", ctl, pol)


def checkpoint_path(dest, uid):
    return dest / (".kestrel-" + uid) / ".kestrel-zip-resume-output.json"


def seed_state(dest, uid, url, size):
    tmp = dest / (".kestrel-" + uid)
    tr.atomic(tmp / "state.json", {
        "source": [hashlib.sha256(url.encode()).hexdigest(), '"zip-resume-v1"',
                   size, "zip", "bundle.zip", ""],
        "offset": 0,
        "resource": hashlib.sha256(url.encode()).hexdigest(),
    })


def main():
    payload, entries = build_zip()
    RangeHandler.payload = payload
    srv = Server(("127.0.0.1", 0), RangeHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/bundle.zip"
    try:
        with tempfile.TemporaryDirectory() as dest:
            dest = Path(dest)
            uid = "a" * 32
            # 1. Pause mid-beta (alpha 2 MiB + 1 MiB beta -> checkpoint at 1 MiB).
            RangeHandler.ranges = []
            try:
                run_extract(url, dest, uid, stop_at=3 * 1024 * 1024)
                raise AssertionError("Expected pause before completion")
            except tr.Cancelled:
                pass
            stage = dest / (".kestrel-" + uid) / "output"
            assert (stage / "alpha.bin").stat().st_size == 2 * 1024 * 1024
            assert (stage / "beta.bin").stat().st_size == 1 * 1024 * 1024
            cp = json.loads(checkpoint_path(dest, uid).read_text())
            ck = cp["entries"]
            assert ck["alpha.bin"]["size"] == 2 * 1024 * 1024
            assert ck["alpha.bin"]["crc"] == zlib_crc(entries["alpha.bin"])
            assert ck["beta.bin"]["size"] == 1 * 1024 * 1024
            assert ck["beta.bin"]["crc"] == zlib_crc(entries["beta.bin"][:1024 * 1024])
            print("PASS checkpoint saved mid-entry (alpha complete, beta 1 MiB CRC-checked)")

            # 1b. Restart again mid-entry; checkpoint must advance without restarting any entry.
            try:
                run_extract(url, dest, uid, stop_at=2 * 1024 * 1024)
                raise AssertionError("Expected second pause before completion")
            except tr.Cancelled:
                pass
            ck2 = json.loads(checkpoint_path(dest, uid).read_text())["entries"]
            assert sum(v["size"] for v in ck2.values()) > sum(v["size"] for v in ck.values())
            for name, item in ck2.items():
                assert (stage / name).stat().st_size == item["size"]
            ck = ck2
            print("PASS repeated pause advances per-entry checkpoint without restarting")

            # 2. Resume with checkpoint; alpha must not be re-fetched, beta prefix not written twice.
            expected_restored = sum(item["size"] for item in ck.values())
            RangeHandler.ranges = []
            events = []
            out = run_extract(url, dest, uid, report_events=events)
            assert (out / "alpha.bin").read_bytes() == entries["alpha.bin"]
            assert (out / "beta.bin").read_bytes() == entries["beta.bin"]
            assert (out / "gamma.bin").read_bytes() == entries["gamma.bin"]
            restored = [v for k, v in events if k == "restored"]
            assert restored and max(restored) == expected_restored, restored
            verified = [v for k, v in events if k == "verified"]
            assert verified == sorted(verified) and verified[-1] == 7 * 1024 * 1024, verified
            fetched = [int(r[6:].split("-")[0]) for r in RangeHandler.ranges]
            alpha_header = payload.find(b"PK\x03\x04")
            assert all(not (alpha_header <= off < alpha_header + 2 * 1024 * 1024) for off in fetched), fetched[:10]
            assert not checkpoint_path(dest, uid).exists()
            print("PASS checkpoint resume kept prefix and never rolled progress back")

            # 3. Legacy partial output without checkpoint verifies against archive prefix.
            uid2 = "b" * 32
            stage2 = dest / (".kestrel-" + uid2) / "output"
            stage2.mkdir(parents=True)
            seed_state(dest, uid2, url, len(payload))
            pref = 1024 * 1024 + 17
            (stage2 / "alpha.bin").write_bytes(entries["alpha.bin"][:pref])
            events = []
            out2 = run_extract(url, dest, uid2, report_events=events)
            assert (out2 / "alpha.bin").read_bytes() == entries["alpha.bin"]
            assert (out2 / "beta.bin").read_bytes() == entries["beta.bin"]
            assert (out2 / "gamma.bin").read_bytes() == entries["gamma.bin"]
            verified = [v for k, v in events if k == "verified"]
            assert verified == sorted(verified) and verified[-1] == 7 * 1024 * 1024
            assert events.count(("status", "Verifying existing partial data")) == 1
            print("PASS legacy partial prefix verified against archive before append")

            # 4. Corrupt prefix rejected and entry re-extracted cleanly.
            uid3 = "c" * 32
            stage3 = dest / (".kestrel-" + uid3) / "output"
            stage3.mkdir(parents=True)
            seed_state(dest, uid3, url, len(payload))
            corrupt = bytearray(entries["beta.bin"][:512 * 1024])
            corrupt[123] ^= 0xFF
            (stage3 / "alpha.bin").write_bytes(entries["alpha.bin"])
            (stage3 / "beta.bin").write_bytes(corrupt)
            events = []
            out3 = run_extract(url, dest, uid3, report_events=events)
            assert (out3 / "beta.bin").read_bytes() == entries["beta.bin"]
            assert (out3 / "gamma.bin").read_bytes() == entries["gamma.bin"]
            assert max(v for k, v in events if k == "restored") == 2 * 1024 * 1024
            assert sum(v for k, v in events if k == "progress") == 5 * 1024 * 1024
            print("PASS corrupt partial prefix discarded and re-extracted")

            # 5. Monotonic manager accounting for restored / verified reports.
            mgr = manager.Manager.__new__(manager.Manager)
            mgr.lock = threading.Lock()
            mgr.last = {}
            mgr.event = lambda *a: None
            uid4 = "d" * 32
            job = {"id": uid4, "done": 5085014347, "verified": 5085014347,
                   "stats": {}, "retries": 0}
            mgr.report_progress(job, uid4, "restored", 5085014347)
            mgr.report_progress(job, uid4, "total", 7 * 1024 * 1024)
            assert job["done"] == 5085014347 and job["verified"] == 5085014347
            mgr.report_progress(job, uid4, "progress", pref)
            assert job["done"] == 5085014347 + pref
            mgr.report_progress(job, uid4, "restored", 5085014347 + pref)
            assert job["done"] == 5085014347 + pref
            assert job["verified"] == 5085014347 + pref
            mgr.report_progress(job, uid4, "verified", 5085014347)
            assert job["verified"] == 5085014347 + pref
            print("PASS progress never rolls backward on Verify & continue")
    finally:
        srv.shutdown()
        srv.server_close()


def zlib_crc(data):
    import zlib
    return zlib.crc32(data) & 0xffffffff


if __name__ == "__main__":
    main()
