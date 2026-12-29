from base64 import urlsafe_b64encode
from dataclasses import replace
from http.client import HTTPSConnection
import json
from pathlib import Path
import ssl
import tempfile
from unittest import TestCase
from unittest.mock import patch, Mock

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
import http_ece
from PySide6.QtGui import QImage

from mrtor.config import Settings
from mrtor.engine import Row
from mrtor.push import Events, validate
from mrtor.web import WebConfig, LocalServer, WebHandler, password_hash
from mrtor.web_security import identity


def b64(data):
    return urlsafe_b64encode(data).decode().rstrip("=")


class PWATests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.config = WebConfig.load(Settings(web_password_hash=password_hash("dummy")))
        self.server = LocalServer("127.0.0.1", 0, WebHandler, None, config=self.config, profile=self.root)
        self.addCleanup(self.server.close)
        self.context = ssl.create_default_context(cafile=str(identity(self.root, "127.0.0.1")[0]))
        self.secret = ec.generate_private_key(ec.SECP256R1())
        key = self.secret.public_key().public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
        self.auth = bytes(range(16))
        self.sub = {"endpoint": "https://fcm.googleapis.com/fcm/send/TEST",
                    "keys": {"auth": b64(self.auth), "p256dh": b64(key)}}
        self.data = {"action": "subscribe", "subscription": self.sub, "lang": "ru",
                     "kinds": ["complete", "security"]}
        self.cookie = ""

    def call(self, path, data=None, origin=None):
        conn = HTTPSConnection(*self.server.server_address, context=self.context, timeout=4)
        headers = {"Content-Type": "application/json", "Origin": origin or self.server.url, "Cookie": self.cookie}
        try:
            conn.request("GET" if data is None else "POST", path,
                         None if data is None else json.dumps(data), headers)
            response = conn.getresponse()
            if response.getheader("Set-Cookie"):
                self.cookie = response.getheader("Set-Cookie").split(";")[0]
            return response.status, response.read()
        finally:
            conn.close()

    def login(self):
        self.assertEqual(self.call("/login", {"user":"mrtor", "password":"dummy"})[0], 204)

    def test_assets_and_permissions(self):
        self.assertIn(b"manifest.webmanifest", self.call("/")[1])
        manifest = json.loads(self.call("/manifest.webmanifest")[1])
        self.assertEqual(manifest["display"], "standalone")
        for icon in manifest["icons"]:
            image = QImage.fromData(self.call(icon["src"])[1])
            self.assertEqual(icon["sizes"], f"{image.width()}x{image.height()}")
        self.assertIn(b"showNotification", self.call("/sw.js")[1])
        self.assertEqual(self.call("/push", self.data)[0], 401)
        self.login()
        self.assertEqual(self.call("/push", self.data, "https://example.org")[0], 403)
        self.assertEqual(self.call("/push", self.data)[0], 200)
        self.assertTrue(self.server.push.devices)
        self.call("/logout", {})
        self.assertFalse(self.server.push.devices)
        for url in ("http://fcm.googleapis.com/send", "https://127.0.0.1/test", "https://example.org/x"):
            with self.assertRaises(ValueError):
                validate(dict(self.sub, endpoint=url))

    def test_webpush_roundtrip_and_preferences(self):
        self.login()
        self.assertEqual(self.call("/push", self.data)[0], 200)
        hub = self.server.push
        with patch("requests.Session.post") as post:
            post.return_value.status_code = 201
            hub.emit("error")
            hub.emit("complete")
            for future in hub.pending:
                future.result(5)
            post.assert_called_once()
            params = post.call_args.kwargs
            self.assertFalse(params["allow_redirects"])
            self.assertIn("vapid", str(params["headers"]).lower())
            plain = http_ece.decrypt(params["data"], private_key=self.secret,
                                     auth_secret=self.auth, version="aes128gcm")
            self.assertEqual(json.loads(plain), {"kind":"complete","lang":"ru"})
        with patch("mrtor.push.deliver", return_value=410) as send:
            self.call("/login", {"user":"mrtor", "password":"wrong"})
            for future in hub.pending:
                future.result(5)
            send.assert_called_once()
            self.assertFalse(hub.devices)

    def test_rotation_and_vpn(self):
        self.login()
        self.call("/push", self.data)
        hub = self.server.push
        self.server.reconfigure(replace(self.config, vpn=True))
        hub.emit("complete")
        self.assertFalse(hub.pending)
        self.server.reconfigure(replace(self.config, digest=b"new-password"))
        self.assertFalse(hub.devices)

    def test_persistent_key_explicit_test_and_revocation(self):
        from mrtor.push import Push
        self.login()
        self.assertEqual(self.call("/push", self.data)[0], 200)
        hub = self.server.push
        restored = Push(self.root, self.config)
        self.addCleanup(restored.close)
        self.assertEqual(restored.public, hub.public)
        self.assertEqual(restored.devices, hub.devices)
        request = {"action":"test", "endpoint": self.sub["endpoint"]}
        with patch("mrtor.push.deliver", return_value=201) as send:
            self.assertEqual(json.loads(self.call("/push", request)[1]), {"status":201})
            self.assertEqual(json.loads(self.call("/push", request)[1]), {"status":429})
            self.assertEqual(send.call_args.args[2], "test")
            self.call("/push", dict(request, action="remove"))
            self.assertFalse(hub.devices)
            hub.emit("complete")
            send.assert_called_once()

    def test_transitions(self):
        events, send = Events(), Mock()
        active = Row("test", "private", "", (), "downloading", .1, 200, 1, 0, 0, 0, False, "")
        done = replace(active, complete=True, state="seeding")
        for row in (done, active, replace(done, scanning=True), done, done, replace(active, error="oops"),
                    replace(active, error="oops"), replace(done, findings=((3,8,"file"),))):
            events.update([row], send)
        self.assertEqual([x.args[0] for x in send.call_args_list], ["complete","error","security"])
