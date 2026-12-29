from concurrent.futures import Future
import shutil
from ssl import SSLCertVerificationError
from urllib.error import URLError
from threading import Thread
from time import sleep, time
from . import __version__
from .updates import _version, download_webgl

from PySide6.QtCore import QObject, QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from .i18n import tr, translate_message
from .updates import STAGE_NAME, channel, check_release, stage_release


def update_error_text(exc):
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, SSLCertVerificationError) and getattr(reason, "verify_code", None) == 9:
        return tr("По часам компьютера срок действия сертификата ещё не начался. Проверьте дату и часовой пояс, синхронизируйте время Windows и повторите попытку.")
    return translate_message(str(exc))


class PortableUpdates(QObject):
    def __init__(self, window, root, worker):
        super().__init__(window)
        self.window, self.root = window, root
        self.repository = channel()
        self.release = None
        self.stage = None
        self.install = False
        self.job = None
        self.poll = QTimer(self, interval=200)
        self.poll.timeout.connect(self._finished)
        from PySide6.QtCore import QSettings
        self.cache = QSettings(window.column_settings.fileName(), QSettings.Format.IniFormat)
        self.prefix = f"release/{self.repository}/{__version__}/"
        self.latest = str(self.cache.value(self.prefix + "latest", ""))
        if (_version(self.latest) or ()) <= _version(__version__):
            self.latest = ""
        self.regular = QTimer(self, interval=60000)
        self.regular.timeout.connect(self.check)
        window.update_clicked.connect(self.clicked)
        worker.update_allowed.connect(self.preflight)
        window.show_release(self.latest, busy=not self.repository)
        if self.repository:
            QTimer.singleShot(3000, self.check)
            self.regular.start()

    def welcome(self, *_):
        from PySide6.QtWidgets import QDialog, QTextBrowser, QVBoxLayout, QPushButton
        from .i18n import language
        if self.cache.value("welcome/version") == __version__:
            return
        folder = self.root / "docs" / "v2" / language().upper().replace("-", "_")
        if not (folder / "index.md").is_file():
            return
        dialog = QDialog(self.window)
        dialog.setWindowTitle(f"MrTor v{__version__}")
        dialog.resize(650, 540)
        layout = QVBoxLayout(dialog)
        view = QTextBrowser()
        view.setOpenLinks(False)
        from PySide6.QtGui import QMovie
        from PySide6.QtWidgets import QLabel
        preview = QLabel()
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        movie = QMovie(str(folder.parent / "fluid.gif"), parent=preview)
        preview.setMovie(movie)
        preview.hide()
        def page(name):
            content = (folder / name).read_text(encoding="utf-8")
            show = name == "player.md" and movie.isValid()
            preview.setVisible(show)
            if show:
                movie.start()
            else:
                movie.stop()
            view.setMarkdown(content.replace("![WebGL](../fluid.gif)", ""))
            view.verticalScrollBar().setValue(0)
            home.setVisible(name != "index.md")
        def follow(url):
            name = url.toString()
            if name in ("https://github.com/de100x/MrTor/releases", "https://vk.ru/mrtor_channel", "https://t.me/MrTor_channel",
                        "https://max.ru/join/yaIoGW3IaBc90ptuAGwJ00qI2jMCVmBleMU5q2_-1mM"):
                QDesktopServices.openUrl(url)
            elif name in {file.name for file in folder.glob("*.md")}:
                page(name)
        view.anchorClicked.connect(follow)
        home = QPushButton("← MrTor v" + __version__)
        home.clicked.connect(lambda: page("index.md"))
        layout.addWidget(home)
        layout.addWidget(view)
        layout.addWidget(preview)
        page("index.md")
        self.welcome_dialog = dialog
        dialog.show()
        self.cache.setValue("welcome/version", __version__)

    def _run(self, kind, call, manual=False):
        future = Future()

        def run():
            try:
                future.set_result(call())
            except Exception as exc:
                future.set_exception(exc)

        self.job = (kind, future, manual)
        self.window.show_release(self.latest, True)
        self.poll.start()
        Thread(target=run, daemon=True).start()

    def check(self, manual=False):
        if not self.window.ready or self.window.vpn_pending or self.window.settings.vpn_interface:
            return
        if self.job is None and self.stage is None and not self.window.exiting:
            now = int(time())
            last = self.cache.value(self.prefix + "checked", "0")
            if not manual and str(last).isdigit() and 0 <= now - int(last) < 86400:
                return
            self.cache.setValue(self.prefix + "checked", str(now))
            self.cache.sync()
            self._run("check", lambda: check_release(self.repository), manual)

    def clicked(self):
        if not self.window.ready or self.window.vpn_pending or self.window.settings.vpn_interface:
            from .vpn import labels
            self.window.notify(labels(self.window.settings.language)[4])
            return
        if self.job or self.window.exiting:
            return
        if self.stage is not None:
            self.window.command.emit("update_preflight", None)
            return
        if self.release is None:
            self.check(manual=True)
            return
        dialog = QMessageBox(QMessageBox.Icon.Information, tr("Обновление MrTor"),
                             tr("Доступна версия {0}. После загрузки MrTor сохранит состояние раздач и перезапустится.", self.release.version),
                             QMessageBox.StandardButton.Cancel, self.window)
        install = dialog.addButton(tr("Скачать и обновить"), QMessageBox.ButtonRole.AcceptRole)
        page = dialog.addButton(tr("Релиз на GitHub"), QMessageBox.ButtonRole.ActionRole)
        dialog.exec()
        if dialog.clickedButton() is page:
            QDesktopServices.openUrl(QUrl(self.release.page))
        elif dialog.clickedButton() is install:
            release = self.release
            self.window.notify(tr("Загрузка обновления MrTor…"))
            self._run("stage", lambda: stage_release(self.root, release), True)

    def _finished(self):
        kind, future, manual = self.job
        if not future.done():
            return
        self.poll.stop()
        self.job = None
        try:
            result = future.result()
        except Exception as exc:
            self.window.show_release(self.latest)
            if manual and not self.window.exiting:
                QMessageBox.warning(self.window, tr("Обновление MrTor"),
                                    tr("Не удалось обновить MrTor. {0}", update_error_text(exc)))
            return
        if self.window.exiting:
            if kind == "stage":
                shutil.rmtree(result, ignore_errors=True)
            return
        if kind == "stage":
            required = result / "webgl-required"
            if required.is_file():
                from .i18n import language
                prompts = {
                    "ru": "Для обновления нужен совместимый модуль WebGL. Скачать его? При отказе сохранится текущая версия MrTor.",
                    "en": "This update requires a compatible WebGL pack. Download it? Declining keeps the current MrTor version.",
                    "de": "Ein kompatibles WebGL-Paket ist erforderlich. Herunterladen? Bei Ablehnung bleibt die aktuelle Version erhalten.",
                    "es": "Se necesita un módulo WebGL compatible. ¿Descargarlo? Si cancelas, conservarás la versión actual.",
                    "fr": "Un module WebGL compatible est requis. Le télécharger ? En cas de refus, la version actuelle sera conservée.",
                    "it": "Serve un modulo WebGL compatibile. Scaricarlo? Se rifiuti, manterrai la versione attuale.",
                    "pt-BR": "É necessário um módulo WebGL compatível. Baixar? Se recusar, a versão atual será mantida.",
                    "pl": "Potrzebny jest zgodny moduł WebGL. Pobrać? Odmowa zachowa obecną wersję MrTor.",
                    "tr": "Uyumlu bir WebGL paketi gerekiyor. İndirilsin mi? Reddederseniz mevcut sürüm korunur.",
                }
                size = int(required.read_text("ascii")) / 1048576
                self.stage = result
                answer = QMessageBox.question(self.window, tr("Обновление MrTor"),
                                              prompts[language()] + f" ({size:.1f} MiB)",
                                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                              QMessageBox.StandardButton.No)
                self.stage = None
                if (answer != QMessageBox.StandardButton.Yes or self.window.exiting
                        or self.window.vpn_pending or self.window.settings.vpn_interface):
                    shutil.rmtree(result, ignore_errors=True)
                    return
                release = self.release
                self._run("stage", lambda: download_webgl(result, release), True)
                return
            self.stage = result
            self.window.command.emit("update_preflight", None)
            return
        previous = self.latest
        self.release = result
        self.latest = result.version if result else ""
        self.cache.setValue(self.prefix + "latest", self.latest)
        self.window.show_release(self.latest)
        if result and self.latest != previous:
            self.window.notify(tr("Доступна версия MrTor {0}.", result.version))
        if manual:
            if result:
                self.clicked()
            else:
                QMessageBox.information(self.window, tr("Обновление MrTor"), tr("Установлена последняя версия."))

    def preflight(self, allowed):
        if self.stage is None:
            return
        if allowed:
            self.install = True
            self.window.exit_app()
        else:
            self.window.show_release(self.release.version)
            QMessageBox.information(self.window, tr("Обновление MrTor"),
                                    tr("Дождитесь завершения текущей операции с раздачами и нажмите «Обновить» ещё раз."))

    def status(self, name):
        if not STAGE_NAME.fullmatch(name):
            return
        stage = self.root / name
        if not stage.is_dir() or stage.resolve().parent != self.root:
            return
        error = stage / "error.txt"
        if error.is_file():
            self.window.notify(tr("Обновление прервано. {0}", translate_message(error.read_text(encoding="utf-8"))))
        elif (stage / "installed.txt").is_file():
            self.window.notify(tr("MrTor обновлён. Состояние раздач восстановлено."))

            def cleanup():
                # The updater may still be releasing its executable and DLLs.
                for _ in range(10):
                    shutil.rmtree(stage, ignore_errors=True)
                    if not stage.exists():
                        return
                    sleep(1)

            Thread(target=cleanup, daemon=True).start()
