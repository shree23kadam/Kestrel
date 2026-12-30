import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import desktop


class CaptureRepairTests(unittest.TestCase):
    def test_repair_browser_capture_copies_extension_and_pairs_origin(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            target = root / "Browser"
            native = root / "Native" / "com.kestrel.launcher.json"
            native.parent.mkdir(parents=True)
            expected_origin = "chrome-extension://hfkdpflagbeleengbepeocphilpoagdp"
            native.write_text(json.dumps({"allowed_origins": [expected_origin + "/"]}), encoding="utf8")
            profile = root / "profile"
            res = desktop.repair_browser_capture(target=target, native_manifest=native, profile_home=profile, open_browsers=False)
            self.assertTrue(res["ok"])
            self.assertEqual(res["origin"], expected_origin)
            self.assertTrue((target / "manifest.json").is_file())
            self.assertEqual((profile / "direct-origin.txt").read_text(encoding="utf8"), expected_origin)
            self.assertIn("Load unpacked", res["guidance"])

    def test_repair_browser_capture_overwrites_stale_extension_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            target = root / "Browser"
            target.mkdir(parents=True)
            # Stale 5.2.4 popup.js and manifest must be replaced by bundled 5.2.5 bytes.
            (target / "popup.js").write_bytes(b"// stale 5.2.4 content")
            (target / "manifest.json").write_text('{"version":"5.2.4"}', encoding="utf8")
            native = root / "Native" / "com.kestrel.launcher.json"
            native.parent.mkdir(parents=True)
            expected_origin = "chrome-extension://hfkdpflagbeleengbepeocphilpoagdp"
            native.write_text(json.dumps({"allowed_origins": [expected_origin + "/"]}), encoding="utf8")
            res = desktop.repair_browser_capture(target=target, native_manifest=native, profile_home=root / "profile", open_browsers=False)
            self.assertTrue(res["ok"])
            self.assertEqual((target / "popup.js").read_bytes(), (desktop.ROOT / "Browser" / "popup.js").read_bytes())
            self.assertEqual((target / "manifest.json").read_bytes(), (desktop.ROOT / "Browser" / "manifest.json").read_bytes())


if __name__ == "__main__":
    unittest.main()
