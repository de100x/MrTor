from base64 import b64encode
from dataclasses import replace
from http.client import HTTPConnection, HTTPSConnection, IncompleteRead
from tempfile import TemporaryDirectory
import ssl
import pyotp
from mrtor.web_security import Access, fingerprint, identity, issue_token, recent_events, tls_context
import json
from queue import Queue
import socket
from threading import Event
import unittest
from unittest.mock import patch

from mrtor.config import Settings
from mrtor.streaming import Media
from mrtor.web import LocalServer, SESSION_HEADER, StreamHandler, WebConfig, WebHandler, password_hash, rpc


class WebTest(unittest.TestCase):
    def request(self, server, method, path, body=None, headers=None):
        if server.tls:
            conn = HTTPSConnection(*server.server_address[:2], timeout=4, context=self.context)
        else:
            conn = HTTPConnection(*server.server_address[:2], timeout=3)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def secure_server(self, config, dispatch):
        profile = TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.profile = profile.name
        server = LocalServer("127.0.0.1", 0, WebHandler, dispatch, config=config, profile=self.profile)
        self.addCleanup(server.close)
        self.context = ssl.create_default_context(cafile=str(identity(self.profile, "127.0.0.1")[0]))
        return server

    def test_web_authentication_ip_host_and_session_id(self):
        config = WebConfig.load(Settings(web_password_hash=password_hash("example password")))

        def dispatch(action, request, future):
            assert action == "rpc"
            future.set_result(rpc(type("Session", (), {"settings": Settings()})(), request))

        server = self.secure_server(config, dispatch)
        auth = "Basic " + b64encode(b"mrtor:example password").decode()
        self.assertIn(b'id="signin"', self.request(server, "GET", "/")[2])
        headers = {"Authorization": auth, "Content-Type": "application/json"}
        self.assertEqual(self.request(server, "GET", "/", headers={**headers, "Host": "external.test"})[0], 403)
        status, _, html = self.request(server, "GET", "/", headers=headers)
        self.assertEqual(status, 200)
        self.assertIn(b"<title>MrTor</title>", html)
        body = json.dumps({"method": "session-get", "tag": 13})
        status, reply, _ = self.request(server, "POST", "/transmission/rpc", body, headers)
        self.assertEqual(status, 409)
        headers[SESSION_HEADER] = reply[SESSION_HEADER]
        status, _, result = self.request(server, "POST", "/transmission/rpc", body, headers)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(result)["tag"], 13)
        self.assertEqual(json.loads(result)["result"], "success")
        self.assertNotIn(config.digest.hex(), result.decode())
        server.config = replace(config, allowed=())
        self.assertEqual(self.request(server, "GET", "/", headers=headers)[0], 403)

    def test_https_otp_logout_and_replay(self):
        secret = pyotp.random_base32()
        cfg = WebConfig.load(Settings(web_password_hash=password_hash("fixture"), web_otp_secret=secret))
        server = self.secure_server(cfg, None)
        self.assertTrue(server.url.startswith("https://"))
        with self.assertRaises(ssl.SSLCertVerificationError):
            HTTPSConnection(*server.server_address[:2], timeout=3).request("GET", "/")
        headers = {"Content-Type": "application/json"}
        auth = "Basic " + b64encode(b"mrtor:fixture").decode()
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", {"Authorization":auth})[0], 401)
        data = dict(user="mrtor", password="fixture")
        self.assertEqual(self.request(server, "POST", "/login", json.dumps(data), headers)[0], 401)
        data["code"] = pyotp.TOTP(secret).now()
        body = json.dumps(data)
        self.assertEqual(self.request(server, "POST", "/login", body, {**headers,"Origin":"https://other.invalid"})[0], 403)
        status, response, _ = self.request(server, "POST", "/login", body, headers)
        self.assertEqual(status, 204)
        cookie = response["Set-Cookie"]
        for flag in ("Secure", "HttpOnly", "SameSite=Strict"):
            self.assertIn(flag, cookie)
        self.assertEqual(self.request(server, "POST", "/login", body, headers)[0], 401)
        self.assertFalse(Access(self.profile).verify_otp(secret, data["code"]))
        headers["Cookie"] = cookie.split(";")[0]
        self.assertIn(b'id="logout"', self.request(server, "GET", "/", headers=headers)[2])
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 409)
        self.assertEqual(self.request(server, "POST", "/logout", "{}", headers)[0], 204)
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 401)
        events = recent_events(self.profile)
        self.assertTrue(any(row[2:] == ("login", "ok") for row in events))
        for value in (secret, "fixture", headers["Cookie"], data["code"]):
            self.assertNotIn(value, str(events))

    def test_token_expiry_revocation_and_limit(self):
        raw, digest, expires = issue_token()
        cfg = WebConfig.load(Settings(web_password_hash=password_hash("fixture"),
                                      web_token_digest=digest, web_token_expires=expires))
        server = self.secure_server(cfg, lambda _, args, f: f.set_result({"result":"success"}))
        headers = {"Authorization":"Bearer " + raw, "Content-Type":"application/json"}
        status, reply, _ = self.request(server, "POST", "/rpc", "{}", headers)
        self.assertEqual(status, 409)
        headers[SESSION_HEADER] = reply[SESSION_HEADER]
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 200)
        server.reconfigure(replace(cfg, token_expires=1))
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 401)
        server.reconfigure(replace(cfg, token_hash=""))
        for _ in range(4):
            self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 401)
        self.assertEqual(self.request(server, "POST", "/rpc", "{}", headers)[0], 429)
        self.assertEqual(recent_events(self.profile)[0][-1], "blocked")
        restored = Access(self.profile)
        self.assertTrue(restored.blocked("127.0.0.1"))
        self.assertFalse(restored.blocked("127.0.0.2"))
        cert, _ = identity(self.profile, "127.0.0.1")
        before = fingerprint(cert)
        tls_context(self.profile, "127.0.0.1")
        self.assertEqual(fingerprint(cert), before)
        self.assertNotIn(raw, str(recent_events(self.profile)))
        with patch("mrtor.web_security.time.monotonic", return_value=10**12):
            self.assertFalse(server.access.blocked("127.0.0.1"))

    def test_media_ranges_use_file_offsets_and_verified_piece_data(self):
        media = Media("a" * 32, "example <name>.mp4", "video/mp4", 3, 10, 8, "en")
        data = b"ABC0123456789XYZ"

        def dispatch(action, args, future):
            if action == "media":
                future.set_result(media if args == media.token else None)
            else:
                token, piece = args
                assert token == media.token
                future.set_result(data[piece * 8:piece * 8 + 8])

        server = LocalServer("127.0.0.1", 0, StreamHandler, dispatch)
        self.addCleanup(server.close)
        path = "/play/" + media.token
        status, response, page = self.request(server, "GET", "/watch/" + media.token)
        self.assertEqual(status, 200)
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn(b'lang="en"', page)
        self.assertIn(b'id="seek"', page)
        self.assertIn(b"example &lt;name&gt;.mp4", page)
        self.assertIn(f'src="/media/{media.token}"'.encode(), page)
        self.assertIn(f'data-stream="{path}"'.encode(), page)
        self.assertNotIn(b"<name>", page)
        status, response, content = self.request(server, "GET", path, headers={"Range": "bytes=3-7"})
        self.assertEqual((status, response["Content-Range"], content), (206, "bytes 3-7/10", b"34567"))
        self.assertEqual(self.request(server, "GET", path, headers={"Range": "bytes=-4"})[2], b"6789")
        self.assertEqual(self.request(server, "GET", path, headers={"Range": "bytes=10-"})[0], 416)
        self.assertEqual(self.request(server, "GET", "/play/" + "b" * 32)[0], 404)

    def test_repeated_browser_disconnects_cancel_pending_piece_reads(self):
        media = Media("s" * 32, "example.webm", "video/webm", 0, 170, 8)
        waiting = Queue()

        def dispatch(action, args, future):
            if action == "media":
                future.set_result(media)
            elif args[1] == 0:
                future.set_result(b"01234567")
            else:
                waiting.put(future)

        server = LocalServer("127.0.0.1", 0, StreamHandler, dispatch)
        self.addCleanup(server.close)
        for piece in range(1, 15):
            with self.subTest(piece=piece):
                connection = HTTPConnection(*server.server_address[:2], timeout=2)
                try:
                    # The first request has already begun sending before the browser abandons it.
                    first = 0 if piece == 1 else piece * media.piece_size
                    last = 23 if piece == 1 else first + media.piece_size - 1
                    connection.request("GET", "/media/" + media.token, headers={"Range": f"bytes={first}-{last}"})
                    if piece == 1:
                        with connection.getresponse() as response:
                            self.assertEqual(response.read(8), b"01234567")
                    pending = [(waiting.get(timeout=2), Event()) for _ in range(2 if piece == 1 else 1)]
                    for future, cancelled in pending:
                        future.add_done_callback(lambda _, event=cancelled: event.set())
                finally:
                    connection.close()
                for future, cancelled in pending:
                    self.assertTrue(cancelled.wait(2))
                    self.assertTrue(future.cancelled())

        # A direct media client can close its write side and continue reading the response.
        connection = HTTPConnection(*server.server_address[:2], timeout=2)
        try:
            connection.request("GET", "/play/" + media.token, headers={"Range": "bytes=8-15"})
            connection.sock.shutdown(socket.SHUT_WR)
            future = waiting.get(timeout=2)
            finished = Event()
            future.add_done_callback(lambda _: finished.set())
            self.assertFalse(finished.wait(0.35))
            future.set_result(b"abcdefgh")
            self.assertEqual(connection.getresponse().read(), b"abcdefgh")
        finally:
            connection.close()

    def test_browser_keeps_buffering_past_the_direct_stream_timeout(self):
        media = Media("w" * 32, "buffering.webm", "video/webm", 0, 16, 8)
        waiting = Queue()

        def dispatch(action, args, future):
            if action == "media":
                future.set_result(media)
            elif args[1] == 0:
                future.set_result(b"01234567")
            else:
                waiting.put(future)

        server = LocalServer("127.0.0.1", 0, StreamHandler, dispatch)
        self.addCleanup(server.close)
        with patch("mrtor.web.EXTERNAL_PIECE_TIMEOUT", 0.12):
            browser = HTTPConnection(*server.server_address[:2], timeout=2)
            player = HTTPConnection(*server.server_address[:2], timeout=2)
            try:
                browser.request("GET", "/media/" + media.token, headers={"Range": "bytes=0-"})
                response = browser.getresponse()
                self.assertEqual((response.status, response.read(8)), (206, b"01234567"))
                browser_piece = waiting.get(timeout=2)

                player.request("GET", "/play/" + media.token, headers={"Range": "bytes=0-"})
                direct_response = player.getresponse()
                self.assertEqual((direct_response.status, direct_response.read(8)), (206, b"01234567"))
                direct_piece = waiting.get(timeout=2)
                with self.assertRaises(IncompleteRead):
                    direct_response.read()
                self.assertTrue(direct_piece.cancelled())
                browser_done = Event()
                browser_piece.add_done_callback(lambda _: browser_done.set())
                self.assertFalse(browser_done.wait(0.25))
                browser_piece.set_result(b"abcdefgh")
                self.assertEqual(response.read(), b"abcdefgh")
            finally:
                browser.close()
                player.close()

    def test_prefetch_is_bounded_and_preserves_piece_order(self):
        media = Media("b" * 32, "prefetch.webm", "video/webm", 0, 72, 8)
        launched = Queue()

        def dispatch(action, args, future):
            if action == "media":
                future.set_result(media)
            else:
                launched.put((args[1], future))

        server = LocalServer("127.0.0.1", 0, StreamHandler, dispatch)
        self.addCleanup(server.close)
        path = "/media/" + media.token
        self.assertEqual(self.request(server, "HEAD", path)[1]["Content-Length"], "72")
        self.assertTrue(launched.empty())

        connection = HTTPConnection(*server.server_address[:2], timeout=2)
        try:
            connection.request("GET", path, headers={"Range": "bytes=0-71"})
            pending = dict(launched.get(timeout=2) for _ in range(8))
            self.assertEqual(list(pending), list(range(8)))
            self.assertTrue(launched.empty())
            pending.pop(0).set_result(bytes(8))
            response = connection.getresponse()
            self.assertEqual((response.status, response.read(8)), (206, bytes(8)))
            index, future = launched.get(timeout=2)
            self.assertEqual(index, 8)
            pending[index] = future
            for index in reversed(pending):
                pending[index].set_result(bytes([index]) * 8)
            self.assertEqual(response.read(), b"".join(bytes([index]) * 8 for index in range(1, 9)))
        finally:
            connection.close()
