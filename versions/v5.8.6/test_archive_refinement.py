"""Windows-first archive refinement: force formats, listing, and staged preview."""
import gzip
import io
import json
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

import manager as mgr
import transfer as tr


class ArchiveFormatTests(unittest.TestCase):
    def test_archive_kind_covers_all_force_formats(self):
        expected = {
            "game.ZIP": "zip",
            "game.rar": "rar",
            "game.part01.rar": "rar",
            "game.7z": "7z",
            "game.tar": "tar",
            "game.tar.gz": "targz",
            "game.tgz": "targz",
            "data.gz": "gz",
            "game.tar.xz": "tarxz",
            "game.txz": "tarxz",
            "game.tar.bz2": "tarbz2",
            "game.tbz2": "tarbz2",
            "game.tar.zst": "tarzst",
            "game.tzst": "tarzst",
            "game.exe": "",
            "": "",
        }
        for name, kind in expected.items():
            with self.subTest(name=name):
                self.assertEqual(tr.archive_kind(name), kind)
        self.assertEqual(tr.FORCE_FORMATS, {k for k, _, _ in tr.ARCHIVE_FORMATS})

    def test_ui_dropdowns_and_force_list_match_supported_formats(self):
        for file in ("index.html", "popup.html"):
            html = Path(__file__).with_name(file).read_text(encoding="utf8")
            options = {v for v, _, _ in tr.ARCHIVE_FORMATS}
            for key in options:
                self.assertIn(f'<option value={key}>', html, file)
            if file == "index.html":
                line = next(l for l in html.splitlines() if "const forceArchive" in l)
                for key in options:
                    self.assertIn("'" + key + "'", line)

    def test_list_archive_zip_and_tar(self):
        with tempfile.TemporaryDirectory() as folder:
            zpath = Path(folder) / "sample.zip"
            with zipfile.ZipFile(zpath, "w") as z:
                z.writestr("a.txt", b"hello")
                z.writestr("sub/b.txt", b"world!")
            fmt, entries = tr.list_archive(zpath)
            self.assertEqual(fmt, "zip")
            self.assertEqual(entries, [("a.txt", 5, 5), ("sub/b.txt", 6, 6)])

            tpath = Path(folder) / "sample.tar"
            with tarfile.open(tpath, "w") as tf:
                for name, data in (("a.txt", b"hello"), ("sub/b.txt", b"world!")):
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
            fmt, entries = tr.list_archive(tpath)
            self.assertEqual(fmt, "tar")
            self.assertEqual(entries, [("a.txt", 5, 5), ("sub/b.txt", 6, 6)])

    def test_worker_list_supports_compressed_tar_without_staging_zip(self):
        if not (Path(__file__).with_name("Core") / "Worker.exe").is_file():
            self.skipTest("Worker.exe not built")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.tar.gz"
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tf:
                info = tarfile.TarInfo("a.txt")
                info.size = 5
                tf.addfile(info, io.BytesIO(b"hello"))
            path.write_bytes(gzip.compress(buf.getvalue()))
            fmt, entries = tr.list_archive(path)
            self.assertEqual(fmt, "targz")
            self.assertEqual(entries, [("a.txt", 5, 5)])

    def test_download_to_temp_writes_exact_bytes(self):
        class FakeRemote:
            def __init__(self, chunks):
                self.chunks = list(chunks)

            def read(self, want):
                return self.chunks.pop(0) if self.chunks else b""

        stop = threading.Event()
        ctl = tr.PauseControl([tr.Link("lo", "127.0.0.1", 1)])
        path = tr._download_to_temp(FakeRemote([b"abc", b"def"]), 6, stop, ctl, lambda *a: None)
        try:
            self.assertEqual(path.read_bytes(), b"abcdef")
        finally:
            path.unlink(missing_ok=True)

    def test_manager_accepts_all_force_modes_and_rejects_unknown(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as folder:
            m = mgr.Manager(home)
            base = dict(url="https://example.invalid/archive", folder=folder, name="",
                        names=["lo"], caps={}, rate={}, scheduled=0, sha="")
            for mode in sorted(tr.FORCE_FORMATS):
                with self.subTest(mode=mode):
                    uid = "a" + mode + "0" * (31 - len(mode) - 1)
                    got_uid = m.enqueue(dict(base, mode=mode, handoff=uid, later=True))
                    self.assertEqual(got_uid, uid)
                    self.assertEqual(m.jobs[uid]["mode"], mode)
            with self.assertRaises(ValueError):
                m.enqueue(dict(base, mode="bogus", handoff="b" * 32, later=True))


if __name__ == "__main__":
    unittest.main()
