import json
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from mrtor.updates import (Release, WEBGL_CORE, WEBGL_RUNTIME, _install, stage_release,
                           download_webgl)


def archive(files):
    stream = BytesIO()
    with ZipFile(stream, "w") as out:
        for name, body in files.items():
            out.writestr("MrTor-Portable/" + name, body)
    return stream.getvalue()


class WebGLUpdate(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runtime = self.root / WEBGL_RUNTIME
        self.runtime.mkdir(parents=True)
        self.files = {WEBGL_CORE: b"engine", "resources/test.pak": b"resource"}
        self.pack = archive({"_internal/PySide6/"+k: v for k,v in self.files.items()})
        manifest = {"size": len(self.pack), "sha256": sha256(self.pack).hexdigest(),
                    "files": {k:sha256(v).hexdigest() for k,v in self.files.items()}}
        self.base = archive({"MrTor.exe": b"new", "_internal/python312.dll": b"python",
                             "_internal/webgl-pack.json": json.dumps(manifest)})
        self.release = Release("2.0.1","","https://github.com/de100x/MrTor/releases/download/v2.0.1/base.zip",
                               len(self.base),sha256(self.base).hexdigest())

    def seed(self):
        for name,body in self.files.items():
            path = self.runtime / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(body)
        (self.runtime/"unexpected.dll").touch()

    def stage(self):
        with patch("mrtor.updates._github",return_value=BytesIO(self.base)) as get, patch("mrtor.updates._probe"):
            result = stage_release(self.root,self.release)
            get.assert_called_once()
            return result

    def test_absent_stays_absent(self):
        stage = self.stage()
        self.assertFalse((stage/"webgl-required").exists())
        _install(stage,lambda exe: None)
        self.assertFalse((self.runtime/WEBGL_CORE).exists())

    def test_keep_only_expected_files(self):
        self.seed()
        stage = self.stage()
        self.assertFalse((stage/"webgl-required").exists())
        _install(stage,lambda exe: None)
        for name,body in self.files.items():
            self.assertEqual((self.runtime/name).read_bytes(),body)
        self.assertFalse((self.runtime/"unexpected.dll").exists())

    def test_legacy_helper_and_rollback(self):
        stage = self.stage()
        self.seed()
        def fail(exe):
            self.assertEqual((self.runtime/WEBGL_CORE).read_bytes(),b"engine")
            raise OSError("probe")
        with self.assertRaisesRegex(OSError,"probe"):
            _install(stage,fail)
        self.assertTrue((self.runtime/"unexpected.dll").exists())
        self.assertEqual((self.runtime/WEBGL_CORE).read_bytes(),b"engine")

    def test_incompatible_requires_consent_and_matching_zip(self):
        self.seed()
        (self.runtime/WEBGL_CORE).write_bytes(b"old")
        stage = self.stage()
        self.assertTrue((stage/"webgl-required").exists())
        self.assertEqual((self.runtime/WEBGL_CORE).read_bytes(),b"old")
        with patch("mrtor.updates._github",return_value=BytesIO(self.pack)) as get:
            download_webgl(stage,self.release)
            self.assertTrue(get.call_args.args[0].endswith("/MrTor-WebGL-2.0.1-Windows-x64.zip"))
        _install(stage,lambda exe: None)
        self.assertEqual((self.runtime/WEBGL_CORE).read_bytes(),b"engine")

    def test_corruption_stops_update(self):
        self.seed()
        (self.runtime/"resources/test.pak").unlink()
        stage = self.stage()
        with patch("mrtor.updates._github",return_value=BytesIO(b"X"+self.pack[1:])):
            with self.assertRaisesRegex(ValueError,"SHA-256"):
                download_webgl(stage,self.release)
        self.assertFalse(stage.exists())
        self.assertEqual((self.runtime/WEBGL_CORE).read_bytes(),b"engine")

