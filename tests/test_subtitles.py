from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx

from mrtor import subtitles as sub


class SubtitleTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name) / "personal.mkv"
        self.video.write_bytes(b"\1" + bytes(131070) + b"\2")

    def test_hash_and_priority(self):
        self.assertEqual(sub.moviehash(self.video), "0200000000020001")
        self.assertEqual(sub.languages(" RU, en,ru,pt-BR"), ["ru", "en", "pt-br"])
        with self.assertRaises(ValueError):
            sub.languages("../en")
        self.assertIsNone(sub.select([{"attributes": {"language": "en", "files": [{"file_id": 1}]}}], ["en"]))

    def test_existing_file(self):
        path = sub.save(self.video, "en", b"mine")
        with self.assertRaises(FileExistsError):
            sub.save(self.video, "en", b"new")
        self.assertEqual(path.read_bytes(), b"mine")

    @patch("mrtor.subtitles.unlock", return_value=("key", "user", "password"))
    def test_api(self, _):
        link = "https://dl.opensubtitles.org/a"
        data = b"1\n00:00:00,000 --> 00:00:01,000\nHello\n"

        def handler(req):
            self.assertNotIn("personal", str(req.url))
            if req.url.host == "dl.opensubtitles.org":
                self.assertNotIn("Authorization", req.headers)
                self.assertNotIn("Api-Key", req.headers)
                return httpx.Response(200, content=data)
            if req.url.path.endswith("/login"):
                return httpx.Response(200, json={"token": "abc"})
            if req.url.path.endswith("/download"):
                self.assertEqual(req.headers["Authorization"], "Bearer abc")
                self.assertEqual(sub.json.loads(req.content)["file_id"], 2)
                return httpx.Response(200, json={"link": link})
            rows = [{"attributes": {"language": code, "moviehash_match": True, "files": [{"file_id": i}]}}
                    for i, code in enumerate(("en", "ru"), 1)]
            return httpx.Response(200, json={"data": rows})

        def run():
            return sub.fetch(self.video, ["ru", "en"], "", lambda: True,
                             lambda **kw: httpx.Client(transport=httpx.MockTransport(handler), **kw))
        self.assertEqual(run(), ("ru", data))
        data = b"<html>not subtitles</html>"
        with self.assertRaises(ValueError):
            run()
        link = "https://opensubtitles.com.example.org/a"
        with self.assertRaises(ValueError):
            run()
