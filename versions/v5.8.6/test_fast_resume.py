"""Checkpoint resume: keep progress visible and skip redundant prefix re-hashes."""
import hashlib
import http.server
import json
import os
import socketserver
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path

import transfer as tr

UNIT = tr.UNIT


class _Handler(http.server.BaseHTTPRequestHandler):
    payload = b""
    etag = '"v1"'
    ranges_log = []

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
        self.__class__.ranges_log.append(rng)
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


class _Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


class FastCheckpointResumeTests(unittest.TestCase):
    def setUp(self):
        self.payload = b"".join(bytes([i % 251]) * 4096 for i in range(768))  # 3 MiB
        _Handler.payload = self.payload
        _Handler.etag = '"yam0smah3pin"'
        _Handler.ranges_log = []
        tr._PREFIX_CACHE.clear()
        self.srv = _Server(("127.0.0.1", 0), _Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.links = [tr.Link("lo", "127.0.0.1", 1)]

    def tearDown(self):
        tr._PREFIX_CACHE.clear()
        self.srv.shutdown()
        self.srv.server_close()

    def _url(self):
        return f"http://127.0.0.1:{self.port}/Far-Cry-Six.rar"

    def _seed_legacy(self, folder, uid, data, offset):
        """Write the shipped state.json shape (byte-0 rolling hash, no anchor fields)."""
        tmp = Path(folder) / (".kestrel-" + uid)
        tmp.mkdir(parents=True, exist_ok=True)
        stage = tmp / "output"
        stage.write_bytes(data)
        u = self._url()
        sig = [hashlib.sha256(u.encode()).hexdigest(), '"yam0smah3pin"', len(self.payload), False, "Far-Cry-Six.rar", ""]
        state = {
            "source": sig,
            "offset": offset,
            "resource": hashlib.sha256(u.encode()).hexdigest(),
            "blocks": {str(UNIT * 2): hashlib.sha256(self.payload[:UNIT * 2]).hexdigest()},
            "hash": hashlib.sha256(self.payload[:offset]).hexdigest(),
        }
        tr.atomic(tmp / "state.json", state)
        return tmp, stage, tmp / "state.json"

    def _capture_state(self):
        saved = []
        real_atomic = tr.atomic

        def recording(path, obj):
            if Path(path).name == 'state.json' and isinstance(obj, dict) and 'source' in obj:
                saved.append(dict(obj, blocks=dict(obj.get('blocks', {}))))
            return real_atomic(path, obj)

        return unittest.mock.patch('transfer.atomic', side_effect=recording), saved

    def _policy(self, uid, full_verify=False):
        p = tr.Policy({}, {}, 0, uid)
        p.protection = "off"
        p.full_verify = full_verify
        return p

    def _run(self, folder, uid, stop=None, events=None, expected="", full_verify=False):
        events = events if events is not None else []
        with unittest.mock.patch("transfer.space"):
            out = tr.download(self._url(), folder, "Far-Cry-Six.rar", self.links, False,
                              stop or threading.Event(), lambda *a: events.append(a), expected,
                              tr.PauseControl(self.links), self._policy(uid, full_verify))
        return out, events

    def test_reconnect_uses_in_memory_anchor_without_rehashing_prefix(self):
        offset = 2 * UNIT
        with tempfile.TemporaryDirectory() as folder:
            uid = "a" * 32
            _, stage, meta = self._seed_legacy(folder, uid, self.payload[:offset], offset)
            stop = threading.Event()
            first_events = []

            def abort(*a):
                first_events.append(a)
                if a[0] == "progress" and sum(x[1] for x in first_events if x[0] == "progress") >= UNIT:
                    stop.set()

            # Disconnect partway through the remaining bytes.
            with unittest.mock.patch("transfer.space"):
                try:
                    tr.download(self._url(), folder, "Far-Cry-Six.rar", self.links, False,
                                stop, abort, "", tr.PauseControl(self.links), self._policy(uid))
                except (tr.Cancelled, OSError):
                    pass
            checkpoint = json.loads(meta.read_text(encoding="utf8"))
            self.assertGreater(checkpoint["offset"], offset)
            self.assertEqual(tr._PREFIX_CACHE[str(meta.resolve())][0], checkpoint["offset"])

            # Reconnect in the same process: verification must start at checkpoint.
            second_events = []
            out, _ = self._run(folder, uid, events=second_events)
            self.assertEqual(out.read_bytes(), self.payload)
            checks = [a[1] for a in second_events if a[0] == "check_progress"]
            self.assertTrue(checks)
            self.assertEqual(checks[0], checkpoint["offset"])
            self.assertEqual(min(checks), checkpoint["offset"])
            self.assertNotIn(("repair", 0), second_events)

    def test_external_file_change_invalidates_anchor_and_detects_corruption(self):
        offset = 2 * UNIT
        with tempfile.TemporaryDirectory() as folder:
            uid = "b" * 32
            _, stage, meta = self._seed_legacy(folder, uid, self.payload[:offset], offset)
            state = json.loads(meta.read_text(encoding="utf8"))
            tr._cache_prefix(meta, stage, offset, hashlib.sha256(self.payload[:offset]))
            self.assertIsNotNone(tr._get_anchor(meta, stage, state, len(self.payload)))
            # Simulate an external write to the staged file (same size, new mtime).
            data = bytearray(stage.read_bytes())
            data[128] ^= 0xFF
            stage.write_bytes(data)
            os.utime(stage, ns=(stage.stat().st_atime_ns + 10 ** 9, stage.stat().st_mtime_ns + 10 ** 9))
            state = json.loads(meta.read_text(encoding="utf8"))
            self.assertIsNone(tr._get_anchor(meta, stage, state, len(self.payload)))
            events = []
            plan = tr.VerifyPlan.verify(stage, len(self.payload), state, threading.Event(),
                                        tr.PauseControl(self.links), lambda *a: events.append(a), "", meta)
            self.assertEqual(plan.verified_prefix, 0)
            self.assertIn(("repair", 0), events)

    def test_expected_sha256_forces_full_byte_zero_verification(self):
        offset = 2 * UNIT
        corrupt = bytearray(self.payload)
        corrupt[128] ^= 0xFF
        with tempfile.TemporaryDirectory() as folder:
            uid = "c" * 32
            _, stage, meta = self._seed_legacy(folder, uid, bytes(corrupt), offset)
            state = json.loads(meta.read_text(encoding="utf8"))
            events = []
            plan = tr.VerifyPlan.verify(stage, len(self.payload), state, threading.Event(),
                                        tr.PauseControl(self.links), lambda *a: events.append(a),
                                        hashlib.sha256(self.payload).hexdigest(), meta,
                                        anchor=(offset, hashlib.sha256()))
            self.assertEqual(plan.verified_prefix, 0)
            self.assertIn(("repair", 0), events)

    def test_full_verify_flag_rehashes_trusted_prefix(self):
        offset = 2 * UNIT
        corrupt = bytearray(self.payload)
        corrupt[128] ^= 0xFF
        with tempfile.TemporaryDirectory() as folder:
            uid = "d" * 32
            _, stage, meta = self._seed_legacy(folder, uid, bytes(corrupt), offset)
            events = []
            out, _ = self._run(folder, uid, events=events, full_verify=True)
            self.assertEqual(out.read_bytes(), self.payload)
            self.assertIn(("repair", 0), events)
            self.assertNotIn(("check_progress", 0), events)

    def test_reconnect_repairs_corrupt_uncheckpointed_tail(self):
        offset = 2 * UNIT
        corrupt = self.payload[:offset] + b"\x00" * (len(self.payload) - offset)
        with tempfile.TemporaryDirectory() as folder:
            uid = "e" * 32
            _, stage, meta = self._seed_legacy(folder, uid, corrupt, offset)
            events = []
            out, _ = self._run(folder, uid, events=events)
            self.assertEqual(out.read_bytes(), self.payload)
            self.assertNotIn(("repair", 0), events)
            self.assertIn(("verified", offset), events)

    def test_manager_actions_choose_fast_or_full_verify(self):
        import manager as mgr
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            m = mgr.Manager(home)
            uid = "v" * 32
            m.enqueue(dict(url="https://example.invalid/file.rar", folder=folder,
                           name="", names=["lo"], caps={}, rate={}, scheduled=0,
                           sha="", mode="auto", handoff=uid, later=True))
            self.assertEqual(m.jobs[uid]["state"], "Saved")
            m.action(uid, "full_verify")
            self.assertTrue(m.jobs[uid]["_full_verify"])
            self.assertEqual(m.jobs[uid]["message"], "Checking existing data")
            m.jobs[uid]["state"] = "Saved"
            m.action(uid, "verify_continue")
            self.assertNotIn("_full_verify", m.jobs[uid])
            self.assertEqual(m.jobs[uid]["message"], "Checking existing data")
            m.jobs[uid]["state"] = "Saved"
            m.jobs[uid]["_full_verify"] = True
            m.action(uid, "resume")
            self.assertNotIn("_full_verify", m.jobs[uid])

    def test_ui_keeps_written_meter_during_verification(self):
        html = Path(__file__).with_name("index.html").read_text(encoding="utf8")
        card = html.split("function card(j){", 1)[1].split("function askRemove", 1)[0]
        self.assertIn("j.phase==='verify'", card)
        self.assertIn("'Written'", card)
        self.assertNotIn("Download paused during verification", card)
        self.assertIn("download progress preserved", card)
        self.assertIn("btn('Full re-check','full_verify')", card)


if __name__ == "__main__":
    unittest.main()
