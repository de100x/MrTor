from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from zipfile import ZipFile

from mrtor.updates import MAX_ARCHIVE, MAX_MANIFEST, UPDATE_MANIFEST, Release, _extract, _install, _trusted, backup_profile, check_release, parse_manifest, stage_release


class PortableUpdateTests(unittest.TestCase):
    def test_certificate_time_hint(self):
        from ssl import SSLCertVerificationError
        from urllib.error import URLError
        from mrtor.update_dialog import update_error_text
        error = SSLCertVerificationError(1, "certificate is not yet valid")
        error.verify_code = 9
        self.assertIn("Windows", update_error_text(URLError(error)))
        self.assertIn("Windows", update_error_text(error))
        error.verify_code = 20
        self.assertEqual(update_error_text(error), str(error))

    repo = "de100x/MrTor"
    base = "https://github.com/de100x/MrTor/releases"

    def test_selects_newer_release_with_verifiable_archive(self):
        filename = "MrTor-1.10.0-Windows-x64-Portable.zip"
        manifest = {"version": "1.10.0", "size": 20, "sha256": "a" * 64}
        result = parse_manifest(manifest, self.repo, "1.9.9")
        self.assertEqual(result, Release("1.10.0", f"{self.base}/tag/v1.10.0", f"{self.base}/download/v1.10.0/{filename}",
                                         20, "a" * 64))
        self.assertIsNone(parse_manifest(manifest, self.repo, "1.10.0"))
        self.assertIsNone(parse_manifest(manifest, self.repo, "1.11.0"))
        for invalid in (dict(manifest, sha256=None), dict(manifest, size=True), dict(manifest, version="../1.10.0")):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Некорректные данные"):
                parse_manifest(invalid, self.repo, "1.0.0")

    def test_manifest_size_boundaries(self):
        valid = {"version": "1.10.0", "size": 20, "sha256": "a" * 64}
        for size in (-1, 0, MAX_ARCHIVE + 1):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "Некорректные данные"):
                parse_manifest(dict(valid, size=size), self.repo, "1.9.9")
        result = parse_manifest(dict(valid, size=MAX_ARCHIVE), self.repo, "1.9.9")
        self.assertEqual(result.size, MAX_ARCHIVE)

    def test_manifest_digest_must_be_64_lowercase_hex_digits(self):
        valid = {"version": "1.10.0", "size": 20, "sha256": "a" * 64}
        for digest in ("a" * 63, "a" * 65, "g" * 64, "A" * 64, ""):
            with self.subTest(digest=digest), self.assertRaisesRegex(ValueError, "Некорректные данные"):
                parse_manifest(dict(valid, sha256=digest), self.repo, "1.9.9")

    def test_release_check_uses_public_download_when_rest_api_is_rate_limited(self):
        from mrtor import __version__
        major, minor, patch_number = map(int, __version__.split("."))
        next_version = f"{major}.{minor}.{patch_number + 1}"
        manifest = {"version": next_version, "size": 20, "sha256": "a" * 64}
        url = f"{self.base}/latest/download/{UPDATE_MANIFEST}"

        def github(request, accept):
            if request.startswith("https://api.github.com/"):
                raise HTTPError(request, 403, "rate limit exceeded", {}, None)
            self.assertEqual((request, accept), (url, "application/octet-stream"))
            return BytesIO(json.dumps(manifest).encode("utf-8"))

        with patch("mrtor.updates._github", side_effect=github) as request:
            self.assertEqual(check_release(self.repo).version, next_version)
        request.assert_called_once_with(url, "application/octet-stream")

    def test_invalid_update_repositories_fail_before_any_request(self):
        invalid_repositories = ("", "/MrTor", "de100x/MrTor/extra", "https://github.com/de100x/MrTor")
        for repository in invalid_repositories:
            with self.subTest(repository=repository), patch(
                    "mrtor.updates._github", side_effect=AssertionError("unexpected update request")) as request:
                with self.assertRaises(ValueError):
                    check_release(repository)
                request.assert_not_called()

    def test_update_urls_must_be_plain_https_github_addresses(self):
        path = "/de100x/MrTor/releases"
        for url in (f"https://github.com{path}", f"https://github.com:443{path}"):
            with self.subTest(url=url):
                _trusted(url)
        for url in (f"http://github.com{path}", f"https://github.com.example.org{path}",
                    f"https://user@github.com{path}", f"https://user:secret@github.com{path}",
                    f"https://github.com:8443{path}"):
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, "не принадлежит GitHub"):
                _trusted(url)

    def test_check_reports_unavailable_or_invalid_public_metadata(self):
        for code, expected in ((404, "отсутствует файл"), (403, "ограничил доступ"), (429, "ограничил доступ")):
            with self.subTest(code=code), patch("mrtor.updates._github", side_effect=HTTPError("", code, "", {}, None)):
                with self.assertRaisesRegex(ValueError, expected):
                    check_release(self.repo)
        for payload, expected in ((b"x" * (MAX_MANIFEST + 1), "слишком велик"), (b"<html>", "Некорректные данные")):
            with self.subTest(expected=expected), patch("mrtor.updates._github", return_value=BytesIO(payload)):
                with self.assertRaisesRegex(ValueError, expected):
                    check_release(self.repo)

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
