from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import libtorrent as lt

from mrtor.config import Category, Settings, TagLimit
from mrtor.engine import Engine
from mrtor.ip_filter import load_ranges
from mrtor.postprocess import Completion
from mrtor.torrent_creator import TorrentOptions, create_torrent
from test_client import LOCAL, wait_until


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        Path(".runtime").mkdir(exist_ok=True)
        temp = TemporaryDirectory(dir=".runtime")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.engines = []
        self.addCleanup(self.close_engines)

    def engine(self, name):
        engine = Engine(self.root / name, lambda _: None, LOCAL)
        self.engines.append(engine)
        return engine

    def close_engines(self):
        while self.engines:
            engine = self.engines.pop()
            engine.begin_shutdown()

            def idle():
                engine.read_alerts()
                return not (engine.pending_resume or engine.moves_in_progress or engine.renaming)

            try:
                wait_until(idle, 5)
            finally:
                engine.close()

    def fixture(self, name, files, version="v1", piece=16 * 1024, **options):
        folder = self.root / name
        folder.mkdir()
        for filename, data in files.items():
            path = folder / filename
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        output = self.root / f"{name}.torrent"
        create_torrent(TorrentOptions(folder, version=version, piece_size=piece, **options), output)
        return folder, output.read_bytes()

    def test_create_private_aligned_v1_with_trackers_and_web_seed(self):
        _, payload = self.fixture("demo", {"a.bin": b"x" * 17, "b.bin": b"y" * 19}, align=True, private=True,
                                  trackers=("udp://tracker.example:8080/announce", "https://t.example/announce"),
                                  web_seeds=("https://files.example/",))
        info = lt.torrent_info(payload)
        self.assertTrue(info.priv())
        self.assertTrue(info.info_hashes().has_v1())
        self.assertFalse(info.info_hashes().has_v2())
        files = info.files()
        self.assertTrue(any(files.file_flags(index) & lt.file_storage.flag_pad_file for index in range(files.num_files())))
        for index in range(files.num_files()):
            if not files.file_flags(index) & lt.file_storage.flag_pad_file:
                self.assertEqual(files.file_offset(index) % 16384, 0)
        decoded = lt.bdecode(payload)
        self.assertEqual(len(decoded[b"announce-list"]), 2)
        self.assertEqual(decoded[b"url-list"], b"https://files.example/")

    def test_seed_goals_use_ratio_and_elapsed_time(self):
        folder, payload = self.fixture("seed", {"a.bin": b"x" * 50_000})
        engine = self.engine("seed-profile")
        engine.apply(Settings(categories=[Category("demo", ratio_limit=2, seed_action="super")],
                              tags=[TagLimit("time", seed_minutes=3)]))
        key, _ = engine.add(payload, path=str(folder.parent), category="demo", tags=("time",))
        wait_until(lambda: engine.update()[0].state == "seeding")
        record = engine.records[key]
        status = SimpleNamespace(is_finished=True, is_seeding=True, super_seeding=False, all_time_download=0,
                                 total_wanted=50_000, all_time_upload=100_000, seeding_duration=timedelta(seconds=30))
        self.assertTrue(engine._apply_seed_goal(record, status, {"time": engine.settings.tags[0]}))
        wait_until(lambda: engine.handles[key].status().super_seeding)
        status.super_seeding = True
        status.seeding_duration = timedelta(minutes=3)
        self.assertFalse(engine._apply_seed_goal(record, status, {"time": engine.settings.tags[0]}))
        self.assertTrue(engine.store.transfers()[0].stopped)
        wait_until(lambda: not engine.handles[key].status().super_seeding)

    def test_filter_formats_and_manual_ban_persistence(self):
        filter_path = self.root / "ipfilter.dat"
        filter_path.write_text("# filter\n010.000.000.001 - 010.000.000.003 , 100 , test\n"
                               "10.0.0.4 - 10.0.0.5 , 150 , allow\n"
                               "company: subdivision:10.0.0.3-10.0.0.4\n", encoding="utf-8")
        self.assertEqual(load_ranges(filter_path), (("10.0.0.1", "10.0.0.4"),))
        engine = self.engine("filter-profile")
        engine.apply(Settings(ip_filter_path=str(filter_path)))
        engine.ban_peer("2001:db8::1")
        self.assertEqual(engine.store.settings().blocked_peers, "2001:db8::1")
        self.close_engines()
        engine = self.engine("filter-profile")
        self.assertEqual(engine.settings.blocked_peers, "2001:db8::1")
        self.assertEqual(engine.ip_ranges, (("10.0.0.1", "10.0.0.4"),))

    def test_completion_template_renames_and_restores_storage(self):
        folder, payload = self.fixture("show", {"clip.bin": b"x" * 50_000, "subtitles.srt": b"z" * 100})
        dest = self.root / "completed"
        engine = self.engine("finish-profile")
        engine.apply(Settings(completed_path=str(dest), categories=[Category("shows", finish_folder="{category}")]))
        completion = Completion("The show S02E03", "feed.example", "{category}/{rss_source}/S{season}", "E{episode}-{stem}")
        key, _ = engine.add(payload, path=str(folder.parent), category="shows", completion=completion)
        final = dest / "shows" / "feed.example" / "S02" / "show"

        def renamed():
            engine.update()
            return len(engine.records[key].completion.renamed) == 2

        wait_until(renamed)
        self.assertEqual((final / "E03-clip.bin").read_bytes(), b"x" * 50_000)
        self.assertTrue((final / "E03-subtitles.srt").exists())
        self.assertFalse((folder / "clip.bin").exists())
        self.close_engines()
        engine = self.engine("finish-profile")
        wait_until(lambda: engine.update()[0].state == "seeding")
        self.assertEqual({Path(item[1]).name for item in engine.details(key, "files")},
                         {"E03-clip.bin", "E03-subtitles.srt"})

    def test_manual_ban_blocks_peer_until_lifted(self):
        _, payload = self.fixture("network-source", {"test.bin": b"t" * 91_001}, private=True)
        sender = self.engine("sender")
        receiver = self.engine("receiver")
        sender.add(payload, path=str(self.root))
        target = self.root / "download"
        key, _ = receiver.add(payload, path=str(target))
        wait_until(lambda: sender.update()[0].state == "seeding")
        wait_until(lambda: receiver.update()[0].state == "downloading")
        receiver.ban_peer("127.0.0.1")
        handle = receiver.handles[key]
        peer = "127.0.0.1", sender.session.listen_port()
        handle.connect_peer(peer)
        with self.assertRaises(AssertionError):
            wait_until(lambda: (sender.update() and receiver.update()[0].progress > 0), 0.6)
        receiver.apply(Settings(blocked_peers=""))
        handle.connect_peer(peer)
        wait_until(lambda: sender.update() and receiver.update()[0].state == "seeding")
        self.assertEqual((target / "network-source" / "test.bin").read_bytes(), b"t" * 91_001)

    def test_swarm_merge_verifies_v1_and_v2_pieces(self):
        good = bytes(range(251)) * 300
        for version in ("v1", "v2", "hybrid"):
            with self.subTest(version=version):
                base = self.root / (version + "-donors")
                base.mkdir()
                _, wrong_torrent = self.fixture(version + "-wrong", {"match.bin": b"!" * len(good)})
                _, right_torrent = self.fixture(version + "-right", {"match.bin": good})
                _, target_torrent = self.fixture(version + "-target", {"match.bin": good}, version=version,
                                                 piece=32 * 1024)
                engine = self.engine(version + "-merge")
                for payload in (wrong_torrent, right_torrent):
                    engine.add(payload, path=str(self.root))
                same, _ = engine.add(target_torrent, path=str(base))
                wait_until(lambda: sum(row.state == "seeding" for row in engine.update()) == 2)
                wait_until(lambda: next(row for row in engine.update() if row.key == same).state == "downloading")
                engine.start_merge(same)
                wait_until(lambda: engine.merge_job is None or (engine.update() and engine.merge_job is None))
                paths = [base / item[1] for item in engine.details(same, "files")]
                self.assertEqual([path.read_bytes() for path in paths], [good])
                wait_until(lambda: next(row for row in engine.update() if row.key == same).state == "seeding")
