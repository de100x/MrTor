import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from mrtor.threats import scan, lookup, inspect_name
from mrtor.threat_text import TEXT, describe


class ThreatTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.name = "movie.mp4"
        (self.root / self.name).write_bytes(b"sample")

    def test_local(self):
        self.assertEqual(inspect_name("movie.mp4.LNK"), (3, 5))
        self.assertEqual(inspect_name("demo.scr"), (1, 6))
        self.assertEqual(inspect_name("abc\u202eabc.txt"), (3, 5))
        self.assertIsNone(inspect_name("show.s01e02.mkv"))
        (self.root / self.name).write_bytes(b"MZ test header only")
        report = scan(self.root, [self.name], True, None)
        self.assertEqual(report.level, 3)
        for lang in TEXT:
            self.assertIn(self.name, describe(report.findings, lang))
        self.assertEqual(scan(self.root, ["../other"], True, None).level, 2)

    def test_archives(self):
        path = self.root / "archive.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr("a/video.mp4.scr", b"sample")
        self.assertEqual(scan(self.root, [path.name], True, None).level, 3)
        self.assertFalse((self.root / "a").exists())
        with ZipFile(path, "w") as archive:
            archive.writestr("data.txt", b"sample")
        data = bytearray(path.read_bytes())
        data[data.index(b"PK\x01\x02")+8] |= 1
        path.write_bytes(data)
        self.assertEqual(scan(self.root, [path.name], True, None).findings[0][1], 7)
        path.write_bytes(b"broken")
        self.assertEqual(scan(self.root, [path.name], True, None).level, 2)

    def test_defender_failure(self):
        for result in ("Антивирусная проверка недоступна", "Проверка не пройдена. Откройте журнал Microsoft Defender"):
            self.assertEqual(scan(self.root, [self.name], True, lambda *_: result).level, 2)

    @patch("mrtor.threats.HTTPSConnection")
    def test_hash_only(self, connect):
        token = "test-key"*8
        response = connect.return_value.getresponse.return_value
        digest = hashlib.sha256(b"sample").hexdigest()
        response.status = 200
        response.read.return_value = json.dumps({"data": {"id": digest, "attributes": {
            "last_analysis_stats": {"malicious": 3, "suspicious": 1}}}})
        result = lookup(self.root, self.name, token)
        self.assertEqual(result.level, 3)
        connect.return_value.request.assert_called_once_with("GET", "/api/v3/files/"+digest,
                                                            headers={"x-apikey": token})
        self.assertNotIn(token, repr(result))
        for status in (301, 404, 429, 500):
            response.status = status
            self.assertEqual(lookup(self.root, self.name, token).level, 2)
