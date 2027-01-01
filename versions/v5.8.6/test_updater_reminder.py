import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import updater


class UpdaterReminderTests(unittest.TestCase):
    def test_skip_version_allows_next_version(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "update-reminder.json"
            rem = updater.UpdateReminder(p)
            self.assertTrue(rem.should_prompt("5.9.0", now=1000.0))
            rem.skip("5.9.0")
            self.assertFalse(rem.should_prompt("5.9.0", now=1000.0))
            self.assertTrue(rem.should_prompt("5.9.1", now=1000.0))
            reloaded = updater.UpdateReminder(p)
            self.assertFalse(reloaded.should_prompt("5.9.0", now=1000.0))
            self.assertTrue(reloaded.should_prompt("5.9.1", now=1000.0))

    def test_remind_later_snoozes_24h(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "update-reminder.json"
            rem = updater.UpdateReminder(p)
            rem.snooze(24, now=10000.0)
            self.assertFalse(rem.should_prompt("5.9.0", now=10000.0 + 3600))
            self.assertFalse(rem.should_prompt("5.9.0", now=10000.0 + 86399))
            self.assertTrue(rem.should_prompt("5.9.0", now=10000.0 + 86400))

    def test_close_persists_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "update-reminder.json"
            rem = updater.UpdateReminder(p)
            self.assertFalse(p.exists())
            self.assertTrue(rem.should_prompt("5.9.0", now=1000.0))
            self.assertFalse(p.exists())

    def test_corrupt_state_resets_safely(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "update-reminder.json"
            p.write_text("{not valid json", encoding="utf8")
            rem = updater.UpdateReminder(p)
            self.assertEqual(rem.data["skippedVersions"], [])
            self.assertEqual(rem.data["remindAfter"], 0.0)
            self.assertTrue(rem.should_prompt("5.9.0", now=1000.0))

    def test_invalid_or_downgrade_versions_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "update-reminder.json"
            p.write_text(json.dumps({"skippedVersions": ["bad", "5.9.0-rc.1", "5.9.0"], "remindAfter": -5}), encoding="utf8")
            rem = updater.UpdateReminder(p)
            self.assertEqual(rem.data["skippedVersions"], ["5.9.0"])
            self.assertEqual(rem.data["remindAfter"], 0.0)
            self.assertFalse(rem.should_prompt("5.7.0", now=1000.0))
            self.assertFalse(rem.should_prompt("5.8.0", now=1000.0))
            self.assertFalse(rem.should_prompt("5.9.0-rc.1", now=1000.0))
            self.assertFalse(rem.should_prompt("invalid", now=1000.0))


if __name__ == "__main__":
    unittest.main()
