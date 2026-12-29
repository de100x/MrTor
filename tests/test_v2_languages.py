import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from mrtor.i18n import LANGUAGES, language, set_language
from mrtor.web import localized_page


class V2Languages(unittest.TestCase):
    def test_web_templates(self):
        for code, _ in LANGUAGES:
            for name in ("login.html", "player.html", "webui.html"):
                page = localized_page(name, code)
                self.assertIn(f'lang="{code}"', page)
                self.assertNotIn("{{language_picker}}", page)
                self.assertEqual(set(re.findall(r'<option value="([^"]+)">', page.split('</select>')[0])),
                                 set(dict(LANGUAGES)))

    def test_desktop_dialogs(self):
        from PySide6.QtWidgets import QApplication, QAbstractButton, QLabel, QWidget
        from mrtor.config import Settings
        from mrtor.dialogs import SettingsDialog
        from mrtor.download_dialog import DownloadDialog
        from mrtor.profile_dialog import ProfileDialog
        from mrtor.diagnostic_dialog import DiagnosticsDialog
        from mrtor.health_dialog import LABELS
        from mrtor.password_link import LABELS as generator_labels, URL
        previous = language()
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"), TemporaryDirectory() as folder:
            app = QApplication.instance() or QApplication([])
            parent = QWidget()
            parent.profile = Path(folder)
            parent.settings = Settings()
            downloader = DownloadDialog(parent)
            try:
                for code, _ in LANGUAGES:
                    set_language(code)
                    parent.settings = Settings(language=code)
                    downloader.retranslate()
                    self.assertEqual(len(LABELS[code].split("|")), 16)
                    dialogs = (SettingsDialog(parent, parent.settings), ProfileDialog(parent), DiagnosticsDialog(parent))
                    for dialog in dialogs[:2]:
                        link, = dialog.findChildren(QLabel, "passwordGenerator")
                        self.assertTrue(link.openExternalLinks())
                        self.assertIn(generator_labels[code], link.text())
                        self.assertEqual(URL, "https://paswo.ru/length/12-characters/")
                        self.assertEqual(re.findall('href="([^"]+)"', link.text()), [URL])
                    self.assertFalse(dialogs[2].findChildren(QLabel, "passwordGenerator"))
                    for dialog in (*dialogs, downloader):
                        texts = [w.text() for w in dialog.findChildren(QWidget) if isinstance(w, (QLabel, QAbstractButton))]
                        if code != "ru":
                            self.assertNotRegex(" ".join(texts), "[а-яА-ЯёЁ]")
                    for dialog in dialogs:
                        dialog.reject()
                        dialog.deleteLater()
                    app.processEvents()
            finally:
                set_language(previous)
                parent.close()
