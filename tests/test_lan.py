from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest

import libtorrent as lt

from mrtor.engine import Engine
from mrtor.lan import Job, Ticket, local, verify, check, exact
from threading import Event
import socket
from mrtor.lan_dialog import qr_image, read_qr
from mrtor.worker import Worker
from test_client import LOCAL, torrent, wait_until
from PySide6.QtWidgets import QApplication


class LanTests(unittest.TestCase):
    def test_partial(self):
        app = QApplication.instance() or QApplication(["LAN", "-platform", "offscreen"])
        with TemporaryDirectory() as temp:
            root = Path(temp)
            payload, data = torrent(root, "fixture.bin")
            part = 16384 * 13
            (root/"fixture.bin").write_bytes(data[:part] + bytes(len(data)-part))
            send, receive = Worker(root/"a"), Worker(root/"b")
            for worker in (send, receive):
                worker.engine = Engine(worker.profile, lambda _: None, LOCAL)
            try:
                key, _ = send.engine.add(payload, path=str(root), category="demo", tags=("tag",), priority=1, sequential=True)
                def ready():
                    send.engine.read_alerts()
                    send.engine.update()
                    return send.engine.handles[key].status().total_done == part
                wait_until(ready)
                send.engine.change(key, "pause")
                send.engine.update()
                sender = Job(send.service_requested.emit)
                receiver = Job(receive.service_requested.emit)
                def wait(condition):
                    deadline = monotonic()+20
                    while not condition():
                        app.processEvents()
                        if monotonic()>deadline:
                            sender.cancel()
                            receiver.cancel()
                            self.fail("LAN timeout")
                        sleep(.005)
                with ThreadPoolExecutor(2) as pool:
                    a = pool.submit(sender.send, "127.0.0.1", [key])
                    wait(lambda: sender.ticket or a.done())
                    if a.done():
                        a.result()
                    ticket = read_qr(qr_image(sender.ticket))
                    self.assertEqual(ticket, sender.ticket)
                    b = pool.submit(receiver.receive, ticket, root, True)
                    wait(lambda: a.done() or b.done())
                    if b.done():
                        b.result()
                    wait(lambda: a.done() and b.done())
                    self.assertEqual((a.result(),b.result()),(1,1))
                self.assertEqual(receiver.done,part)
                record = receive.engine.records[key]
                self.assertTrue(record.stopped)
                self.assertEqual((record.priority,record.sequential,record.category,record.tags),(1,True,"demo",["tag"]))
                self.assertEqual((Path(record.path)/"fixture.bin").read_bytes()[:part],data[:part])
                self.assertEqual(sum(lt.read_resume_data(record.resume).have_pieces),13)
                with self.assertRaises(ValueError):
                    check(receive.engine, [lt.torrent_info(payload)])
                receive.engine.change(key,"resume")
                def restored():
                    receive.engine.read_alerts()
                    receive.engine.update()
                    return receive.engine.handles[key].status().total_done==part
                wait_until(restored)
                seed = Engine(root/"seed", lambda _: None, LOCAL)
                try:
                    full = root/"full"
                    full.mkdir()
                    (full/"fixture.bin").write_bytes(data)
                    seed.add(payload, path=str(full))
                    # Completion now precedes the asynchronous file scan. Keep pumping
                    # the source until it can actually accept a peer.
                    wait_until(lambda: seed.update()[0].state == "seeding")
                    handle = receive.engine.handles[key]
                    handle.connect_peer(("127.0.0.1", seed.session.listen_port()))
                    # The UI progress can include blocks still being written.
                    # This fixture selects every file, so require a complete seed.
                    def verified():
                        receive.engine.update()
                        status = handle.status()
                        self.assertEqual(status.errc.value(), 0)
                        if status.is_seeding and status.total_done == len(data):
                            return status

                    completed = wait_until(verified)
                    # Check the session counter before a pause can reset it.
                    self.assertEqual(completed.total_payload_download, len(data)-part)
                    # Use the engine's alert pump so unrelated alerts are preserved
                    # and an already pending checkpoint is followed by a flush.
                    receive.engine.request_resume(key, flush=True)

                    def checkpoint_saved():
                        receive.engine.read_alerts()
                        return key not in receive.engine.pending_resume

                    wait_until(checkpoint_saved)
                    self.assertNotIn(key, receive.engine.resume_failures)
                    pieces = lt.read_resume_data(record.resume).have_pieces
                    self.assertEqual(sum(pieces), lt.torrent_info(payload).num_pieces())
                    self.assertEqual(receive.engine.update()[0].progress, 1)
                    self.assertEqual((Path(record.path)/"fixture.bin").read_bytes(),data)
                    self.assertEqual((root/"fixture.bin").read_bytes(),data[:part]+bytes(len(data)-part))
                finally:
                    seed.begin_shutdown()
                    seed.close()
            finally:
                for worker in (send,receive):
                    worker.lan_timer.stop()
                    worker.engine.begin_shutdown()
                    worker.engine.close()

    def test_resume_keeps_locally_checked_pieces(self):
        from unittest.mock import patch
        with TemporaryDirectory() as temp:
            root = Path(temp)
            payload, data = torrent(root, "partial.bin")
            info = lt.torrent_info(payload)
            (root / "partial.bin").write_bytes(data[:info.piece_length()])
            expected = [True] + [False] * (info.num_pieces() - 1)
            # Invalidate the alert-owned object when the temporary session ends.
            real_session = lt.session
            class Session(real_session):
                def pop_alerts(self):
                    alerts = super().pop_alerts()
                    for alert in alerts:
                        if isinstance(alert, lt.save_resume_data_alert):
                            self.saved = alert.params
                    return alerts
                def remove_torrent(self, handle):
                    if hasattr(self, "saved"):
                        self.saved.have_pieces = []
                    super().remove_torrent(handle)
            with patch.object(lt, "session", Session):
                params = verify(root, info, expected, Event())
            self.assertEqual(lt.read_resume_data(lt.write_resume_data_buf(params)).have_pieces, expected)

    def test_only_local(self):
        for host in ("example.com","203.0.113.1","0.0.0.0","169.254.1.1"):
            with self.assertRaises(ValueError):
                local(host)
        with self.assertRaises(ValueError):
            Ticket.parse("https://example.com")

    def test_interrupted_frame_and_hash_mismatch(self):
        source, target = socket.socketpair()
        with source, target:
            source.sendall(b"ab")
            source.shutdown(socket.SHUT_WR)
            with self.assertRaises(ConnectionError):
                exact(target, 10)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            payload, data = torrent(root, "bad.bin")
            info = lt.torrent_info(payload)
            (root/"bad.bin").write_bytes(b"X" + data[1:])
            with self.assertRaisesRegex(ValueError, "hash"):
                verify(root, info, [True]*info.num_pieces(), Event())

