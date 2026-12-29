import unittest
from unittest.mock import Mock, patch

import libtorrent as lt

from mrtor.diagnostics import Monitor, wan_status
from mrtor.diagnostic_dialog import report
from mrtor.diagnostic_text import TEXT


class NetworkTests(unittest.TestCase):
    def test_wan(self):
        for addr, expected in (("", "missing"), ("hello", "invalid"), ("::1", "invalid"),
                               ("100.64.0.0", "shared"), ("100.127.255.255", "shared"),
                               ("100.128.0.0", "public"), ("192.168.1.1", "private"),
                               ("172.31.0.1", "private"), ("10.0.0.1", "private"),
                               ("127.0.0.1", "invalid"), ("224.0.0.1", "invalid")):
            self.assertEqual(wan_status(addr, None), expected)
        self.assertEqual(wan_status("8.8.8.8", "1.1.1.1"), "different")
        self.assertEqual(wan_status("8.8.8.8", "8.8.8.8"), "public")

    def test_observations(self):
        monitor = Monitor()
        for addr in ("::ffff:192.168.1.1", "8.8.8.8", "2606:4700:4700::1111"):
            monitor.observe(Mock(spec=lt.incoming_connection_alert, endpoint=(addr, 8000), socket_type="tcp"))
        self.assertEqual(monitor.incoming, {(4, False, "TCP"): 1, (4, True, "TCP"): 1, (6, True, "TCP"): 1})
        monitor.observe(Mock(spec=lt.portmap_alert, map_transport=lt.portmap_transport.upnp,
                             map_protocol=lt.portmap_protocol.tcp, external_port=46000, mapping=1))
        monitor.observe(Mock(spec=lt.portmap_error_alert, map_transport=lt.portmap_transport.natpmp,
                             mapping=2, error=Mock(value=lambda: 99)))
        self.assertEqual(monitor.mappings["UPnP", 1], ("TCP", 46000, None))
        self.assertEqual(monitor.mappings["NAT-PMP", 2], ("", 0, 99))
        monitor.observe(Mock(spec=lt.external_ip_alert, external_address="8.8.8.8"))
        monitor.observe(Mock(spec=lt.external_ip_alert, external_address="1.1.1.1"))
        self.assertFalse(monitor.incoming)
        self.assertFalse(monitor.mappings)

    @patch("mrtor.diagnostic_dialog.language")
    def test_private_report(self, lang):
        data = dict(port=43000, configured=43001, listening=True, sockets={(4, "TCP")}, routed=set(),
                    incoming={}, mappings={}, enabled={"UPnP": True}, external={4: "8.8.8.8"},
                    ipv6=True, peers6=True, vpn=False, blocked=False, quota=False, usage=(0, 0), caps=(0, 0),
                    error="192.168.1.99")
        for code, text in TEXT.items():
            lang.return_value = code
            output = report(data, "100.64.1.2", redact=True)
            self.assertIn(text["shared"], output)
            self.assertIn(text["fallback"], output)
            for value in ("192.168.1.99", "100.64.1.2", "8.8.8.8"):
                self.assertNotIn(value, output)
            blocked = report(dict(data, blocked=True, vpn=True), "100.64.1.2")
            self.assertIn(text["blocked"], blocked)
            self.assertNotIn(text["shared"], blocked)
