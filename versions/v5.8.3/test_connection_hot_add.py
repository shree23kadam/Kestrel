import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from manager import Manager
from transfer import Link


class ConnectionHotAddTests(unittest.TestCase):
    def test_added_link_never_stops_live_job(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        b = Link("Ethernet", "10.0.1.2", 2, "10.0.1.1")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            stop = threading.Event()
            ctl = Mock(remote=Mock(links=[a], endpoints={}, policy=Mock(endpoints={})))
            m.live["j1"] = (stop, ctl, [a])
            m.jobs["j1"] = dict(id="j1", names=["Wi-Fi"], state="Running", phase="file", stats={}, attempts=1)
            with patch("transfer.adapters", return_value=[a, b]):
                m.refresh()
            self.assertFalse(stop.is_set())
            self.assertEqual(m.jobs["j1"]["attempts"], 1)

    def test_transient_one_scan_drop_and_recovery(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            stop = threading.Event()
            ctl = Mock(remote=Mock(links=[a], endpoints={}, policy=Mock(endpoints={})))
            m.live["j1"] = (stop, ctl, [a])
            m.jobs["j1"] = dict(id="j1", names=["Wi-Fi"], state="Running", phase="file", stats={}, attempts=1)
            with patch("transfer.adapters", side_effect=[[], [a], []]):
                m.refresh()
                self.assertFalse(stop.is_set())
                m.refresh()
                self.assertFalse(stop.is_set())
                m.refresh()
                self.assertFalse(stop.is_set())

    def test_ip_gateway_change_refreshes_route_without_stop(self):
        a1 = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        a2 = Link("Wi-Fi", "10.0.0.99", 5, "10.0.0.254")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            stop = threading.Event()
            policy = Mock(endpoints={a1: "ep1"})
            remote = Mock(links=[a1], endpoints={a1: "ep1"}, policy=policy)
            ctl = Mock(remote=remote)
            m.live["j1"] = (stop, ctl, [a1])
            m.jobs["j1"] = dict(id="j1", names=["Wi-Fi"], state="Running", phase="file", stats={}, attempts=1)
            with patch("transfer.adapters", return_value=[a2]):
                m.refresh()
            self.assertFalse(stop.is_set())
            self.assertEqual(remote.endpoints.get(a2), "ep1")
            self.assertEqual(policy.endpoints.get(a2), "ep1")

    def test_extract_and_verify_phases_guarded_from_scan_stop(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        for phase in ("extract", "verify", "staged"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as home:
                m = Manager(home)
                stop = threading.Event()
                ctl = Mock(remote=None)
                m.live["j1"] = (stop, ctl, [a])
                m.jobs["j1"] = dict(id="j1", names=["Wi-Fi"], state="Running", phase=phase, stats={})
                with patch("transfer.adapters", side_effect=[[], []]):
                    m.refresh()
                    m.refresh()
                self.assertFalse(stop.is_set())

    def test_change_link_warmup_grace_survives_flapping(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        b = Link("USB", "10.0.2.2", 3, "10.0.2.1")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            m.links = [a, b]
            stop = threading.Event()
            policy = Mock(endpoints={a: "ep1"}, transport_links={}, lock=threading.RLock(), remaining=lambda l: 10**9)
            remote = Mock(
                links=[a], endpoints={a: "ep1"}, policy=policy, size=1024, tag="etag1",
                ending=False, denied=set(), cv=threading.Condition(), onboard=Mock(side_effect=lambda l: remote.links.append(l)),
            )
            ctl = Mock(remote=remote, _held=set(), set_active=Mock())
            m.live["j1"] = (stop, ctl, [a])
            m.jobs["j1"] = dict(
                id="j1", names=["Wi-Fi"], active=["Wi-Fi"], held=[], used={"Wi-Fi": 100},
                stats={}, state="Running", phase="file", folder=home, attempts=1,
            )
            with patch("transfer.probe", return_value=("ep2", 1024, "etag1", True)):
                m.change_link("j1", "USB", True)
            with patch("transfer.adapters", side_effect=[[a], [a]]):
                m.refresh()
                m.refresh()
            self.assertFalse(stop.is_set())

    def test_change_link_remote_none_message(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        b = Link("USB", "10.0.2.2", 3, "10.0.2.1")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            m.links = [a, b]
            stop = threading.Event()
            ctl = Mock(remote=None)
            m.live["j1"] = (stop, ctl, [a])
            m.jobs["j1"] = dict(id="j1", names=["Wi-Fi"], state="Running", phase="extract", stats={})
            with self.assertRaises(ValueError) as ctx:
                m.change_link("j1", "USB", True)
            self.assertIn("multi-connection", str(ctx.exception))

    def test_resume_aware_start_preserves_done_and_verified(self):
        a = Link("Wi-Fi", "10.0.0.2", 1, "10.0.0.1")
        with tempfile.TemporaryDirectory() as home:
            m = Manager(home)
            j = dict(
                id="j1", names=["Wi-Fi"], held=[], used={"Wi-Fi": 500}, stats={},
                mode="file", folder=home, source="", sha="", attempts=1,
                done=500, verified=500, _reconnecting=True,
            )
            m.jobs["j1"] = j
            with patch.object(m, "run"):
                m.start(j, [a])
            self.assertEqual(j["done"], 500)
            self.assertEqual(j["verified"], 500)
            self.assertEqual(j["message"], "Checking existing data")


if __name__ == "__main__":
    unittest.main()
