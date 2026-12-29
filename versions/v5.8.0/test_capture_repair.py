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


if __name__ == "__main__":
    unittest.main()
