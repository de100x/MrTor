from concurrent.futures import Future
import shutil
from ssl import SSLCertVerificationError
from urllib.error import URLError
from threading import Thread
from time import sleep

from PySide6.QtCore import QObject, QTimer, QUrl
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
        self.regular = QTimer(self, interval=6 * 60 * 60 * 1000)
        self.regular.timeout.connect(self.check)
        window.update_clicked.connect(self.clicked)
        worker.update_allowed.connect(self.preflight)
        window.show_release(visible=bool(self.repository))
        if self.repository:
            QTimer.singleShot(3000, self.check)
            self.regular.start()

    def _run(self, kind, call, manual=False):
        future = Future()

        def run():
            try:
                future.set_result(call())
            except Exception as exc:
                future.set_exception(exc)

        self.job = (kind, future, manual)
        self.window.show_release(self.release.version if self.release else "", True)
        self.poll.start()
        Thread(target=run, daemon=True).start()

    def check(self, manual=False):
        if self.job is None and self.stage is None and not self.window.exiting:
            self._run("check", lambda: check_release(self.repository), manual)

    def clicked(self):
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
            self.window.show_release(self.release.version if self.release else "")
            if manual and not self.window.exiting:
                QMessageBox.warning(self.window, tr("Обновление MrTor"),
                                    tr("Не удалось обновить MrTor. {0}", update_error_text(exc)))
            return
        if self.window.exiting:
            if kind == "stage":
                shutil.rmtree(result, ignore_errors=True)
            return
        if kind == "stage":
            self.stage = result
            self.window.command.emit("update_preflight", None)
            return
        previous = self.release
        self.release = result
        self.window.show_release(result.version if result else "")
        if result and result != previous:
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
