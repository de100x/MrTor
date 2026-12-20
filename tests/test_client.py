import random
import shutil
import socket
import tempfile
import time
import unittest
from dataclasses import replace
from concurrent.futures import Future
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from types import SimpleNamespace
from unittest.mock import patch

import libtorrent as lt

from mrtor.automation import parse_feed
from mrtor.config import Category, Feed, Rule, Settings, TagLimit, Watch
from mrtor.engine import Engine
from mrtor.storage import DATABASE, LEGACY_DATABASE


LOCAL = {"listen_interfaces": "127.0.0.1:0", "enable_dht": False, "enable_lsd": False,
         "enable_upnp": False, "enable_natpmp": False}


def torrent(directory, name, flags=lt.create_torrent.v1_only, length=640_741):
    data = random.Random(42).randbytes(length)
    (directory / name).write_bytes(data)
    files = lt.file_storage()
    files.add_file(name, len(data))
    creator = lt.create_torrent(files, 16 * 1024, flags)
    lt.set_piece_hashes(creator, str(directory))
    return bytes(lt.bencode(creator.generate())), data


def wait_until(action, timeout=12):
    expires = time.monotonic() + timeout
    while time.monotonic() < expires:
        value = action()
        if value:
            return value
        time.sleep(0.05)
    raise AssertionError("Timed out")


class ClientTest(unittest.TestCase):
    def setUp(self):
        workspace = Path(".runtime")
        workspace.mkdir(exist_ok=True)
        location = tempfile.TemporaryDirectory(dir=workspace)
        self.addCleanup(location.cleanup)
        self.root = Path(location.name).resolve()
        self.seed_path = self.root / "seed"
        self.seed_path.mkdir()
        self.download = self.root / "download"
        self.notices = []
        self.live = []
        self.addCleanup(self.close_engines)

    def open_engine(self, name, overrides=LOCAL):
        engine = Engine(self.root / name, self.notices.append, overrides)
        self.live.append(engine)
        return engine

    def close_engines(self):
        while self.live:
            engine = self.live.pop()
            try:
                engine.begin_shutdown()

                def saved():
                    engine.read_alerts()
                    return not (engine.pending_resume or engine.file_deletions)

                wait_until(saved, 4)
            finally:
                engine.close()

    def test_rss_revision_reuses_verified_data(self):
        from mrtor.automation import FeedMatch
        engine = self.open_engine("rss-revision")
        hit = FeedMatch("stable", "Sample", "https://example.test/a.torrent", "", str(self.download))
        feed = "https://example.test/rss"
        original, payload = torrent(self.seed_path, "same.bin", length=65536)
        engine._add_feed(feed, hit, original)
        key = engine.feed_key(feed, hit.identifier)
        engine.change(key, "pause")
        (self.download / "same.bin").write_bytes(payload)
        changed, _ = torrent(self.seed_path, "same.bin", length=98304)
        engine._add_feed(feed, hit, changed)
        self.assertEqual(len(engine.records), 1)
        _, digest, _, text = engine.differences(key)
        self.assertIn("~ same.bin", text)
        with self.assertRaises(ValueError):
            engine.update_revision(key, b"wrong")
        engine.update_revision(key, digest)
        new = engine.feed_key(feed, hit.identifier)
        self.assertNotEqual(key, new)
        self.assertTrue(engine.records[new].stopped)
        engine.change(new, "resume")
        wait_until(lambda: engine.update()[0].progress > .6)
        self.assertEqual(engine.handles[new].status().total_wanted_done, 65536)
        self.assertEqual(engine.handles[new].status().total_payload_download, 0)
        self.close_engines()
        restored = self.open_engine("rss-revision")
        self.assertEqual(set(restored.records), {new})
        self.assertEqual(restored.feed_key(feed, hit.identifier), new)

    def test_completion_scan_and_eta(self):
        engine = self.open_engine("scan")
        engine.apply(replace(engine.settings, scan_completed=True))
        data, _ = torrent(self.seed_path, "own.bin")
        with patch("mrtor.engine.scan_files", return_value="scan ok") as scan:
            key, _ = engine.add(data, path=str(self.seed_path))
            wait_until(lambda: (engine.update(), key in engine.scanned)[1])
            engine.update()
            scan.assert_called_once_with(str(self.seed_path), ["own.bin"])
            self.assertIn("scan ok", self.notices)
        status = SimpleNamespace(total_wanted=1200, total_wanted_done=200, progress=.16,
                                 download_payload_rate=100, upload_payload_rate=0, num_peers=1,
                                 num_seeds=1, is_finished=False)
        record = engine.records[key]
        self.assertEqual(engine._row(record, "downloading", status).eta, 10)
        self.assertEqual(engine._row(record, "stopped", status).eta, 0)
        self.assertIsInstance(engine.session.status().has_incoming_connections, bool)

    def test_quota_and_page(self):
        from mrtor.revisions import comment_url
        self.assertFalse(comment_url("file:///sample https://user:pass@example.test"))
        engine = self.open_engine("quota")
        data = lt.bdecode(torrent(self.seed_path, "x.bin")[0])
        data[b"comment"] = b"Source https://example.test/view?id=3"
        key, _ = engine.add(lt.bencode(data), path=str(self.download))
        self.assertEqual(engine.update()[0].page, "https://example.test/view?id=3")
        engine.apply(replace(engine.settings, daily_mib=1))
        engine.store.record_traffic(datetime.now().date().isoformat(), 524288, 524288, 1)
        engine.update()
        self.assertTrue(engine.quota_paused)
        self.assertNotIn(key, engine.active)
        self.assertFalse(engine.records[key].stopped)
        engine.apply(replace(engine.settings, daily_mib=0, monthly_mib=1))
        engine.update()
        self.assertTrue(engine.quota_paused)
        engine.apply(replace(engine.settings, monthly_mib=0))
        engine.update()
        self.assertIn(key, engine.active)

    def test_source_revision(self):
        source = self.root / "sample.torrent"
        initial = torrent(self.seed_path, "one.bin", length=90)[0]
        source.write_bytes(initial)
        engine = self.open_engine("revision")
        key, _ = engine.add(str(source), path=str(self.download), stopped=True)
        engine.scan_sources()
        self.assertFalse(engine.update()[0].source_change)
        source.write_bytes(torrent(self.seed_path, "one.bin", length=120)[0])
        self.close_engines()
        engine = self.open_engine("revision")
        engine.scan_watches()
        self.assertEqual(engine.update()[0].source_change, (1, 90, 1, 120))
        source.write_bytes(b"partial")
        engine.scan_sources()
        self.assertEqual(engine.update()[0].source_change, (1, 90, 1, 120))
        info = lt.bdecode(initial)
        del info[b"info"][b"length"]
        info[b"info"][b"files"] = [{b"path": [name], b"length": 45} for name in (b"a", b"b")]
        source.write_bytes(lt.bencode(info))
        engine.scan_sources()
        self.assertEqual(engine.update()[0].source_change, (1, 90, 2, 90))
        source.write_bytes(torrent(self.seed_path, "two.bin", length=90)[0])
        engine.scan_sources()
        self.assertTrue(engine.update()[0].source_change)
        stamp = source.stat().st_mtime_ns
        source.write_bytes(initial)
        import os
        os.utime(source, ns=(stamp, stamp))
        engine.scan_sources()
        self.assertFalse(engine.update()[0].source_change)
        self.assertTrue(engine.records[key].stopped)
        self.assertEqual(engine.records[key].source, initial)

    def transfer(self, flags):
        payload, expected = torrent(self.seed_path, "archive.bin", flags)
        seed = self.open_engine("seed-profile")
        dest = self.open_engine("dest-profile")
        complete = self.root / "complete"
        dest.apply(Settings(download_path=str(self.download), completed_path=str(complete)))
        seed_key, _ = seed.add(payload, path=str(self.seed_path))
        wait_until(lambda: seed.update()[0].state == "seeding")
        link = seed.magnet(seed_key)
        key, added = dest.add(link, tags=("local",))
        self.assertTrue(added)
        self.assertFalse(dest.add(payload)[1])
        dest.update()
        port = seed.session.listen_port()
        self.assertGreater(port, 0)
        dest.handles[key].connect_peer(("127.0.0.1", port))

        def moving_finished():
            seed.update()
            dest.update()
            return dest.records[key].moved and (complete / "archive.bin").is_file()

        wait_until(moving_finished)
        self.assertEqual((complete / "archive.bin").read_bytes(), expected)
        self.assertFalse((self.download / "archive.bin").exists())
        self.assertEqual(dest.details(key, "files")[0][3], len(expected))
        self.assertTrue(any("метаданные" in event for _, event in dest.details(key, "history")))
        dest.change(key, "pause")
        self.close_engines()

        restored = self.open_engine("dest-profile")
        self.assertEqual(restored.records[key].tags, ["local"])
        self.assertEqual(restored.records[key].path, str(complete))
        self.assertTrue(restored.records[key].resume)
        self.assertEqual(restored.update()[0].state, "stopped")
        restored.change(key, "resume")
        wait_until(lambda: restored.update()[0].state == "seeding")
        self.assertEqual(restored.details(key, "files")[0][3], len(expected))

    def test_transfer_v1(self):
        self.transfer(lt.create_torrent.v1_only)

    def test_transfer_hybrid(self):
        self.transfer(0)

    def test_transfer_v2(self):
        self.transfer(lt.create_torrent.v2_only)

    def test_enabling_dht_retries_active_transfers_when_nodes_appear(self):
        overrides = {**LOCAL, "dht_bootstrap_nodes": ""}
        del overrides["enable_dht"]
        engine = self.open_engine("dht", overrides)
        engine.apply(Settings(download_path=str(self.download), dht=False))
        active, _ = engine.add("magnet:?xt=urn:btih:" + "1" * 40)
        paused, _ = engine.add("magnet:?xt=urn:btih:" + "2" * 40, stopped=True)
        engine.update()
        engine.apply(replace(engine.settings, dht=True))

        requested = []
        handles = {key: SimpleNamespace(status=lambda: SimpleNamespace(num_peers=0),
                                        force_dht_announce=lambda key=key: requested.append(key))
                   for key in (active, paused)}

        class Statistics:
            def __init__(self, nodes):
                self.values = {"dht.dht_nodes": nodes, "net.recv_payload_bytes": 0, "net.sent_payload_bytes": 0}

        reports = iter([Statistics(0), Statistics(1), Statistics(2)])
        session = SimpleNamespace(pop_alerts=lambda: [next(reports)])
        with patch.object(engine, "session", session), patch.object(engine, "handles", handles), \
                patch.object(lt, "session_stats_alert", Statistics):
            engine.read_alerts()
            self.assertEqual(requested, [])
            engine.read_alerts()
            engine.read_alerts()
            self.assertEqual(requested, [active])

    def test_strict_encryption_replaces_a_handshake_only_connection(self):
        payload, original = torrent(self.seed_path, "encrypted.bin")
        client = self.open_engine("encryption-client")
        client.apply(Settings(download_path=str(self.download)))
        key, _ = client.add(payload)
        paused, _ = client.add("magnet:?xt=urn:btih:" + "3" * 40, stopped=True)
        handle = client.handles[key]

        def seeder(name, address, level, limit):
            engine = self.open_engine(name, {**LOCAL, "listen_interfaces": f"{address}:0",
                                             "outgoing_interfaces": address, "allowed_enc_level": int(level),
                                             "enable_outgoing_utp": False})
            engine.apply(Settings(download_path=str(self.seed_path), encryption=int(lt.enc_policy.forced), up=limit))
            source, _ = engine.add(payload)
            wait_until(lambda: engine.update()[0].state == "seeding")
            return engine.handles[source]

        handshake_peer = seeder("handshake-peer", "127.0.0.1", lt.enc_level.plaintext, 32)
        client.update()
        endpoint = "127.0.0.1", client.session.listen_port()
        handshake_peer.connect_peer(endpoint)
        # A disconnected peer may leave an incomplete block. Only verified
        # pieces must survive the switch to an encrypted connection.
        def verified_pieces():
            pieces = handle.status(lt.torrent_handle.query_pieces).pieces
            return {index for index, present in enumerate(pieces) if present}

        checked = wait_until(lambda: any(peer.flags & lt.peer_info.plaintext_encrypted
                                         for peer in handle.get_peer_info()) and verified_pieces())
        client.apply(replace(client.settings, encryption=int(lt.enc_policy.forced)))
        self.assertEqual(client.session.get_settings()["allowed_enc_level"], int(lt.enc_level.rc4))
        wait_until(lambda: not handle.get_peer_info())
        self.assertTrue(checked.issubset(verified_pieces()))
        self.assertTrue(client.records[paused].stopped)

        rc4_peer = seeder("rc4-peer", "127.0.0.2", lt.enc_level.rc4, 192)
        client.update()
        rc4_peer.connect_peer(endpoint)
        wait_until(lambda: any(peer.flags & lt.peer_info.rc4_encrypted for peer in handle.get_peer_info()))
        wait_until(lambda: client.update()[0].state == "seeding")
        self.assertEqual((self.download / "encrypted.bin").read_bytes(), original)

    def test_priority_ipv6_and_sequential_restore(self):
        first, _ = torrent(self.seed_path, "first.bin")
        second, _ = torrent(self.seed_path, "second.bin")
        engine = self.open_engine("priority")
        engine.apply(Settings(download_path=str(self.download), downloads=1, listen_ipv6=False, peers_ipv6=False))
        a, _ = engine.add(first)
        b, _ = engine.add(second, priority=1, sequential=True)
        engine.update()
        self.assertEqual(engine.active, {b})
        self.assertTrue(engine.handles[b].flags() & lt.torrent_flags.sequential_download)
        self.assertEqual(engine.session.get_ip_filter().access("2001:db8::1"), 1)
        self.assertEqual(engine.session.get_ip_filter().access("127.0.0.1"), 0)
        with patch.object(engine, "overrides", {}):
            self.assertNotIn("[::]", engine.network_settings()["listen_interfaces"])
        engine.apply(replace(engine.settings, listen_ipv6=True, peers_ipv6=True))
        self.assertEqual(engine.session.get_ip_filter().access("2001:db8::1"), 0)
        engine.change(a, "priority", 1)
        engine.update()
        self.assertEqual(engine.active, {a})
        self.close_engines()
        restored = self.open_engine("priority")
        self.assertEqual(restored.records[b].priority, 1)
        self.assertTrue(restored.records[b].sequential)
        self.assertTrue(restored.handles[b].flags() & lt.torrent_flags.sequential_download)

    def test_outgoing_ipv6_peer_works_with_ipv6_listening_disabled(self):
        try:
            with socket.socket(socket.AF_INET6) as reservation:
                reservation.bind(("::1", 0))
                seed_port = reservation.getsockname()[1]
        except OSError as exc:
            self.skipTest(f"IPv6 loopback is unavailable: {exc}")
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            dest_port = reservation.getsockname()[1]

        flags = dict(LOCAL)
        flags.pop("listen_interfaces")
        seed = self.open_engine("ipv6-seed", {**flags, "listen_interfaces": f"[::1]:{seed_port}",
                                             "enable_incoming_utp": False, "enable_outgoing_utp": False})
        dest = self.open_engine("ipv6-dest", flags)
        payload, expected = torrent(self.seed_path, "over-ipv6.bin")
        seed.add(payload, path=str(self.seed_path))
        wait_until(lambda: seed.update()[0].state == "seeding")

        self.assertTrue(dest.session.get_settings()["enable_outgoing_utp"])
        dest.apply(Settings(download_path=str(self.download), port=dest_port, listen_ipv6=False, peers_ipv6=True,
                            outgoing_utp=False))
        self.assertFalse(dest.session.get_settings()["enable_outgoing_utp"])
        self.assertTrue(dest.session.get_settings()["enable_incoming_utp"])
        key, _ = dest.add(payload)
        dest.update()
        self.assertNotIn("[::]", dest.session.get_settings()["listen_interfaces"])
        dest.handles[key].connect_peer(("::1", seed_port))

        def transferred():
            seed.update()
            return dest.update()[0].state == "seeding"

        wait_until(transferred)
        self.assertEqual((self.download / "over-ipv6.bin").read_bytes(), expected)

        dest.apply(replace(dest.settings, listen_ipv6=True, outgoing_utp=True))
        self.assertTrue(dest.session.get_settings()["enable_outgoing_utp"])

        def accepting_ipv6():
            try:
                with socket.create_connection(("::1", dest_port), timeout=0.2):
                    return True
            except OSError:
                return False

        wait_until(accepting_ipv6, 4)

    def test_preview_reads_verified_piece_before_torrent_is_complete(self):
        payload, expected = torrent(self.seed_path, "preview.mp4")
        engine = self.open_engine("playback")
        engine.apply(Settings(download_path=str(self.download)))
        key, _ = engine.add(payload, stopped=True)
        media = engine.prepare_playback(key, 0)
        handle = engine.handles[key]
        self.assertEqual(media.mime, "video/mp4")
        self.assertTrue(handle.flags() & lt.torrent_flags.sequential_download)
        future = Future()
        engine.playback.request(0, future)
        self.assertFalse(future.done())
        abandoned = Future()
        engine.playback.request(18, abandoned)
        self.assertIn(18, engine.playback.deadlines)
        abandoned.cancel()
        engine.playback.update()
        self.assertNotIn(18, engine.playback.deadlines)
        self.assertEqual(handle.piece_priority(18), 4)
        self.assertIn(0, engine.playback.waiting)
        engine.update()
        wait_until(lambda: handle.status().state == lt.torrent_status.downloading)
        handle.add_piece(0, expected[:media.piece_size], 0)

        def verified():
            engine.update()
            return future.done()

        wait_until(verified)
        self.assertEqual(future.result(), expected[:media.piece_size])
        self.assertFalse(handle.status().is_finished)
        engine.stop_playback()
        self.assertFalse(handle.flags() & lt.torrent_flags.sequential_download)

    def test_preview_keeps_the_file_priority_and_saves_only_normal_piece_priorities(self):
        payload, _ = torrent(self.seed_path, "priority-preview.webm")
        engine = self.open_engine("preview-priority")
        engine.apply(Settings(download_path=str(self.download)))
        key, _ = engine.add(payload, stopped=True)
        handle = engine.handles[key]
        engine.set_files(key, [(0, 1)])
        wait_until(lambda: handle.get_file_priorities() == [1])
        engine.prepare_playback(key, 0)
        self.assertEqual(handle.get_file_priorities(), [1])
        self.assertEqual(handle.piece_priority(0), 7)
        engine.request_resume(key, flush=True)

        def saved():
            engine.read_alerts()
            return not engine.pending_resume

        wait_until(saved)
        checkpoint = lt.read_resume_data(engine.records[key].resume)
        self.assertEqual(checkpoint.file_priorities, [1])
        self.assertEqual(set(checkpoint.piece_priorities), {1})
        self.assertEqual(handle.piece_priority(0), 7)
        engine.stop_playback()
        self.assertEqual(handle.get_file_priorities(), [1])
        self.assertEqual(set(handle.get_piece_priorities()), {1})
        self.close_engines()

        restored = self.open_engine("preview-priority")
        self.assertEqual(restored.handles[key].get_file_priorities(), [1])
        self.assertEqual(set(restored.handles[key].get_piece_priorities()), {1})

    def test_preview_enables_a_skipped_file_at_normal_priority_after_checking_space(self):
        payload, _ = torrent(self.seed_path, "skipped-preview.webm")
        engine = self.open_engine("preview-skipped")
        engine.apply(Settings(download_path=str(self.download)))
        key, _ = engine.add(payload, stopped=True)
        handle = engine.handles[key]
        engine.set_files(key, [(0, 0)])
        wait_until(lambda: handle.get_file_priorities() == [0])
        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=0)):
            with self.assertRaisesRegex(ValueError, "Недостаточно места"):
                engine.prepare_playback(key, 0)
        self.assertEqual(handle.get_file_priorities(), [0])
        self.assertIsNone(engine.playback)

        engine.prepare_playback(key, 0)
        wait_until(lambda: handle.get_file_priorities() == [4])
        engine.set_files(key, [(0, 0)])
        self.assertIsNone(engine.playback)
        wait_until(lambda: handle.get_file_priorities() == [0])
        self.assertEqual(set(handle.get_piece_priorities()), {0})

    def test_preview_restores_a_piece_shared_by_files_with_different_priorities(self):
        folder = self.seed_path / "mixed"
        folder.mkdir()
        files = lt.file_storage()
        for name in ("a-preview.webm", "b-neighbor.bin"):
            content = bytes(24 * 1024)
            (folder / name).write_bytes(content)
            files.add_file(f"mixed/{name}", len(content))
        creator = lt.create_torrent(files, 16 * 1024, lt.create_torrent.v1_only)
        lt.set_piece_hashes(creator, str(self.seed_path))

        engine = self.open_engine("preview-shared-piece")
        engine.apply(Settings(download_path=str(self.download)))
        key, _ = engine.add(bytes(lt.bencode(creator.generate())), stopped=True)
        handle = engine.handles[key]
        engine.set_files(key, [(0, 1), (1, 4)])
        wait_until(lambda: handle.get_file_priorities() == [1, 4])
        engine.prepare_playback(key, 0)
        self.assertEqual(handle.piece_priority(1), 7)
        engine.stop_playback()
        self.assertEqual(handle.get_piece_priorities(), [1, 4, 4])

    def test_preview_stops_waiting_when_disk_check_pauses_the_torrent(self):
        payload, _ = torrent(self.seed_path, "blocked-preview.mp4")
        engine = self.open_engine("blocked-playback")
        engine.apply(Settings(download_path=str(self.download)))
        key, _ = engine.add(payload)
        engine.prepare_playback(key, 0)
        future = Future()
        engine.playback.request(0, future)
        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=0)):
            engine.update()
        self.assertTrue(engine.records[key].stopped)
        self.assertIsNone(engine.playback)
        self.assertTrue(future.cancelled())

    def test_traffic_totals_survive_restart_and_removal(self):
        data, expected = torrent(self.seed_path, "stats.bin")
        seed = self.open_engine("stats-seed")
        seed.add(data, path=str(self.seed_path))
        wait_until(lambda: seed.update()[0].state == "seeding")
        dest = self.open_engine("stats-dest")
        key, _ = dest.add(data, path=str(self.download))
        dest.update()
        dest.handles[key].connect_peer(("127.0.0.1", seed.session.listen_port()))
        wait_until(lambda: dest.update()[0].state == "seeding")
        dest.change(key, "remove")
        dest.session.post_session_stats()

        def totals():
            dest.read_alerts()
            return dest.traffic.summary()["current-stats"]["downloadedBytes"] >= len(expected)

        wait_until(totals)
        self.close_engines()
        restored = self.open_engine("stats-dest")
        report = restored.traffic.summary()
        self.assertEqual(report["current-stats"]["downloadedBytes"], 0)
        self.assertGreaterEqual(report["cumulative-stats"]["downloadedBytes"], len(expected))
        self.assertGreaterEqual(report["days"][-1]["downloadedBytes"], len(expected))

    def test_disk_space_for_batch_and_preallocation(self):
        first, first_bytes = torrent(self.seed_path, "first.bin")
        second, second_bytes = torrent(self.seed_path, "second.bin")
        engine = self.open_engine("download-profile")
        target = self.download / "new folder"
        engine.apply(Settings(download_path=str(self.download), categories=[Category("Large", str(target))], preallocate=True))
        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=len(first_bytes) + 10)) as usage:
            report = engine.preview_space([first, second, first], category="Large")
            self.assertEqual(report.folder, target)
            self.assertEqual(report.total, len(first_bytes) + len(second_bytes))
            self.assertTrue(report.insufficient)
            self.assertEqual(usage.call_args.args[0], self.root)

        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=0)):
            existing = engine.preview_space([first], path=str(self.seed_path))
            self.assertEqual(existing.total, len(first_bytes))
            self.assertEqual(existing.required, 0)
            self.assertFalse(existing.insufficient)
            key, _ = engine.add(first, category="Large")
            self.assertTrue(engine.records[key].stopped)
            self.assertNotIn(key, engine.active)
            self.assertTrue(any("Недостаточно места" in message for message in self.notices))
            self.assertFalse((target / "first.bin").exists())
        self.close_engines()

        engine = self.open_engine("download-profile")
        record = engine.records[key]
        self.assertTrue(record.preallocate)
        self.assertEqual(lt.read_resume_data(record.resume).storage_mode, lt.storage_mode_t.storage_mode_allocate)
        engine.change(key, "resume")
        self.assertFalse(engine.records[key].stopped)
        explicit, _ = engine.add(second, path=str(target), stopped=True, preallocate=False)
        self.assertFalse(engine.records[explicit].preallocate)

    def test_magnet_waits_for_disk_space_after_metadata(self):
        payload, expected = torrent(self.seed_path, "magnet-data.bin")
        seed = self.open_engine("seed-profile")
        seed_key, _ = seed.add(payload, path=str(self.seed_path))
        wait_until(lambda: seed.update()[0].state == "seeding")
        engine = self.open_engine("magnet-profile")
        key, _ = engine.add(seed.magnet(seed_key), path=str(self.download), preallocate=True)
        engine.update()
        self.assertFalse(engine.session.get_settings()["close_redundant_connections"])
        engine.handles[key].connect_peer(("127.0.0.1", seed.session.listen_port()))

        def on_hold():
            seed.update()
            engine.update()
            return engine.records[key].stopped

        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=0)):
            wait_until(on_hold)
            self.assertTrue(engine.session.get_settings()["close_redundant_connections"])
            self.assertFalse(engine.update()[0].complete)
            self.assertFalse(any(engine.handles[key].get_file_priorities()))
            self.assertFalse((self.download / "magnet-data.bin").exists())
            self.close_engines()

        seed = self.open_engine("seed-profile")
        wait_until(lambda: seed.update()[0].state == "seeding")
        engine = self.open_engine("magnet-profile")
        with patch("mrtor.disk_space.disk_usage", return_value=SimpleNamespace(free=0)):
            engine.change(key, "resume")
            self.assertTrue(engine.records[key].stopped)
        engine.change(key, "resume")
        engine.update()
        engine.handles[key].connect_peer(("127.0.0.1", seed.session.listen_port()))

        def downloaded():
            seed.update()
            return engine.update()[0].complete and (self.download / "magnet-data.bin").is_file()

        wait_until(downloaded)
        self.assertTrue(engine.session.get_settings()["close_redundant_connections"])
        self.assertEqual((self.download / "magnet-data.bin").read_bytes(), expected)

    def test_resume_partial_and_speed_limit(self):
        data, expected = torrent(self.seed_path, "large.bin", length=4 * 1024 * 1024)
        seed = self.open_engine("seed-profile")
        dest = self.open_engine("dest-profile")
        seed.add(data, path=str(self.seed_path))
        wait_until(lambda: seed.update()[0].state == "seeding")
        dest.apply(Settings(download_path=str(self.download), down=192))
        key, _ = dest.add(data)
        dest.update()
        dest.handles[key].connect_peer(("127.0.0.1", seed.session.listen_port()))

        def partial():
            seed.update()
            row = dest.update()[0]
            self.assertLess(row.progress, 1)
            pieces = dest.handles[key].status().num_pieces
            return pieces if pieces >= 8 else None

        before = wait_until(partial)
        # Live piece counts can include writes still queued on a slower disk.
        # Establish a durable checkpoint before testing restart and recovery.
        def persisted():
            dest.read_alerts()
            record = dest.records[key]
            if record.resume and sum(lt.read_resume_data(record.resume).have_pieces) >= before:
                return True
            if key not in dest.pending_resume:
                dest.request_resume(key, flush=True)
            return False

        wait_until(persisted)
        self.close_engines()
        restored = self.open_engine("dest-profile")
        self.assertEqual(restored.settings.down, 192)
        checkpoint = lt.read_resume_data(restored.records[key].resume)
        self.assertGreaterEqual(sum(checkpoint.have_pieces), before)

        def pieces_restored():
            restored.update()
            return restored.handles[key].status().num_pieces >= before

        wait_until(pieces_restored)
        self.assertLess(restored.update()[0].progress, 1)
        seed = self.open_engine("seed-profile")
        wait_until(lambda: seed.update()[0].state == "seeding")
        restored.apply(Settings(download_path=str(self.download)))
        restored.handles[key].connect_peer(("127.0.0.1", seed.session.listen_port()))

        def completed():
            seed.update()
            return restored.update()[0].complete

        wait_until(completed)
        self.assertEqual((self.download / "large.bin").read_bytes(), expected)

    def test_colliding_paths(self):
        first, _ = torrent(self.seed_path, "same.bin")
        second, _ = torrent(self.seed_path, "same.bin", length=650_000)
        engine = self.open_engine("profile")
        engine.add(first, path=str(self.download))
        with self.assertRaisesRegex(ValueError, "Путь .+ уже используется"):
            engine.add(second, path=str(self.download))
        self.assertTrue(engine.add(second, path=str(self.root / "another"))[1])

    def test_removal_modes_and_fresh_resume_data(self):
        payload, original = torrent(self.seed_path, "movie.bin", lt.create_torrent.v2_only)
        media = self.seed_path / "movie.bin"
        separate = self.seed_path / "notes.txt"
        separate.write_text("keep", encoding="utf-8")
        engine = self.open_engine("removal")
        key, _ = engine.add(payload, path=str(self.seed_path))
        wait_until(lambda: engine.update()[0].state == "seeding")
        engine.change(key, "remove")
        self.assertEqual(media.read_bytes(), original)
        self.assertFalse(engine.records)

        key, _ = engine.add(payload, path=str(self.seed_path), tags=("archive",), sequential=True)
        link = engine.magnet(key)
        wait_until(lambda: engine.update()[0].state == "seeding")
        parts = self.seed_path / f".{engine.handles[key].info_hashes().get_best()}.parts"
        parts.touch()
        engine.change(key, "delete_files")
        wait_until(lambda: engine.update()[0].state == "stopped" and key in engine.handles)
        self.assertFalse(media.exists())
        self.assertFalse(parts.exists())
        self.assertEqual(engine.update()[0].progress, 0)
        self.assertEqual(engine.records[key].tags, ["archive"])
        self.assertTrue(engine.records[key].sequential)
        self.close_engines()

        engine = self.open_engine("removal")
        self.assertEqual(engine.update()[0].state, "stopped")
        self.assertEqual(engine.update()[0].progress, 0)
        self.assertEqual(engine.magnet(key), link)
        self.assertFalse(media.exists())
        media.write_bytes(original[:320])
        with patch.object(Path, "unlink", side_effect=PermissionError("file is in use")):
            engine.change(key, "remove_with_files")
            wait_until(lambda: engine.update()[0].state == "error" and key in engine.handles)
        self.assertTrue(media.is_file())
        self.assertIn("file is in use", engine.errors[key])
        engine.change(key, "remove_with_files")
        wait_until(lambda: not engine.update())
        self.assertFalse(media.exists())
        self.assertEqual(separate.read_text(encoding="utf-8"), "keep")

    def test_portable_profile_follows_the_application_folder(self):
        original = self.root / "original folder"
        moved = self.root / "moved folder"
        engine = Engine(original / "Data", self.notices.append, LOCAL, portable_root=original)
        self.live.append(engine)
        downloads = original / "Downloads"
        self.assertEqual(engine.settings.download_path, str(downloads))
        downloads.mkdir()
        data, expected = torrent(downloads, "portable.bin")
        inbox = original / "Inbox"
        external = self.root / "external"
        engine.settings.download_path = "Downloads"
        engine.settings.watches = [Watch("Inbox")]
        engine.settings.categories = [Category("external", str(external))]
        engine.apply(engine.settings)
        self.assertEqual(engine.settings.download_path, str(downloads))
        self.assertEqual(engine.settings.watches[0].path, str(inbox))
        engine.manual_alt = True
        engine.apply(replace(engine.settings, theme="light"))
        self.assertIs(engine.manual_alt, True)
        key, _ = engine.add(data)
        wait_until(lambda: engine.update()[0].state == "seeding")
        engine.store.mark(f"watch:{engine.store.encode_path(str(inbox))}", "fingerprint")
        self.close_engines()

        shutil.copytree(original, moved)
        (moved / "Data" / DATABASE).rename(moved / "Data" / LEGACY_DATABASE)
        restored = Engine(moved / "Data", self.notices.append, LOCAL, portable_root=moved)
        self.live.append(restored)
        self.assertTrue((moved / "Data" / DATABASE).is_file())
        self.assertEqual(restored.settings.theme, "light")
        self.assertEqual(restored.settings.download_path, str(moved / "Downloads"))
        self.assertEqual(restored.settings.watches[0].path, str(moved / "Inbox"))
        self.assertEqual(restored.settings.categories[0].path, str(external))
        self.assertEqual(restored.records[key].path, str(moved / "Downloads"))
        self.assertTrue(restored.store.seen(f"watch:{restored.store.encode_path(restored.settings.watches[0].path)}",
                                            "fingerprint"))
        wait_until(lambda: restored.update()[0].state == "seeding")
        self.assertEqual((moved / "Downloads" / "portable.bin").read_bytes(), expected)

    def test_transfer_list_round_trip(self):
        payload, data = torrent(self.seed_path, "exported.bin")
        source = self.open_engine("source-profile")
        key, _ = source.add(payload, path=str(self.seed_path), category="archive", tags=("local", "2026"))
        wait_until(lambda: source.update()[0].state == "seeding")
        magnet = "magnet:?xt=urn:btih:0abcdef0123456789abcdef0123456789abcdef0&dn=Portable+migration"
        second, _ = source.add(magnet, path=str(self.download), stopped=True)
        self.close_engines()
        source = self.open_engine("source-profile")
        archive = self.root / "all.mrtor.json"
        self.assertEqual(source.export_list(archive), 2)

        target = self.open_engine("other-profile")
        self.assertEqual(target.import_list(archive), (2, 0, []))
        self.assertEqual([record.key for record in target.ordered], [key, second])
        self.assertEqual(target.records[key].path, str(self.seed_path))
        self.assertEqual(target.records[second].path, str(self.download))
        self.assertEqual(target.records[key].tags, ["local", "2026"])
        self.assertEqual(target.records[key].category, "archive")
        self.assertIsNotNone(target.records[key].resume)
        self.assertTrue(all(row.state == "stopped" for row in target.update()))
        self.assertEqual(target.import_list(archive), (0, 2, []))
        target.change(key, "resume")
        wait_until(lambda: target.update()[0].state == "seeding")
        self.assertEqual((self.seed_path / "exported.bin").read_bytes(), data)

        archive.write_text('{"format":"mrtor-library", "version":1, "transfers":[false]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            target.import_list(archive)
        self.assertEqual(len(target.records), 2)

    def test_queue_watch_and_rss(self):
        feeds_torrent, _ = torrent(self.seed_path, "news.bin")
        watch_torrent, _ = torrent(self.seed_path, "manual.bin")
        stored = self.root / "incoming"
        stored.mkdir()
        watch_path = stored / "pending.TORRENT"
        watch_path.write_bytes(watch_torrent)
        guid = ["1"]

        class Server(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/feed":
                    content = (f'<rss><channel><item><guid>{guid[0]}</guid><title>Nightly Edition</title>'
                               '<enclosure url="/file.torrent"/></item></channel></rss>').encode()
                else:
                    content = feeds_torrent
                self.send_response(200)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        feed = f"http://127.0.0.1:{server.server_port}/feed"
        engine = self.open_engine("test-profile")
        engine.apply(Settings(download_path=str(self.download), downloads=1, categories=[Category("news", downloads=1, down=48)],
                              tags=[TagLimit("limited", down=12)],
                              watches=[Watch(str(stored), "news", True)], feeds=[Feed(feed)],
                              rules=[Rule("nightly", "edition"), Rule("nightly", category="news", path=str(self.root / "auto"))]))

        def automation_finished():
            engine.update()
            engine.scan_watches()
            engine.poll_feeds()
            return len(engine.records) == 2 and not watch_path.exists()

        wait_until(automation_finished)
        rows = engine.update()
        self.assertEqual(len(engine.active), 1)
        self.assertEqual({row.category for row in rows}, {"news"})
        rss_key = next(row.key for row in rows if row.name == "news.bin")
        self.assertEqual(engine.records[rss_key].path, str(self.root / "auto"))
        second = rows[1].key
        engine.change(second, "up")
        engine.change(second, "labels", ("news", ("limited",)))
        self.assertEqual(engine.update()[0].key, second)
        self.assertEqual(engine.active, {second})
        self.assertEqual(engine.handles[second].download_limit(), 12 * 1024)
        self.assertFalse(engine.add(watch_torrent)[1])
        engine.feed_due.clear()
        engine.poll_feeds()
        wait_until(lambda: all(future.done() for future in engine.feed_jobs.values()))
        engine.poll_feeds()
        self.assertEqual(len(engine.records), 2)
        self.assertEqual(len(engine.item_jobs), 0)
        engine.change(rss_key, "remove")
        guid[0] = "2"
        engine.feed_due.clear()
        engine.poll_feeds()

        def duplicate_processed():
            engine.poll_feeds()
            return not engine.feed_jobs and not engine.item_jobs

        wait_until(duplicate_processed)
        self.assertEqual(len(engine.records), 1)

    def test_atom_and_overnight_schedule(self):
        data = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>urn:test:1</id>
            <title>Release</title><link rel="enclosure" href="files/one.torrent"/></entry></feed>'''
        result = parse_feed(data, "https://example.test/path/feed", [Rule("release", category="first"), Rule()])
        self.assertEqual(result[0].link, "https://example.test/path/files/one.torrent")
        self.assertEqual(result[0].category, "first")
        settings = Settings(schedule=True, start="22:00", end="06:00")
        self.assertTrue(settings.scheduled_now(datetime(2026, 1, 1, 0, 30)))
        self.assertFalse(settings.scheduled_now(datetime(2026, 1, 1, 12, 0)))


if __name__ == "__main__":
    unittest.main()
