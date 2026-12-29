import argparse
import hashlib
import json
import ssl
import sys
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, QStandardPaths, QThread, QTimer, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMessageBox

from . import __version__
from .config import PORTABLE_DOWNLOADS
from .i18n import localized, set_language, system_language, tr, translate_message
from .storage import DATABASE, LEGACY_DATABASE
from .theme import apply_theme
from .update_dialog import PortableUpdates
from .updates import apply_update, backup_profile, launch_update
from .window import Window
from .worker import Worker


class SingleInstance(QObject):
    received = Signal(object)

    def __init__(self, profile):
        super().__init__()
        self.lock = QLockFile(str(profile / "instance.lock"))
        self.lock.setStaleLockTime(0)
        digest = hashlib.sha256(str(profile).casefold().encode()).hexdigest()[:32]
        self.name = f"mrtor-torrent-{digest}"
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._clients)

    def open(self):
        if not self.lock.tryLock(250):
            return False
        QLocalServer.removeServer(self.name)
        if not self.server.listen(self.name):
            self.lock.unlock()
            raise OSError(self.server.errorString())
        return True

    def forward(self, sources):
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(1500):
            return False
        socket.write(json.dumps(sources).encode("utf-8") + b"\n")
        socket.flush()
        if socket.bytesToWrite():
            socket.waitForBytesWritten(1500)
        socket.disconnectFromServer()
        return True

    def _clients(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.setReadBufferSize(1024 * 1024)
            socket.readyRead.connect(lambda client=socket: self._receive(client))
            socket.disconnected.connect(socket.deleteLater)
            self._receive(socket)

    def _receive(self, socket):
        if not socket.canReadLine():
            if socket.bytesAvailable() >= 1024 * 1024:
                socket.abort()
            return
        try:
            sources = json.loads(bytes(socket.readLine()))
            if isinstance(sources, list) and all(isinstance(item, str) for item in sources):
                self.received.emit(sources)
        except (ValueError, UnicodeError):
            pass

    def close(self):
        self.server.close()
        self.lock.unlock()


def _link_source(url):
    scheme, _, address = url.partition(":")
    if scheme.lower() == "mrtor":
        if address in ("//", "///"):
            return None
        target, separator, query = address.partition("?")
        # Windows Shell can insert a slash between the authority and the query.
        address = separator + query if target.lower() in ("//add", "//add/") else ""
    if scheme.lower() in ("mrtor", "magnet") and address.startswith("?") and len(address) > 1:
        if not any(ord(character) < 32 or character in '"#' for character in address):
            return "magnet:" + address
    raise ValueError("Некорректная ссылка magnet: или mrtor://.")


def _launch_sources(files, url_arguments):
    if url_arguments is not None:
        # A protocol command accepts one URL. Never interpret text from it as CLI options or paths.
        if len(url_arguments) != 1:
            raise ValueError("Некорректная ссылка magnet: или mrtor://.")
        link = _link_source(url_arguments[0])
        return [link] if link else []
    sources = []
    for item in files:
        if item.lower().startswith(("magnet:", "mrtor:")):
            link = _link_source(item)
            if link:
                sources.append(link)
        else:
            sources.append(str(Path(item).resolve()))
    return sources


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    portable_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None
    if portable_root is not None and sys.platform == "win32":
        if len(args) == 4 and args[0] == "--mrtor-apply-update":
            return apply_update(*args[1:])
        if args == ["--mrtor-webgl-probe"]:
            from PySide6.QtCore import Qt
            from .media_dialog import Spectrum
            QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
            app = QApplication([sys.argv[0]])
            widget = Spectrum(None)
            widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            widget.show()
            widget.enable_fluid()
            if widget.fluid is None:
                return 4
            def check_gl():
                if widget.pulse.isActive():
                    widget.fluid.page().runJavaScript(
                        "tick([1,0,0,0,1,0,0,0,1]) && gl.getError() === 0",
                        lambda ok: app.exit(0 if ok else 5))
                else:
                    QTimer.singleShot(100, check_gl)
            QTimer.singleShot(100, check_gl)
            QTimer.singleShot(15000, lambda: app.exit(6))
            return app.exec()
        if len(args) == 2 and args[0] == "--mrtor-update-probe":
            app = QApplication([sys.argv[0]])
            if args[1] != __version__ or not app.platformName():
                return 1
            try:
                ssl.create_default_context()
            except OSError:
                return 3
            return 0
    if len(args) == 3 and args[0] == "--mrtor-plugin-worker":
        from .plugin_host import main as plugin_main

        return plugin_main(*args[1:])
    locale = system_language()
    parser = argparse.ArgumentParser(prog="mrtor", description=localized("MrTor — BitTorrent-клиент", locale))
    parser.add_argument("--profile", type=Path, help=localized("Папка профиля", locale))
    parser.add_argument("--minimized", action="store_true", help=localized("Запустить в трее", locale))
    parser.add_argument("--mrtor-update-status", default="", help=argparse.SUPPRESS)
    parser.add_argument("--version", action="version", version=f"MrTor {__version__}")
    parser.add_argument("--add", action="append", default=[], metavar="SOURCE",
                        help=localized("Добавить", locale) + " (.torrent, magnet:, mrtor://) · --add SOURCE [--add SOURCE …]")
    parser.add_argument("sources", nargs="*", help=localized("Источник раздачи", locale) + " (.torrent, magnet:, mrtor://)")
    url_arguments = None
    if "--open-url" in args:
        index = args.index("--open-url")
        args, url_arguments = args[:index], args[index + 1:]
    options = parser.parse_args(args)
    from PySide6.QtCore import Qt
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication([sys.argv[0]])
    app.setApplicationName("MrTor")
    app.setApplicationDisplayName("MrTor")
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    set_language(system_language())
    apply_theme("dark")
    try:
        sources = _launch_sources([*options.sources, *options.add], url_arguments)
    except (OSError, ValueError) as exc:
        QMessageBox.warning(None, tr("Источник раздачи"), translate_message(str(exc)))
        return 2
    if portable_root is not None:
        profile = options.profile or portable_root / "Data"
    elif options.profile is not None:
        profile = options.profile
    else:
        profile = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        previous = profile.with_name("KilTorrent")
        if not (profile / DATABASE).exists() and (previous / LEGACY_DATABASE).is_file():
            profile = previous
    profile = profile.expanduser().resolve()
    try:
        profile.mkdir(parents=True, exist_ok=True)
        instance = SingleInstance(profile)
        if not instance.open():
            if instance.forward(sources):
                return 0
            raise OSError("Профиль занят другим экземпляром приложения")
    except OSError as exc:
        QMessageBox.critical(None, tr("Запуск MrTor"), translate_message(str(exc)))
        return 1

    portable_downloads = portable_root / PORTABLE_DOWNLOADS if portable_root is not None else None
    window = Window(profile, portable_downloads=portable_downloads)
    instance.received.connect(lambda items: window.accept_sources(items) if items else window.activate())
    thread = QThread()
    worker = Worker(profile, portable_root)
    updates = PortableUpdates(window, portable_root, worker) if portable_root is not None and sys.platform == "win32" else None
    worker.moveToThread(thread)
    thread.started.connect(worker.start)
    worker.ready.connect(window.receive_settings)
    if updates is not None and not options.minimized:
        worker.ready.connect(updates.welcome)
    worker.settings_changed.connect(window.receive_settings)
    worker.notification.connect(window.notify)
    worker.snapshot.connect(window.snapshot)
    worker.details.connect(window.show_details)
    worker.copied_magnet.connect(window.copy_magnet)
    worker.differences.connect(window.show_differences)
    worker.diagnostics.connect(window.show_diagnostics)
    worker.imported_library.connect(window.library_result)
    worker.migration_finished.connect(window.migration_result)
    worker.space_checked.connect(window.space_checked)
    worker.statistics.connect(window.statistics_ready)
    worker.search_finished.connect(window.search_finished)
    worker.playback_context.connect(window.set_playback_context)
    worker.playback_url.connect(window.open_playback)
    failures = []
    checkpoints = []
    worker.failed.connect(failures.append)
    worker.checkpoint_saved.connect(checkpoints.append)
    if updates is not None and options.mrtor_update_status:
        worker.ready.connect(lambda _: updates.status(options.mrtor_update_status))
    window.command.connect(worker.command)
    window.lan_request.connect(worker.service_request)
    window.closing.connect(worker.shutdown)
    worker.stopped.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(lambda: app.exit(0))
    thread.start()
    if not options.minimized or window.tray is None or sources:
        window.show()
    if sources:
        QTimer.singleShot(0, lambda: window.accept_sources(sources))
    exit_code = app.exec()
    thread.wait()
    update_error = None
    if updates is not None and updates.install and not failures:
        try:
            if checkpoints != [True]:
                raise OSError(tr("Состояние раздач не сохранено полностью. Обновление отложено."))
            backup_profile(profile, DATABASE, updates.stage)
            launch_update(updates.stage, profile, updates.release.version)
        except Exception as exc:
            update_error = str(exc)
    instance.close()
    if update_error:
        QMessageBox.warning(window, tr("Обновление MrTor"), update_error)
        return 1
    if failures:
        QMessageBox.critical(window, tr("Запуск MrTor"), translate_message(failures[0]))
        return 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
