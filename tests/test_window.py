import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class WindowTest(unittest.TestCase):
    def test_window_lifecycle(self):
        root = Path(__file__).resolve().parents[1]
        env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(root)}
        result = subprocess.run([sys.executable, __file__], cwd=root, env=env,
                                capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_protocol_sources_are_normalized_and_do_not_accept_extra_arguments(self):
        from mrtor.__main__ import _launch_sources

        query = "?xt=urn:btih:0abcdef0123456789abcdef0123456789abcdef0&dn=Fixture%20name&tr=https%3A%2F%2Fexample.test"
        self.assertEqual(_launch_sources([], ["MrTor://Add" + query]), ["magnet:" + query])
        self.assertEqual(_launch_sources([], ["mrtor://add/" + query]), ["magnet:" + query])
        self.assertEqual(_launch_sources([], ["magnet:" + query]), ["magnet:" + query])
        self.assertEqual(_launch_sources([], ["mrtor://"]), [])
        self.assertEqual(_launch_sources(["A file.torrent", "mrtor://add" + query], None),
                         [str(Path("A file.torrent").resolve()), "magnet:" + query])
        for invalid in ([], ["mrtor://other?" + query[1:]], ["C:/outside.torrent"],
                        ["magnet:" + query, "--profile", "elsewhere"], ['magnet:?dn="file.torrent"']):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                _launch_sources([], invalid)


def run_window():
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QDesktopServices, QStyleHints
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QFileDialog, QLabel, QMenu, QMessageBox, QPushButton

    import mrtor.__main__ as entry
    from mrtor.config import Settings
    from mrtor.desktop import WindowsAutostart
    from mrtor.dialogs import AboutDialog, SettingsDialog
    from mrtor.storage import Storage
    from mrtor.window import Window
    from test_client import torrent

    stages = []
    secondary = []
    link = "magnet:?xt=urn:btih:0abcdef0123456789abcdef0123456789abcdef0&dn=Fixture"

    class TestWindow(Window):
        def __init__(self, profile, *, portable_downloads=None):
            super().__init__(profile, portable_downloads=profile / "Downloads")
            self.chosen_downloads = profile / "chosen folder"

        def receive_settings(self, data):
            super().receive_settings(data)
            if not stages:
                assert QApplication.instance().property("mrtorDark") is True
                self.initial_icon = self.settings_button.icon().cacheKey()
                stages.append("ready")
                QTimer.singleShot(10, self.choose_default_folder)
            elif stages[-1] == "saving light":
                assert self.settings.download_path == str(self.chosen_downloads)
                assert self.settings.theme == "light"
                assert QApplication.instance().property("mrtorDark") is False
                assert self.settings_button.icon().cacheKey() != self.initial_icon
                stages.append("light")
                QTimer.singleShot(10, self.select_system_theme)
            elif stages[-1] == "saving system":
                assert self.settings.theme == "system"
                assert self.settings.language == "en"
                assert self.title.text() == "Transfers" and self.settings_button.text() == "Settings"
                assert self.tabs.tabText(4) == "History"
                assert self.model.headerData(0, Qt.Orientation.Horizontal) == "Name"
                assert SettingsDialog(self, self.settings).tree.topLevelItem(0).text(0) == "General"
                network = SettingsDialog(self, self.settings, "connection")
                assert all(network.forms[1].inputs[key].isChecked() for key in ("listen_ipv6", "peers_ipv6"))
                assert not network.forms[1].inputs["outgoing_utp"].isChecked()
                assert any(label.text() == "Allow outgoing uTP" for label in network.findChildren(QLabel))
                web = SettingsDialog(self, self.settings, "web")
                assert web.tree.currentItem().text(0) == "WebUI and API"
                assert not web.forms[3].inputs["web_enabled"].isChecked()
                assert AboutDialog(self).windowTitle() == "About · MrTor"
                for scheme, dark in ((Qt.ColorScheme.Dark, True), (Qt.ColorScheme.Light, False)):
                    with patch.object(QStyleHints, "colorScheme", return_value=scheme):
                        QApplication.styleHints().colorSchemeChanged.emit(scheme)
                        QApplication.processEvents()
                        assert QApplication.instance().property("mrtorDark") is dark
                self.remaining_languages = iter([("fr", "Paramètres"), ("pt-BR", "Configurações"),
                                                 ("pl", "Ustawienia"), ("it", "Impostazioni"),
                                                 ("de", "Einstellungen"), ("es", "Ajustes"),
                                                 ("tr", "Ayarlar"), ("ru", "Настройки"), ("en", "Settings")])
                stages.append("switching languages")
                self.next_language()
            elif stages[-1] == "switching languages":
                assert self.settings.language == self.language_combo.currentData() == self.expected_code
                assert self.settings_button.text() == self.expected_label
                assert self.settings.theme == "system"
                pages = SettingsDialog(self, self.settings)
                pages.section_filter.setText("zzzz-404")
                assert pages.stack.currentWidget() == pages.empty_results
                pages.section_filter.setText("IPv6")
                assert pages.stack.currentWidget() != pages.empty_results
                assert not dict(pages.keys)["connection"].isHidden()
                pages.section_filter.clear()
                assert all(not item.isHidden() for _, item in pages.keys)
                pages.deleteLater()
                self.next_language()

        def next_language(self):
            choice = next(self.remaining_languages, None)
            if choice is None:
                stages[-1] = "settings saved"
                QTimer.singleShot(10, self.check_statistics)
                return
            self.expected_code, self.expected_label = choice
            index = self.language_combo.findData(self.expected_code)
            assert index >= 0
            self.language_combo.setCurrentIndex(index)
            self.language_combo.activated.emit(index)

        def check_statistics(self):
            def inspect():
                modal = QApplication.activeModalWidget()
                assert modal.windowTitle() == "Statistics · MrTor"
                if modal.labels["current-stats", "downloadedBytes"].text() == "—":
                    QTimer.singleShot(30, inspect)
                    return
                assert modal.labels["current-stats", "downloadedBytes"].text() == "0 B"
                assert not modal.chart.grab().isNull()
                modal.reject()

            QTimer.singleShot(30, inspect)
            self.open_statistics()
            self.check_space_dialog()

        def choose_default_folder(self):
            def fill():
                modal = QApplication.activeModalWidget()
                if sys.platform == "win32":
                    assert modal.forms[0].inputs["autostart"].isChecked()
                    assert any("Windows отключила автозапуск" in label.text() for label in modal.findChildren(QLabel))
                    register_links = next(button for button in modal.findChildren(QPushButton)
                                          if button.text() == "Зарегистрировать magnet: и mrtor://")
                    with patch("mrtor.window.register_windows_protocols") as register, \
                            patch.object(QDesktopServices, "openUrl", return_value=True) as open_url:
                        register_links.click()
                        register.assert_called_once_with(self.profile)
                        assert open_url.call_args.args[0].toString().startswith("ms-settings:defaultapps")
                entry = modal.forms[0].inputs["download_path"]
                reset = next(widget for widget in modal.stack.currentWidget().findChildren(QPushButton)
                             if widget.text() == "Использовать Downloads рядом с MrTor.exe")
                reset.click()
                assert entry.text() == str(self.portable_downloads)
                with patch.object(QFileDialog, "getExistingDirectory", return_value=str(self.chosen_downloads)):
                    entry.parentWidget().findChild(QPushButton).click()
                assert entry.text() == str(self.chosen_downloads)
                chooser = modal.forms[0].inputs["theme"]
                chooser.setCurrentIndex(chooser.findData("light"))
                stages.append("saving light")
                modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

            QTimer.singleShot(10, fill)
            with patch("mrtor.window.windows_autostart_state", return_value=WindowsAutostart(True, True, True)), \
                    patch("mrtor.window.set_autostart") as register:
                self.open_settings()
                if sys.platform == "win32":
                    register.assert_called_once_with(True, self.profile)

        def select_system_theme(self):
            def fill():
                modal = QApplication.activeModalWidget()
                chooser = modal.forms[0].inputs["theme"]
                chooser.setCurrentIndex(chooser.findData("system"))
                chooser = modal.forms[0].inputs["language"]
                chooser.setCurrentIndex(chooser.findData("en"))
                transport = modal.forms[1].inputs["outgoing_utp"]
                assert transport.isChecked()
                transport.setChecked(False)
                stages.append("saving system")
                modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

            QTimer.singleShot(10, fill)
            self.open_settings()

        def check_space_dialog(self):
            fixture = self.profile / "fixture.torrent"
            payload, expected = torrent(self.profile, "preflight.bin")
            fixture.write_bytes(payload)
            alternate = self.profile / "alternate"
            alternate.mkdir()

            def inspect_dialog():
                dialog = QApplication.activeModalWidget()
                if dialog is None or dialog.estimate is None:
                    QTimer.singleShot(30, inspect_dialog)
                    return
                assert dialog.estimate.total == len(expected)
                if dialog.estimate.folder != alternate:
                    assert dialog.estimate.insufficient
                    assert dialog.add_button.text() == "Add paused"
                    assert dialog.space_warning.isVisible()
                    dialog.form.inputs["path"].setText(str(alternate))
                    QTimer.singleShot(30, inspect_dialog)
                    return
                assert not dialog.estimate.insufficient
                assert dialog.add_button.text() == "Add"
                assert not dialog.space_warning.isVisible()
                stages.append("space checked")
                dialog.reject()

            def available(path):
                return SimpleNamespace(free=len(expected) if path == alternate else 0)

            QTimer.singleShot(30, inspect_dialog)
            with patch("mrtor.disk_space.disk_usage", side_effect=available):
                self.accept_sources([str(fixture)])
            self.submit_magnet()

        def submit_magnet(self):
            custom_url = "mrtor://add" + link.removeprefix("magnet:")
            secondary.append(subprocess.Popen([sys.executable, "-m", "mrtor", "--profile", str(self.profile),
                                               "--open-url", custom_url]))

            def fill():
                modal = QApplication.activeModalWidget()
                if modal is None:
                    QTimer.singleShot(30, fill)
                    return
                assert modal.sources == [link]
                modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

            QTimer.singleShot(30, fill)

        def check_removal_menu(self):
            self.table.clearSelection()
            index = self.model.index(0, 0)
            inspected = []

            class CancelDialog(QMessageBox):
                def exec(self):
                    assert self.defaultButton() == self.button(QMessageBox.StandardButton.No)
                    assert self.informativeText() == "Fixture"
                    inspected.append(self.windowTitle())
                    return QMessageBox.StandardButton.No

            class InspectMenu(QMenu):
                def exec(self, _):
                    labels = ["Remove torrent", "Delete files from disk", "Remove torrent and files"]
                    actions = self.actions()[-3:]
                    assert [action.text() for action in actions] == [label + "…" for label in labels]
                    for action in actions:
                        action.trigger()
                    assert inspected == labels

            with patch("mrtor.window.QMenu", InspectMenu), patch("mrtor.window.QMessageBox", CancelDialog):
                self._transfer_menu(self.table.visualRect(index).center())
            assert len(inspected) == 3

        def snapshot(self, rows, speed):
            super().snapshot(rows, speed)
            if not rows:
                return
            if stages[-1] == "space checked":
                stages.append("added")
                self.table.selectRow(0)
                self._change("pause")
            elif stages[-1] == "added" and rows[0].state == "stopped":
                stages.append("paused")
                self.tabs.setCurrentIndex(4)
            elif stages[-1] == "paused" and self.detail_table.rowCount() >= 2:
                self.check_removal_menu()
                self.search.setText("fixture does not match")
                if not self.model.rowCount():
                    stages.append("filtered")
                self.exit_app()

    entry.Window = TestWindow
    runtime = Path(".runtime").resolve()
    runtime.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=runtime) as temp:
        profile = Path(temp)
        store = Storage(profile)
        settings = Settings(download_path=str(profile / "downloads"), dht=False, upnp=False, natpmp=False, tray=False)
        saved = settings.pack()
        del saved["outgoing_utp"]
        store.set("settings", json.dumps(saved))
        store.close()
        assert entry.main(["--profile", str(profile)]) == 0
        assert stages == ["ready", "saving light", "light", "saving system", "settings saved", "space checked", "added", "paused", "filtered"], stages
        assert secondary[0].wait(timeout=3) == 0
        store = Storage(profile)
        try:
            transfer, = store.transfers()
            assert transfer.name == "Fixture" and transfer.stopped and transfer.resume is not None
            assert Path(store.settings().download_path) == Path(transfer.path) == profile / "chosen folder"
            assert store.settings().theme == "system"
            assert store.settings().language == "en"
            assert not store.settings().outgoing_utp
        finally:
            store.close()


if __name__ == "__main__":
    run_window()
