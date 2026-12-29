from datetime import datetime
from pathlib import Path
from math import sin, cos, pi
from PySide6.QtCore import QTimer, QPointF, QIODevice, QFile
from PySide6.QtGui import QPainter, QColor, QRadialGradient, QShortcut, QKeySequence
from PySide6.QtMultimedia import QAudioSink, QMediaDevices, QAudioBufferOutput, QAudioFormat, QMediaMetaData
from PySide6.QtWidgets import QComboBox, QStackedWidget, QWidget, QStyle, QToolButton
from .i18n import language
from PySide6.QtCore import Qt, QUrl

from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout

from .i18n import tr


LABELS = {
    "ru":"Стоп|Снимок кадра|Во весь экран|Звуковая дорожка|Субтитры|Выкл.|Плейлист|Назад|Далее|Ошибка сохранения",
    "en":"Stop|Screenshot|Full screen|Audio track|Subtitles|Off|Playlist|Previous|Next|Save failed",
    "de":"Stopp|Bild speichern|Vollbild|Tonspur|Untertitel|Aus|Wiedergabeliste|Zurück|Weiter|Speichern fehlgeschlagen",
    "fr":"Arrêter|Capture|Plein écran|Piste audio|Sous-titres|Désactivés|Liste de lecture|Précédent|Suivant|Échec de l’enregistrement",
    "es":"Detener|Captura|Pantalla completa|Pista de audio|Subtítulos|Desactivados|Lista|Anterior|Siguiente|Error al guardar",
    "it":"Ferma|Istantanea|Schermo intero|Traccia audio|Sottotitoli|Disattivati|Playlist|Precedente|Successivo|Salvataggio fallito",
    "pt-BR":"Parar|Captura|Tela cheia|Faixa de áudio|Legendas|Desativadas|Lista|Anterior|Próxima|Falha ao salvar",
    "pl":"Stop|Zrzut ekranu|Pełny ekran|Ścieżka audio|Napisy|Wyłączone|Lista|Poprzedni|Następny|Błąd zapisu",
    "tr":"Durdur|Ekran görüntüsü|Tam ekran|Ses parçası|Altyazılar|Kapalı|Oynatma listesi|Önceki|Sonraki|Kaydetme hatası"
}


class Spectrum(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.levels = [0.] * 9
        self.running = False
        self.phase = 0.
        self.fluid = None
        self.pending = False
        self.pulse = QTimer(self, interval=33)
        self.pulse.timeout.connect(self.render_fluid)

    def enable_fluid(self):
        if self.fluid is not None:
            return
        import sys
        if getattr(sys, "frozen", False):
            qt = Path(sys._MEIPASS) / "PySide6"
            required = ("QtWebEngineProcess.exe", "Qt6WebEngineCore.dll", "QtWebEngineWidgets.pyd",
                        "resources/icudtl.dat", "resources/qtwebengine_resources.pak")
            if not all((qt / item).is_file() for item in required):
                return
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebEngineCore import QWebEngineSettings, QWebEngineProfile
            html = Path(__file__).with_name("fluid.html").read_text("utf-8-sig")
        except (ImportError, OSError):
            return
        profile = QWebEngineProfile(self)
        view = QWebEngineView(profile, self)
        profile.setParent(view)
        self.fluid = view
        view.hide()
        view.setGeometry(self.rect())
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        attr = QWebEngineSettings.WebAttribute
        for flag in (attr.LocalContentCanAccessRemoteUrls, attr.LocalContentCanAccessFileUrls,
                     attr.JavascriptCanOpenWindows, attr.LocalStorageEnabled):
            view.settings().setAttribute(flag, False)
        view.settings().setAttribute(attr.WebGLEnabled, True)
        view.loadFinished.connect(self.loaded)
        view.renderProcessTerminated.connect(lambda *_: self.fallback())
        view.setHtml(html)

    def loaded(self, ok):
        if ok and self.fluid:
            self.fluid.page().runJavaScript("Boolean(window.fluidReady)", self.ready)

    def ready(self, ok):
        from shiboken6 import isValid
        if ok and isValid(self) and self.fluid:
            self.fluid.show()
            if self.isVisible():
                self.pulse.start()

    def fallback(self):
        self.pulse.stop()
        if self.fluid:
            self.fluid.hide()
        self.update()

    def resizeEvent(self, event):
        if self.fluid:
            self.fluid.setGeometry(self.rect())

    def hideEvent(self, event):
        self.pulse.stop()

    def showEvent(self, event):
        if self.fluid and not self.fluid.isHidden():
            self.pulse.start()

    def render_fluid(self):
        if self.pending or not self.running:
            return
        self.pending = True
        values = ",".join(f"{n:.4f}" for n in self.levels)
        self.fluid.page().runJavaScript(f"window.tick([{values}])", self.drawn)

    def drawn(self, ok):
        self.pending = False
        if not ok:
            from shiboken6 import isValid
            if isValid(self):
                self.fallback()


    def sample(self, buffer):
        if not self.isVisible() or not buffer.isValid():
            return
        fmt = buffer.format()
        raw = memoryview(buffer.constData()).cast("B")
        if fmt.sampleFormat() == QAudioFormat.SampleFormat.Float:
            stereo = raw.cast("f")[:2048]
            samples = [(left+right)*16384 for left,right in zip(stereo[::2],stereo[1::2])]
        else:
            samples = raw.cast("h")[:1024]
        if not samples:
            return
        for i, hz in enumerate((55, 110, 220, 440, 880, 1760, 3520, 7040, 11000)):
            coeff = 2*cos(2*pi*hz/buffer.format().sampleRate())
            a = b = 0.
            for x in samples:
                a, b = x + coeff*a - b, a
            power = max(0, a*a + b*b - coeff*a*b)
            self.levels[i] = max(.86*self.levels[i], min(1., (power**.5/(4096*len(samples)))**.5))
        if self.pulse.isActive():
            return
        self.phase += .012 + .035*max(self.levels)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#070b1c"))
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        for i, level in enumerate(self.levels):
            a = self.phase*(1+i*.06)+i*2.4
            center = QPointF(self.width()*(.5+.32*sin(a)), self.height()*(.5+.27*cos(a*1.6)))
            r = self.height()*(.23+.46*level)
            g = QRadialGradient(center, r)
            g.setColorAt(0, QColor.fromHsv(163+i*14, 215, 255, int(40+165*level)))
            g.setColorAt(1, QColor(0,0,0,0))
            p.fillRect(self.rect(), g)
        p.end()


class MediaDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.resize(880, 550)
        self.location = None
        self.labels = LABELS[language()].split("|")
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.7)
        self.sink = None
        self.output = None
        self.queue = bytearray()
        layout = QVBoxLayout(self)
        video = QVideoWidget(self)
        video.setMinimumSize(320, 180)
        self.player.setVideoOutput(video)
        self.screen = QStackedWidget()
        self.screen.addWidget(video)
        self.spectrum = Spectrum(self)
        self.screen.addWidget(self.spectrum)
        self.player.playbackStateChanged.connect(self.playback_state)
        layout.addWidget(self.screen, 1)
        fmt = QAudioFormat()
        fmt.setSampleRate(48000)
        fmt.setChannelConfig(QAudioFormat.ChannelConfig.ChannelConfigMono)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        device = QMediaDevices.defaultAudioOutput()
        preferred = device.preferredFormat()
        # Avoid the Windows backend's invalid intermediate mono layout.
        if (preferred.isValid() and preferred.channelCount() == 2
                and preferred.sampleFormat() == QAudioFormat.SampleFormat.Float):
            fmt = preferred
            self.sink = QAudioSink(device, fmt, self)
            self.sink.setBufferSize(fmt.bytesForDuration(100000))
            self.audio.volumeChanged.connect(self.sync_volume)
            self.audio.mutedChanged.connect(self.sync_volume)
            self.sync_volume()
            self.drain = QTimer(self, interval=10)
            self.drain.timeout.connect(self.write_audio)
            self.player.activeTracksChanged.connect(self.flush_audio)
        else:
            self.player.setAudioOutput(self.audio)
        self.tap = QAudioBufferOutput(fmt, self)
        self.tap.audioBufferReceived.connect(self.receive_audio)
        self.playlist = QComboBox()
        self.playlist.setToolTip(self.labels[6])
        self.playlist.activated.connect(self.select)
        self.playlist.hide()
        layout.addWidget(self.playlist)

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
        def control(icon, label, action, text=""):
            b = QToolButton()
            if icon:
                b.setIcon(self.style().standardIcon(getattr(QStyle.StandardPixmap, "SP_"+icon)))
            b.setText(text)
            b.setAccessibleName(label)
            b.setToolTip(label)
            b.setMinimumSize(32,32)
            b.clicked.connect(lambda: action())
            row.addWidget(b)
            return b

        self.prev = control("MediaSkipBackward", self.labels[7], lambda: self.step(-1))
        control("MediaPlay", tr("Воспроизвести"), self.player.play)
        control("MediaPause", tr("Приостановить"), self.player.pause)
        control("MediaStop", self.labels[0], self.stop)
        self.next = control("MediaSkipForward", self.labels[8], lambda: self.step(1))
        self.prev.hide()
        self.next.hide()
        self.clock = QLabel("0:00 / 0:00")
        row.addWidget(self.clock)
        row.addStretch()
        self.sound = control("MediaVolume", tr("Громкость"), self.mute)
        volume = QSlider(Qt.Orientation.Horizontal)
        volume.setAccessibleName(tr("Громкость"))
        volume.setRange(0, 100)
        volume.setValue(70)
        volume.setMaximumWidth(105)
        volume.valueChanged.connect(lambda value: self.audio.setVolume(value / 100))
        row.addWidget(volume)
        self.tracks = QComboBox()
        self.subs = QComboBox()
        for box, label in ((self.tracks, self.labels[3]), (self.subs, self.labels[4])):
            box.setAccessibleName(label)
            box.setToolTip(label)
            box.setMaximumWidth(145)
            box.setMinimumWidth(85)
            box.hide()
            row.addWidget(box)
        self.tracks.activated.connect(self.player.setActiveAudioTrack)
        self.subs.activated.connect(lambda i: self.player.setActiveSubtitleTrack(i-1))
        self.player.tracksChanged.connect(self.refresh_tracks)
        self.player.activeTracksChanged.connect(self.refresh_tracks)
        self.capture = control(None, self.labels[1], self.snapshot, "PNG")
        control(None, self.labels[2], self.full, "⛶")
        QShortcut(QKeySequence("F11"), self, activated=self.full)
        QShortcut(QKeySequence("Space"), self, activated=self._toggle)
        layout.addLayout(row)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.errorOccurred.connect(lambda _, detail: self.status.setText(tr("Ошибка воспроизведения. {0}", detail)))
        self.finished.connect(lambda _: self.player.setSource(QUrl()))

    def sync_volume(self, *_):
        self.sink.setVolume(0 if self.audio.isMuted() else self.audio.volume())

    def flush_audio(self):
        if self.sink:
            self.drain.stop()
            self.queue.clear()
            if self.output is not None:
                self.sink.stop()
                self.sink.deleteLater()
                self.output = None
                self.sink = QAudioSink(QMediaDevices.defaultAudioOutput(), self.tap.format(), self)
                self.sink.setBufferSize(self.tap.format().bytesForDuration(100000))
                self.sync_volume()

    def receive_audio(self, buffer):
        if not buffer.isValid() or not self.spectrum.running:
            return
        if self.sink:
            if self.output is None:
                self.output = self.sink.start()
                if self.output is None:
                    self.status.setText(tr("Ошибка воспроизведения. {0}", self.sink.error().name))
                    return
            self.queue.extend(memoryview(buffer.constData()).cast("B"))
            self.write_audio()
        self.spectrum.sample(buffer)

    def write_audio(self):
        if self.output is None or not self.spectrum.running:
            return
        # WASAPI may report zero free bytes before the first push starts the clock.
        size = min(self.sink.bytesFree() or self.sink.format().bytesForDuration(10_000), len(self.queue))
        if size:
            written = self.output.write(bytes(self.queue[:size]))
            if written > 0:
                del self.queue[:written]
        if len(self.queue) > self.sink.format().bytesForDuration(300000):
            self.queue.clear()
        if self.queue:
            if not self.drain.isActive():
                self.drain.start()
        else:
            self.drain.stop()

    def playback_state(self, state):
        self.spectrum.running = state == QMediaPlayer.PlaybackState.PlayingState
        if self.sink and self.output is not None:
            if state == QMediaPlayer.PlaybackState.PausedState:
                self.drain.stop()
                self.sink.suspend()
            elif self.spectrum.running:
                self.sink.resume()
                self.write_audio()
            else:
                self.flush_audio()

    def play_stream(self, browser_url, media_url, name):
        from .streaming import MEDIA_TYPES
        audio = MEDIA_TYPES.get(Path(name).suffix.lower(), "").startswith("audio/")
        self.player.setSource(QUrl())
        self.flush_audio()
        self.player.setAudioBufferOutput(self.tap if audio or self.sink else None)
        self.spectrum.levels = [0.] * 9
        if audio:
            self.spectrum.enable_fluid()
        self.screen.setCurrentIndex(int(audio))
        self.capture.setVisible(not audio)
        self.seek.setValue(0)
        self.setWindowTitle(tr("Просмотр · {0}", name))
        self.status.setText(tr("Загрузка видео…"))
        self.player.setSource(QUrl(media_url))
        self.player.play()
        self.show()
        self.raise_()
        self.activateWindow()

    def set_context(self, key, index, root, path, tracks):
        self.key = key
        self.location = Path(root), Path(path)
        self.playlist.clear()
        for i, title in tracks:
            self.playlist.addItem(Path(title).name, i)
        self.playlist.setCurrentIndex(self.playlist.findData(index))
        for widget in (self.playlist, self.prev, self.next):
            widget.setVisible(len(tracks)>1)

    def select(self, position):
        if 0 <= position < self.playlist.count():
            self.parent().command.emit("playback", (self.key, self.playlist.itemData(position)))

    def step(self, delta):
        if self.playlist.count():
            self.select((self.playlist.currentIndex()+delta) % self.playlist.count())

    def refresh_tracks(self):
        for box, tracks, active, prefix in (
            (self.tracks, self.player.audioTracks(), self.player.activeAudioTrack(), "♫"),
            (self.subs, self.player.subtitleTracks(), self.player.activeSubtitleTrack(), "CC")):
            box.clear()
            if box is self.subs:
                box.addItem("CC " + self.labels[5])
            for i, track in enumerate(tracks):
                label = track.stringValue(QMediaMetaData.Key.Title) or track.stringValue(QMediaMetaData.Key.Language)
                box.addItem(f"{prefix} {i+1} {label}")
            box.setCurrentIndex(active + int(box is self.subs))
            box.setVisible(bool(tracks))

    def stop(self):
        self.player.stop()
        self.flush_audio()
        self.seek.setValue(0)
        self.spectrum.levels = [0.] * 9
        self.spectrum.update()

    def mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        icon = QStyle.StandardPixmap.SP_MediaVolumeMuted if self.audio.isMuted() else QStyle.StandardPixmap.SP_MediaVolume
        self.sound.setIcon(self.style().standardIcon(icon))

    def full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def reject(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            super().reject()

    def snapshot(self):
        self.status.setText(self.labels[9])
        if not self.location:
            return
        root, path = self.location
        try:
            folder = (root/path).parent.resolve(strict=True)
            if not folder.is_relative_to(root.resolve(strict=True)):
                return
            image = self.player.videoSink().videoFrame().toImage()
            if image.isNull():
                return
            dest = folder / datetime.now().strftime("MrTor-%Y%m%d-%H%M%S-%f.png")
            file = QFile(str(dest))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly | QIODevice.OpenModeFlag.NewOnly):
                return
            ok = image.save(file, "PNG") and file.flush()
            file.close()
            if not ok:
                file.remove()
                return
            self.status.setText(str(dest))
        except (OSError, RuntimeError):
            return

    def _toggle(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _seek(self, value):
        self.flush_audio()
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
            if status == states.EndOfMedia and self.playlist.currentIndex()+1 < self.playlist.count():
                self.step(1)
