import socket
import unittest
from unittest.mock import patch

from mrtor.engine import first_listen_port


class FirstPortTests(unittest.TestCase):
    def test_tcp_or_udp_conflict(self):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            with self.subTest(kind=kind), socket.socket(socket.AF_INET, kind) as occupied:
                occupied.bind(("127.0.0.1", 0))
                busy = occupied.getsockname()[1]
                chosen = first_listen_port(busy, socket.has_ipv6)
                self.assertNotEqual(busy, chosen)
                self.assertGreater(chosen, 0)
                self.assertEqual(chosen, first_listen_port(chosen, socket.has_ipv6))

    def test_exhaustion_preserves_configured_port(self):
        with patch("mrtor.engine.socket.socket", side_effect=PermissionError()) as create:
            self.assertEqual(first_listen_port(51413, True), 51413)
            self.assertEqual(create.call_count, 17)

