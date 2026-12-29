from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from mrtor.config import Settings
from mrtor.download_sources import Choice, resolve, supported, check_public
from mrtor.external_download import Job


class SourceTest(unittest.TestCase):
    def test_https_redirect_keeps_hostname_and_uses_verified_addresses(self):
        requests = []

        def handler(request):
            requests.append((request.url.host, request.headers["host"], request.extensions["sni_hostname"]))
            self.assertNotIn("cookie", request.headers)
            if len(requests) == 1:
                return httpx.Response(302, headers={"location": "https://cdn.example.org/item", "set-cookie": "id=123"})
            return httpx.Response(200, json={"files": []})

        job = Job("Internet Archive", "https://example.org")
        with httpx.Client(transport=httpx.MockTransport(handler)) as job.client, patch(
                "mrtor.download_sources.check_public", side_effect=[["8.8.8.8"], ["1.1.1.1"]]):
            self.assertEqual(job.metadata(job.url), {"files": []})
        self.assertEqual(requests, [("8.8.8.8", "example.org", "example.org"),
                                    ("1.1.1.1", "cdn.example.org", "cdn.example.org")])

    def test_validation(self):
        for name in ("../file.mp4", "sub/file.mp4", "run.exe", "CON.txt", "a\u202eb.mp4", "film.mp4:bad"):
            self.assertFalse(supported(Choice(name, "https://example.org/a")))
        for url in ("http://example.org", "https://127.0.0.1", "https://[::1]", "https://user@example.com"):
            with self.assertRaises(ValueError):
                check_public(url)

    @patch("mrtor.download_sources.check_public")
    def test_providers(self, _):
        job = Job("Internet Archive", "https://archive.org/details/test")
        job.metadata = Mock(return_value={"files": [{"name": "a b.mp4", "size": "32"},
                             {"name": "private.mp4", "private": "true"}, {"name": "hidden.exe"}]})
        files = resolve(job.source, job.url, job)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].url, "https://archive.org/download/test/a%20b.mp4")
        video = {"name": "Series", "downloadEnabled": False, "streamingPlaylists": [{"files": [
            {"fileDownloadUrl": "/a.mp4", "resolution": {"label": "720p"}, "size": 99}]}]}
        job.metadata.return_value = video
        url = "https://example.org/w/x"
        self.assertEqual(resolve("PeerTube", url, job), [])
        video["downloadEnabled"] = True
        self.assertEqual(resolve("PeerTube", url, job), [Choice("Series 720p.mp4", "https://example.org/a.mp4", 99, "720p")])

    @patch("mrtor.download_sources.check_public")
    @patch("mrtor.download_sources.invoke")
    def test_plugins(self, invoke, _):
        url = "https://example.org/video"
        job = Job("yt-dlp", url, "test.exe")
        fmt = dict(url=url, protocol="https", ext="mp4")
        invoke.return_value = {"title": "demo", "formats": [fmt, dict(fmt, url=url+"2", has_drm=True),
                               dict(fmt, url=url+"3", protocol="m3u8_native")]}
        self.assertEqual(resolve("yt-dlp", url, job), [Choice("demo.mp4", url)])
        self.assertIn("--skip-download", invoke.call_args.args[1])
        invoke.return_value = {"version": 1, "files": [{"name": "test.pdf", "url": url}]}
        self.assertEqual(resolve("MrTor JSON v1", url, job), [Choice("test.pdf", url)])
        self.assertEqual(invoke.call_args.args[1], ["--mrtor-resolve", url])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        pool = ThreadPoolExecutor(1)
        self.addCleanup(pool.shutdown)
        self.engine = SimpleNamespace(settings=Settings(), quota_usage=(0, 0), executor=pool,
                                      network_paused=False, quota_paused=False, applied_speed=None,
                                      store=Mock(), traffic=SimpleNamespace(external_bytes=0), _check_paths=Mock())

    def download(self, data, **kw):
        url = "https://example.org/a"
        job = Job("Internet Archive", url, choice=Choice("a.txt", url, **kw), folder=str(self.folder))
        client = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=data)))
        with patch("mrtor.download_sources.check_public", return_value=["8.8.8.8"]), patch("mrtor.external_download.httpx.Client", return_value=client):
            job.start(self.engine)
            job.future.exception(timeout=4)
            job.poll(self.engine)
        self.assertTrue(job.done)
        return job

    def test_verified_and_no_overwrite(self):
        data = b"public domain"
        job = self.download(data, digest=sha1(data).hexdigest())
        self.assertEqual(job.result.read_bytes(), data)
        self.assertEqual(self.engine.traffic.external_bytes, len(data))
        self.assertEqual(self.download(b"new").error, "exists")
        self.assertEqual(job.result.read_bytes(), data)
        self.assertEqual(list(self.folder.iterdir()), [job.result])

    def test_fail_closed(self):
        self.assertEqual(self.download(b"bad", size=20).error, "failed")
        self.assertEqual(self.download(b"bad", digest="0"*40).error, "failed")
        self.assertEqual(self.download(b"MZpayload").error, "blocked")
        self.engine.settings.daily_mib = 1
        self.engine.quota_usage = (1048575, 0)
        self.assertEqual(self.download(b"too big").error, "cancel")
        self.engine.settings.vpn_interface = "vpn"
        self.assertEqual(self.download(b"a").error, "cancel")
        self.assertEqual(list(self.folder.iterdir()), [])
