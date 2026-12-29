from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from mrtor import vpn
from mrtor.engine import Engine
from mrtor.storage import Storage
from test_client import LOCAL, torrent, wait_until


TUN = vpn.Adapter("test-id", "Test VPN", 20, "127.0.0.1")


class VPNTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=".runtime")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.profile = self.root / "profile"
        store = Storage(self.profile)
        store.save_settings(replace(store.settings(), vpn_interface=TUN.uid, port=0,
                                    download_path=str(self.root / "downloads")))
        store.close()

    def engine(self):
        instance = Engine(self.profile, lambda _: None, LOCAL)
        self.addCleanup(instance.close)
        self.addCleanup(instance.begin_shutdown)
        return instance

    def test_identity_and_route(self):
        with patch.object(vpn, "adapters", return_value=[TUN]), patch.object(vpn, "best_route", return_value=20) as route:
            self.assertIsNone(vpn.probe("different"))
            self.assertEqual(vpn.probe(TUN.uid), TUN)
            route.side_effect = [20, 20, 1, 20]
            self.assertIsNone(vpn.probe(TUN.uid))
            route.side_effect = OSError
            self.assertIsNone(vpn.probe(TUN.uid))

    @patch("mrtor.vpn.probe", return_value=None)
    def test_start_disconnected_and_disable(self, probe):
        engine = self.engine()
        engine.update()
        self.assertTrue(engine.network_paused)
        self.assertTrue(engine.session.is_paused())
        self.assertFalse(engine.session.is_listening())
        settings = engine.session.get_settings()
        for option in ("enable_upnp", "enable_dht", "enable_lsd", "enable_natpmp", "enable_outgoing_tcp",
                       "enable_incoming_tcp", "enable_outgoing_utp", "enable_incoming_utp"):
            self.assertFalse(settings[option])
        self.assertEqual(settings["listen_interfaces"], "")
        self.assertEqual(settings["outgoing_interfaces"], "127.0.0.1")
        engine.apply(replace(engine.settings, vpn_interface=""))
        engine.update()
        self.assertFalse(engine.network_paused)
        self.assertFalse(engine.session.is_paused())
        self.assertEqual(engine.session.get_settings()["outgoing_interfaces"], "")

    @patch("mrtor.vpn.probe", return_value=TUN)
    def test_monitor_disconnect_recovery_and_manual_pause(self, probe):
        engine = self.engine()
        first, _ = torrent(self.root, "clip.mp4")
        second, _ = torrent(self.root, "hold.mp4")
        key, _ = engine.add(first)
        paused, _ = engine.add(second, stopped=True)
        engine.update()
        self.assertTrue(engine.session.is_paused())
        engine.update()
        self.assertFalse(engine.session.is_paused())
        self.assertIn(key, engine.active)
        self.assertNotIn(paused, engine.active)
        engine.prepare_playback(key, 0)
        probe.return_value = None
        # The monitor must pause libtorrent even when the Qt worker is not ticking.
        wait_until(lambda: engine.session.is_paused() and not engine.session.is_listening(), 3)
        engine.update()
        self.assertFalse(engine.active)
        self.assertIsNone(engine.playback)
        self.assertFalse(engine.records[key].stopped)
        self.assertTrue(engine.records[paused].stopped)
        probe.return_value = TUN
        engine.update()
        self.assertTrue(engine.session.is_paused())
        engine.update()
        self.assertIn(key, engine.active)
        self.assertNotIn(paused, engine.active)
        self.assertEqual(engine.session.get_settings()["listen_interfaces"], "127.0.0.1:0")
        probe.return_value = replace(TUN, address="127.0.0.2")
        engine.update()
        self.assertTrue(engine.session.is_paused())
        engine.update()
        self.assertEqual(engine.session.get_settings()["outgoing_interfaces"], "127.0.0.2")

    def test_binding_and_auxiliary_services(self):
        engine = self.engine()
        actual = engine.network_settings(replace(TUN, address="10.9.8.7"))
        self.assertEqual(actual["listen_interfaces"], "10.9.8.7:0")
        self.assertEqual(actual["outgoing_interfaces"], "10.9.8.7")
        with patch.object(engine.executor, "submit") as submit:
            engine.poll_feeds()
            submit.assert_not_called()
        with self.assertRaises(ValueError):
            engine.start_scan(None, (0, "placeholder"))
