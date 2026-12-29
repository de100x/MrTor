from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from array import array
from math import sin, pi

from PySide6.QtWidgets import QApplication, QTextBrowser
from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QAudioBuffer, QVideoFrame
from PySide6.QtGui import QImage
from mrtor.window import Window
from mrtor.theme import apply_theme, tone
from mrtor.media_dialog import MediaDialog
from mrtor.update_dialog import PortableUpdates
from mrtor import __version__


class DesktopRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["desktop", "-platform", "offscreen"])

    def test_daily_and_guides(self):
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            window.ready = True
            updates = PortableUpdates(window, Path("portable"), Mock())
            self.assertEqual(window.update_button.text(), "v" + __version__)
            updates._run = Mock()
            with patch("mrtor.update_dialog.time", return_value=200000):
                updates.check()
                updates.check()
                self.assertEqual(updates._run.call_count, 1)
            with patch("mrtor.update_dialog.time", return_value=286400):
                updates.check()
                updates.check(manual=True)
                self.assertEqual(updates._run.call_count, 3)
            updates.cache.setValue(updates.prefix + "latest", "3.0.0")
            other = PortableUpdates(window, Path("portable"), Mock())
            self.assertIn("→ v3.0.0", window.update_button.text())
            updates.welcome()
            view = updates.welcome_dialog.findChild(QTextBrowser)
            view.anchorClicked.emit(QUrl("player.md"))
            self.assertIn("F11", view.toPlainText())
            self.assertIn("MrTor-WebGL-",view.toPlainText())
            from PySide6.QtGui import QMovie
            movie = updates.welcome_dialog.findChild(QMovie)
            self.assertTrue(movie.isValid())
            self.assertGreater(movie.frameCount(),1)
            self.assertEqual(movie.state(), QMovie.MovieState.Running)
            view.anchorClicked.emit(QUrl("index.md"))
            self.assertEqual(movie.state(), QMovie.MovieState.NotRunning)
            with patch("mrtor.update_dialog.QDesktopServices.openUrl") as launch:
                for url in ("https://vk.ru/mrtor_channel",
                            "https://max.ru/join/yaIoGW3IaBc90ptuAGwJ00qI2jMCVmBleMU5q2_-1mM"):
                    view.anchorClicked.emit(QUrl(url))
                    launch.assert_called_with(QUrl(url))
                view.anchorClicked.emit(QUrl("https://example.org/"))
                self.assertEqual(launch.call_count, 2)
            updates.welcome_dialog.close()
            for skin in ("oldschool", "retro", "dark"):
                apply_theme(skin)
                if skin == "oldschool":
                    self.assertEqual(tone("window"), "#ffffff")
            window.ready = False
            window.deleteLater()
            self.app.sendPostedEvents(None, 52)

    def test_old_port_notice_only(self):
        from dataclasses import replace
        with TemporaryDirectory() as folder:
            window = Window(Path(folder))
            window.notify("Не удалось открыть входящий порт. TCP 51413")
            window.receive_settings(replace(window.settings, port=51433).pack())
            self.assertFalse(window.notice.text())
            self.assertFalse(window.notice.toolTip())
            self.assertFalse(window.last_notice)
            window.notify("Other warning")
            window.receive_settings(replace(window.settings, port=51434).pack())
            self.assertEqual(window.last_notice, "Other warning")
            window.deleteLater()
            self.app.sendPostedEvents(None, 52)

    def test_player(self):
        dialog = MediaDialog(None)
        dialog.screen.setCurrentIndex(1)
        dialog.show()
        samples = array("h", (int(10000*sin(2*pi*440*i/48000)) for i in range(1024)))
        if dialog.sink:
            samples = array("f", (n/32768 for n in samples for _ in range(2)))
        dialog.spectrum.sample(QAudioBuffer(samples.tobytes(), dialog.tap.format()))
        self.assertEqual(dialog.spectrum.levels.index(max(dialog.spectrum.levels)), 3)
        dialog.mute()
        self.assertTrue(dialog.audio.isMuted())
        with TemporaryDirectory() as folder:
            dialog.set_context("key", 1, folder, "movie.mp4", [])
            image = QImage(120, 80, QImage.Format.Format_RGB32)
            image.fill(0)
            dialog.player.videoSink().setVideoFrame(QVideoFrame(image))
            dialog.snapshot()
            self.assertEqual(len(list(Path(folder).glob("*.png"))), 1)
            dialog.set_context("key", 2, folder, "b.wav", [(1,"a.wav"), (2,"b.wav")])
            self.assertEqual(dialog.playlist.currentIndex(), 1)
            with patch.object(dialog, "select") as select:
                dialog.step(1)
                select.assert_called_once_with(0)
        dialog.close()
