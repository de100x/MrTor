from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, BrokenBarrierError, Thread
from urllib.parse import parse_qs, urlsplit
import unittest

from mrtor.config import SearchPlugin, SearchSource, Settings
from mrtor.search import search_torznab
from mrtor.storage import Storage
from test_client import torrent, wait_until


class SearchTest(unittest.TestCase):
    def setUp(self):
        workspace = Path(".runtime")
        workspace.mkdir(exist_ok=True)
        directory = TemporaryDirectory(dir=workspace)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.payload, self.data = torrent(self.root, "fixture.bin")
        self.requests = []
        self.mixed_search_gate = None
        test = self

        class Indexer(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                test.requests.append((url.path, parse_qs(url.query)))
                if test.mixed_search_gate is not None and url.path in ("/api", "/plugin"):
                    try:
                        test.mixed_search_gate.wait(timeout=6)
                    except BrokenBarrierError:
                        self.send_error(504)
                        return
                if url.path == "/api":
                    data = b"""<rss xmlns:torznab="http://torznab.com/schemas/2015/feed"><channel>
                    <item><title>Fixture torrent</title><enclosure url="/download?id=1" type="application/x-bittorrent"/>
                    <torznab:attr name="size" value="640741"/><torznab:attr name="seeders" value="5"/></item>
                    <item><title>Fixture magnet</title><torznab:attr name="magneturl"
                    value="magnet:?xt=urn:btih:0123456789abcdef0123456789abcdef01234567"/></item>
                    <item><title>Article</title><link>https://example.test/article</link></item>
                    <item><title>Duplicate</title><enclosure url="/download?id=1"/></item>
                    </channel></rss>"""
                elif url.path == "/plugin":
                    data = b"fixture ready"
                elif url.path == "/download":
                    data = test.payload
                elif url.path == "/redirect":
                    self.send_response(302)
                    self.send_header("Location", f"http://localhost:{self.server.server_port}/api")
                    self.end_headers()
                    return
                else:
                    data = b'<error code="100" description="test-key"/>'
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Indexer)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.source = SearchSource("Fixture", f"{self.url}/api?cat=2000&t=wrong", "test-key")

    def test_torznab_response_and_errors(self):
        results = search_torznab(self.source, "Клип & demo")
        self.assertEqual(self.requests, [("/api", {"cat": ["2000"], "t": ["search"], "q": ["Клип & demo"],
                                                    "o": ["xml"], "limit": ["100"], "apikey": ["test-key"]})])
        first, second = results
        self.assertEqual((first.title, first.seeds, first.size, first.link),
                         ("Fixture torrent", 5, len(self.data), self.url + "/download?id=1"))
        self.assertTrue(second.link.startswith("magnet:?"))
        with self.assertRaisesRegex(ValueError, "Код 100") as rejected:
            search_torznab(SearchSource("Rejected", self.url + "/error"), "test")
        self.assertNotIn("test-key", str(rejected.exception))
        with self.assertRaises(ValueError):
            search_torznab(SearchSource("Redirect", self.url + "/redirect", "test-key"), "test")
        self.assertEqual([path for path, _ in self.requests], ["/api", "/error", "/redirect"])

    def test_parallel_torznab_and_nova_search_and_add(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication

        from mrtor.dialogs import AddDialog
        from mrtor.search_dialog import SearchDialog
        from mrtor.window import Window
        from mrtor.worker import Worker

        app = QApplication.instance() or QApplication(["MrTor test", "-platform", "offscreen"])
        self.mixed_search_gate = Barrier(2)
        plugin = self.root / "catalog.py"
        plugin.write_text(
            "from helpers import retrieve_url\n"
            "from novaprinter import prettyPrinter\n"
            "class catalog:\n"
            "    supported_categories = {'books': 'Books'}\n"
            "    def search(self, query, cat='all'):\n"
            f"        address = {self.url!r} + '/plugin?q=' + query + '&cat=' + cat\n"
            "        if retrieve_url(address) == 'fixture ready':\n"
            "            prettyPrinter(dict(name='Nova result', size=55, seeds=3,\n"
            "                link='magnet:?xt=urn:btih:1323456789abcdef0123456789abcdef01234567'))\n",
            encoding="utf-8")
        profile = self.root / "profile"
        store = Storage(profile)
        store.save_settings(Settings(download_path=str(self.root), tray=False, dht=False, upnp=False, natpmp=False,
                                     listen_ipv6=False, port=0, search_sources=[self.source],
                                     search_plugins=[SearchPlugin("Nova", str(plugin), True)]))
        store.close()
        window = Window(profile)
        worker = Worker(profile)
        worker.ready.connect(window.receive_settings)
        worker.space_checked.connect(window.space_checked)
        worker.search_finished.connect(window.search_finished)
        window.command.connect(worker.command)
        worker.start()
        window.show()
        steps = []
        failures = []

        def interact():
            dialog = app.activeModalWidget()
            try:
                if not steps and isinstance(dialog, SearchDialog):
                    self.assertEqual(dialog.providers.itemText(1), "Fixture")
                    self.assertEqual(dialog.providers.itemText(2), "Nova")
                    dialog.query.setText("test")
                    dialog.categories.setCurrentIndex(dialog.categories.findData("books"))
                    steps.append("search")
                    dialog.search()
                elif steps == ["search"] and isinstance(dialog, SearchDialog) and dialog.pending == 0:
                    titles = [dialog.table.item(row, 0).text() for row in range(dialog.table.rowCount())]
                    self.assertCountEqual(titles, ["Fixture torrent", "Fixture magnet", "Nova result"])
                    dialog.table.selectRow(titles.index("Fixture torrent"))
                    steps.append("open")
                    dialog.open_result()
                elif steps == ["search", "open"] and isinstance(dialog, AddDialog) and dialog.estimate:
                    self.assertEqual(dialog.sources, [self.payload])
                    self.assertEqual(dialog.estimate.total, len(self.data))
                    self.assertEqual(dialog.magnet.text(), "Fixture torrent")
                    dialog.form.inputs["stopped"].setChecked(True)
                    steps.append("add")
                    dialog.add_button.click()
            except Exception as exc:
                failures.append(exc)
                dialog.reject()

        timer = QTimer()
        timer.timeout.connect(interact)
        timer.start(20)
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(lambda: app.activeModalWidget().reject() if app.activeModalWidget() else None)
        timeout.start(12000)
        try:
            window.open_search()
            if failures:
                raise failures[0]
            self.assertEqual(steps, ["search", "open", "add"])
            self.assertEqual(len(worker.engine.records), 1)
            record, = worker.engine.records.values()
            self.assertTrue(record.stopped)
            self.assertEqual(record.source, self.payload)
            self.assertCountEqual([path for path, _ in self.requests], ["/api", "/plugin", "/download"])
            requests = dict(self.requests)
            self.assertEqual(requests["/api"]["cat"], ["7000"])
            self.assertEqual(requests["/plugin"], {"q": ["test"], "cat": ["books"]})
        finally:
            timer.stop()
            timeout.stop()
            window.hide()
            worker.shutdown()

            def stopped():
                app.processEvents()
                return worker.engine is None

            wait_until(stopped, timeout=5)
