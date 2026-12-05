from dataclasses import replace
import os
from pathlib import Path
from struct import pack
import sys
from tempfile import TemporaryDirectory
import unittest

import libtorrent as lt

from mrtor.config import SearchPlugin, Settings
from mrtor.engine import Engine
from mrtor.migration import _all_bits, read_foreign_profile
from mrtor.network_mode import Connection, speed_policy
from mrtor.plugins import download_plugin, search_plugin
from test_client import LOCAL, torrent, wait_until


class StrategyTest(unittest.TestCase):
    def setUp(self):
        Path(".runtime").mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=".runtime")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def _engine(self, name):
        engine = Engine(self.root / name, lambda _: None, LOCAL)
        self.addCleanup(engine.close)
        self.addCleanup(engine.begin_shutdown)
        return engine

    def test_nova_plugin_search_categories_and_download_hook(self):
        payload, _ = torrent(self.root, "fixture.bin")
        path = self.root / "fixture.py"
        path.write_text(
            "from urllib.parse import unquote_plus\n"
            "from pathlib import Path\n"
            "from novaprinter import prettyPrinter\n"
            "class fixture:\n"
            "  supported_categories = {'books': 'Books'}\n"
            "  def search(self, query, cat='all'):\n"
            "    prettyPrinter(dict(name=unquote_plus(query) + ' – ' + cat, link='https://example.test/a',\n"
            "                       size='1.5 MiB', seeds=9, leech=0, engine_url='https://example.test'))\n"
            "  def download_torrent(self, link):\n"
            f"    Path('out file.torrent').write_bytes({payload!r})\n"
            "    print(str(Path('out file.torrent').resolve()) + ' ' + link)\n",
            encoding="utf-8")
        source = SearchPlugin("Example", str(path), True)
        row, = search_plugin(source, "Книга & текст", "books")
        self.assertEqual((row.title, row.size, row.seeds, row.plugin),
                         ("Книга & текст – books", 1572864, 9, "Example"))
        self.assertEqual(search_plugin(source, "unsupported", "music"), [])
        self.assertEqual(download_plugin(source, row.link), payload)
        self.assertEqual(search_plugin(replace(source, python=sys.executable), "Книга & текст", "books"), [row])

    def test_metered_pause_and_vpn_limits_preserve_user_pause(self):
        payload, _ = torrent(self.root, "network.bin")
        engine = self._engine("modes")
        one, _ = engine.add(payload, path=str(self.root / "incomplete"))
        second, _ = engine.add(torrent(self.root, "stopped.bin")[0], stopped=True, path=str(self.root / "incomplete"))
        settings = Settings(network_mode="auto", metered_pause=True, metered_down=100, vpn_down=70, vpn_up=20)
        engine.apply(settings)
        engine.connection = Connection(metered=True, vpn=True)
        engine.update()
        self.assertEqual(speed_policy(settings, engine.connection, None), (False, 70, 20, "metered", True))
        self.assertFalse(engine.active)
        self.assertFalse(engine.records[one].stopped)
        engine.connection = Connection(vpn=True)
        wait_until(lambda: engine.update() and one in engine.active)
        self.assertEqual(engine.applied_speed, (False, 70, 20, "vpn", False))
        self.assertTrue(engine.records[second].stopped)

    def test_adopt_fastresume_and_transmission_progress(self):
        bitmap = b"\x1f\xff\xfe"
        self.assertTrue(_all_bits(bitmap, 3, 23))
        self.assertFalse(_all_bits(bitmap, 2, 23))
        self.assertFalse(_all_bits(bitmap, 3, 24))
        self.assertTrue(_all_bits(True, 0, 10**9))
        payload, original = torrent(self.root, "restore.bin", length=91_001)
        ti = lt.torrent_info(payload)
        qb = self.root / "BT_backup"
        qb.mkdir()
        backup = qb / str(ti.info_hashes().v1)
        backup.with_suffix(".torrent").write_bytes(payload)
        params = lt.add_torrent_params()
        params.ti = ti
        params.info_hashes = ti.info_hashes()
        params.save_path = str(self.root)
        params.have_pieces = [True] * ti.num_pieces()
        resume = lt.bdecode(lt.write_resume_data_buf(params))
        resume.update({b"qBt-category": b"archive", b"qBt-tags": [b"tag1", b"tag2"]})
        backup.with_suffix(".fastresume").write_bytes(lt.bencode(resume))
        profile = self.root / "transmission"
        (profile / "resume").mkdir(parents=True)
        (profile / "torrents").mkdir()
        name = f"restore.{str(ti.info_hashes().v1)[:16]}"
        (profile / "torrents" / (name + ".torrent")).write_bytes(payload)
        tr_resume = profile / "resume" / (name + ".resume")
        media = self.root / "restore.bin"
        mtime = int(media.stat().st_mtime)
        meta = {b"destination": os.fsencode(self.root), b"group": b"archive", b"labels": [b"label"],
                b"progress": {b"pieces": b"all", b"blocks": b"all", b"mtimes": [mtime]}}
        tr_resume.write_bytes(lt.bencode(meta))
        for kind, source, tags in (("qbittorrent", qb, ["tag1", "tag2"]), ("transmission", profile, ["label"])):
            with self.subTest(kind=kind):
                parsed, failures = read_foreign_profile(kind, source)
                self.assertEqual(failures, [])
                (record, eligible), = parsed
                self.assertTrue(eligible)
                self.assertEqual(record.tags, tags)
                self.assertEqual(record.category, "archive")
                engine = self._engine(kind)
                self.assertEqual(engine.import_records([record], foreign=True), (1, 0, []))
                self.assertTrue(engine.records[record.key].stopped)
                self.assertEqual(engine.settings.category("archive").name, "archive")
                wait_until(lambda: engine.handles[record.key].status().is_seeding, timeout=4)
                engine.change(record.key, "resume")
                wait_until(lambda: engine.update()[0].state == "seeding")
                self.assertEqual(media.read_bytes(), original)
        meta[b"progress"][b"mtimes"] = [mtime - 60]
        tr_resume.write_bytes(lt.bencode(meta))
        parsed, _ = read_foreign_profile("transmission", profile)
        record, eligible = parsed[0]
        self.assertFalse(eligible)
        self.assertFalse(any(lt.read_resume_data(record.resume).have_pieces))

    def test_native_player_decodes_video_over_verified_piece_stream(self):
        from PySide6.QtWidgets import QApplication

        from mrtor.media_dialog import MediaDialog
        from mrtor.storage import Storage
        from mrtor.worker import Worker

        def chunk(tag, data):
            return tag + pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")

        width, height, frames = 32, 24, 6
        picture = b"\x00\x40\xff" * width * height
        avih = pack("<14I", 200000, len(picture) * 5, 0, 0, frames, 0, 1, len(picture), width, height, 0, 0, 0, 0)
        strh = pack("<4s4sIHH8I4h", b"vids", b"DIB ", 0, 0, 0, 0, 1, 5, 0, frames, len(picture),
                   0xffffffff, 0, 0, 0, width, height)
        strf = pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(picture), 0, 0, 0, 0)
        headers = chunk(b"LIST", b"hdrl" + chunk(b"avih", avih)
                        + chunk(b"LIST", b"strl" + chunk(b"strh", strh) + chunk(b"strf", strf)))
        body = chunk(b"LIST", b"movi" + chunk(b"00db", picture) * frames)
        data = chunk(b"RIFF", b"AVI " + headers + body)
        original = self.root / "source" / "preview"
        original.mkdir(parents=True)
        (original / "fixture.avi").write_bytes(data)
        unfinished = b"x" * 50_000
        (original / "unavailable.bin").write_bytes(unfinished)
        downloads = self.root / "downloads"
        (downloads / "preview").mkdir(parents=True)
        (downloads / "preview" / "fixture.avi").write_bytes(data)
        storage = lt.file_storage()
        storage.add_file("preview/fixture.avi", len(data))
        storage.add_file("preview/unavailable.bin", len(unfinished))
        builder = lt.create_torrent(storage, 16384, lt.create_torrent.v1_only | lt.create_torrent.canonical_files)
        builder.set_priv(True)
        lt.set_piece_hashes(builder, str(original.parent))
        payload = bytes(lt.bencode(builder.generate()))
        app = QApplication.instance() or QApplication(["Media test", "-platform", "offscreen"])
        profile = self.root / "media-profile"
        store = Storage(profile)
        store.save_settings(Settings(download_path=str(downloads), port=0, dht=False, upnp=False,
                                     natpmp=False, listen_ipv6=False, tray=False))
        store.close()
        worker = Worker(profile)
        worker.start()
        dialog = MediaDialog(None)
        decoded = []
        dialog.player.videoSink().videoFrameChanged.connect(lambda frame: decoded.append(frame.size()) if frame.isValid() else None)
        worker.playback_url.connect(dialog.play_stream)
        try:
            key, _ = worker.engine.add(payload)
            media_index, = (item[0] for item in worker.engine.details(key, "files")
                            if Path(item[1]).name == "fixture.avi")
            wait_until(lambda: worker.engine.update()[0].state == "downloading"
                       and worker.engine.handles[key].have_piece(0))
            worker.command("playback", (key, media_index))
            wait_until(lambda: app.processEvents() or decoded, timeout=9)
            self.assertEqual((decoded[0].width(), decoded[0].height()), (width, height))
            self.assertLess(worker.engine.handles[key].status().progress, 1)
        finally:
            dialog.close()
            worker.shutdown()
            wait_until(lambda: app.processEvents() or worker.engine is None, timeout=4)
