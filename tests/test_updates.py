from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from mrtor.updates import Release, _extract, _install, backup_profile, parse_release, stage_release


class PortableUpdateTests(unittest.TestCase):
    repo = "de100x/MrTor"
    base = "https://github.com/de100x/MrTor/releases"

    def test_selects_stable_newer_release_with_verified_asset(self):
        filename = "MrTor-1.10.0-Windows-x64-Portable.zip"
        asset = {"name": filename, "state": "uploaded", "size": 20, "digest": "sha256:" + "a" * 64,
                 "browser_download_url": f"{self.base}/download/v1.10.0/{filename}"}
        release = {"tag_name": "v1.10.0", "draft": False, "prerelease": False, "assets": [asset]}

        result = parse_release(release, self.repo, "1.9.9")
        self.assertEqual((result.version, result.digest, result.page), ("1.10.0", "a" * 64, f"{self.base}/tag/v1.10.0"))
        self.assertIsNone(parse_release(release, self.repo, "1.10.0"))
        self.assertIsNone(parse_release(dict(release, draft=True), self.repo, "1.0.0"))
        with self.assertRaises(ValueError):
            parse_release(dict(release, assets=[dict(asset, digest=None)]), self.repo, "1.0.0")
        with self.assertRaises(ValueError):
            parse_release(dict(release, assets=[dict(asset, browser_download_url="https://example.org/")]), self.repo, "1.0.0")

    def test_rejects_archive_entries_that_can_overwrite_profile_or_escape_stage(self):
        bad_paths = ("MrTor-Portable/Data/mrtor.db", "MrTor-Portable/_internal/../../Data/test",
                     "MrTor-Portable/_internal/test:stream", "MrTor-Portable/_internal/CON.txt")
        with TemporaryDirectory() as directory:
            target = Path(directory)
            for path in bad_paths:
                with self.subTest(path=path):
                    archive = BytesIO()
                    with ZipFile(archive, "w") as package:
                        package.writestr(path, b"unsafe")
                    with self.assertRaisesRegex(ValueError, "Недопустимый путь"):
                        _extract(archive, target)
                    self.assertEqual(list(target.iterdir()), [])

    def test_refuses_wrong_checksum_before_launching_staged_executable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            payload = b"corrupted"
            release = Release("1.0.1", "", "", len(payload), sha256(b"different").hexdigest())
            with patch("mrtor.updates._github", return_value=BytesIO(payload)), patch("mrtor.updates._probe") as probe:
                with self.assertRaisesRegex(ValueError, "Контрольная сумма"):
                    stage_release(root, release)
            probe.assert_not_called()
            self.assertEqual(list(root.iterdir()), [])

    def test_failed_install_restores_program_without_touching_profile(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / ".mrtor-update-12345678"
            replacement = stage / "replacement"
            (replacement / "_internal").mkdir(parents=True)
            (replacement / "MrTor.exe").write_bytes(b"new")
            (replacement / "_internal" / "new.dll").touch()
            (root / "MrTor.exe").write_bytes(b"old")
            (root / "_internal").mkdir()
            (root / "_internal" / "old.dll").touch()
            (root / "Data").mkdir()
            (root / "Data" / "mr.db").write_bytes(b"profile")

            def reject(executable):
                self.assertEqual(executable.read_bytes(), b"new")
                raise OSError("Startup failed")

            with self.assertRaisesRegex(OSError, "Startup failed"):
                _install(stage, reject)
            self.assertEqual((root / "MrTor.exe").read_bytes(), b"old")
            self.assertTrue((root / "_internal" / "old.dll").exists())
            self.assertEqual((root / "Data" / "mr.db").read_bytes(), b"profile")

    def test_backup_copies_committed_wal_state(self):
        with TemporaryDirectory() as directory:
            profile = Path(directory) / "Профиль пользователя"
            profile.mkdir()
            database = "mrtor.sqlite3"
            stage = Path(".mrtor-update-12345678")
            source = sqlite3.connect(profile / database)
            try:
                source.execute("PRAGMA journal_mode=WAL")
                source.execute("CREATE TABLE transfers (resume BLOB, paused INTEGER)")
                source.execute("INSERT INTO transfers VALUES (?, ?)", (b"partial torrent data", 1))
                source.commit()
                backup_profile(profile, database, stage)
            finally:
                source.close()
            backup = sqlite3.connect(profile / "Backups" / "MrTor-before-12345678.sqlite3")
            try:
                self.assertEqual(backup.execute("SELECT * FROM transfers").fetchone(), (b"partial torrent data", 1))
            finally:
                backup.close()
