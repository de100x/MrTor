from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout

from .i18n import tr


class MediaDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.resize(880, 550)
        self.browser_url = QUrl()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.7)
        self.player.setAudioOutput(self.audio)
        layout = QVBoxLayout(self)
        video = QVideoWidget(self)
        video.setMinimumSize(320, 180)
        self.player.setVideoOutput(video)
        layout.addWidget(video, 1)

        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setAccessibleName(tr("Позиция видео"))
        self.seek.setRange(0, 1000)
        self.seek.setEnabled(False)
        self.seek.sliderMoved.connect(self._seek)
        self.player.seekableChanged.connect(self.seek.setEnabled)
        self.player.positionChanged.connect(self._position)
        self.player.durationChanged.connect(lambda _: self._position(self.player.position()))
        layout.addWidget(self.seek)

        row = QHBoxLayout()
        self.toggle = QPushButton()
        self.toggle.clicked.connect(self._toggle)
        self.player.playbackStateChanged.connect(self._state)
        self._state(QMediaPlayer.PlaybackState.StoppedState)
        row.addWidget(self.toggle)
        self.clock = QLabel("0:00 / 0:00")
        row.addWidget(self.clock)
        row.addStretch()
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setAccessibleName(tr("Громкость"))
        volume.setRange(0, 100)
        volume.setValue(70)
        volume.setMaximumWidth(105)
        volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100))
        row.addWidget(volume)
        browser = QPushButton(tr("Открыть в браузере"))
        browser.clicked.connect(self._open_browser)
        row.addWidget(browser)
        layout.addLayout(row)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.errorOccurred.connect(lambda _, detail: self.status.setText(tr("Ошибка воспроизведения. {0}", detail)))
        self.finished.connect(lambda _: self.player.setSource(QUrl()))

    def play_stream(self, browser_url, media_url, name):
        self.browser_url = QUrl(browser_url)
        self.setWindowTitle(tr("Просмотр · {0}", name))
        self.status.setText(tr("Загрузка видео…"))
        self.player.setSource(QUrl(media_url))
        self.player.play()
        self.show()
        self.raise_()
        self.activateWindow()

    def _open_browser(self):
        self.player.pause()
        QDesktopServices.openUrl(self.browser_url)

    def _state(self, state):
        self.toggle.setText(tr("Приостановить" if state == QMediaPlayer.PlaybackState.PlayingState else "Воспроизвести"))

    def _toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _seek(self, value):
        self.player.setPosition(self.player.duration() * value // 1000)

    def _position(self, position):
        duration = self.player.duration()
        if duration and not self.seek.isSliderDown():
            self.seek.setValue(min(1000, position * 1000 // duration))
        times = [f"{value // 60000}:{value // 1000 % 60:02d}" for value in (position, duration)]
        self.clock.setText(" / ".join(times))

    def _status(self, status):
        states = QMediaPlayer.MediaStatus
        if status in (states.LoadingMedia, states.BufferingMedia, states.StalledMedia):
            self.status.setText(tr("Загрузка видео…"))
        elif status in (states.LoadedMedia, states.BufferedMedia, states.EndOfMedia):
            self.status.clear()
