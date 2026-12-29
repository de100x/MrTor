import asyncio
from concurrent.futures import Future, ThreadPoolExecutor

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from .i18n import language, tr

WORDS = {
    "ru": "Трансляция на ТВ|Поиск устройств|Начать|Пауза|Продолжить|Остановить|Устройства не найдены|Оставьте окно открытым. Используйте доверенную сеть. Телевизор должен поддерживать формат файла.|Подключено|Сначала остановите воспроизведение",
    "en": "Cast to TV|Find devices|Start|Pause|Resume|Stop|No devices found|Keep this window open. Use a trusted network. The TV must support the file format.|Connected|Stop playback first",
    "de": "Auf TV übertragen|Geräte suchen|Starten|Pause|Fortsetzen|Stoppen|Keine Geräte gefunden|Fenster geöffnet lassen. Nur vertrauenswürdige Netzwerke verwenden. Der TV muss das Dateiformat unterstützen.|Verbunden|Zuerst die Wiedergabe stoppen",
    "fr": "Diffuser sur le téléviseur|Rechercher des appareils|Démarrer|Pause|Reprendre|Arrêter|Aucun appareil trouvé|Gardez cette fenêtre ouverte. Utilisez un réseau de confiance. Le téléviseur doit prendre en charge le format du fichier.|Connecté|Arrêtez d’abord la lecture",
    "es": "Enviar al televisor|Buscar dispositivos|Iniciar|Pausar|Reanudar|Detener|No se encontraron dispositivos|Mantén esta ventana abierta. Usa una red de confianza. El televisor debe admitir el formato del archivo.|Conectado|Detén primero la reproducción",
    "it": "Trasmetti alla TV|Cerca dispositivi|Avvia|Pausa|Riprendi|Interrompi|Nessun dispositivo trovato|Lascia aperta la finestra. Usa una rete fidata. Il televisore deve supportare il formato del file.|Connesso|Interrompi prima la riproduzione",
    "pt-BR": "Transmitir para a TV|Buscar dispositivos|Iniciar|Pausar|Retomar|Parar|Nenhum dispositivo encontrado|Mantenha esta janela aberta. Use uma rede confiável. A TV deve aceitar o formato do arquivo.|Conectado|Pare a reprodução primeiro",
    "pl": "Przesyłaj na telewizor|Wyszukaj urządzenia|Uruchom|Wstrzymaj|Wznów|Zatrzymaj|Nie znaleziono urządzeń|Pozostaw okno otwarte. Korzystaj z zaufanej sieci. Telewizor musi obsługiwać format pliku.|Połączono|Najpierw zatrzymaj odtwarzanie",
    "tr": "TV’ye yayınla|Cihazları ara|Başlat|Duraklat|Sürdür|Durdur|Cihaz bulunamadı|Bu pencereyi açık tutun. Güvenilir bir ağ kullanın. TV dosya biçimini desteklemelidir.|Bağlandı|Önce oynatmayı durdurun",
}
WORDS = {lang: text.split("|") for lang, text in WORDS.items()}


class TVDialog(QDialog):
    def __init__(self, parent, key, index):
        super().__init__(parent)
        self.key, self.index = key, index
        self.w = w = WORDS[language()]
        self.setWindowTitle(w[0] + " · DLNA / Chromecast")
        self.setMinimumWidth(480)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.remote = None
        self.owns_stream = False
        layout = QVBoxLayout(self)
        hint = QLabel(w[7])
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.devices = QComboBox()
        layout.addWidget(self.devices)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.buttons = {}
        for i, action in enumerate(("find", "start", "pause", "play", "stop"), 1):
            button = QPushButton(w[i])
            button.clicked.connect(lambda checked=False, a=action: self.run(a))
            self.buttons[action] = button
            bar.addWidget(button)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.finished.connect(self.cleanup)
        self.run("find")

    def state(self, enabled):
        for name, button in self.buttons.items():
            button.setEnabled(name in enabled)
        self.devices.setEnabled("find" in enabled)

    def request(self, action, args=None):
        future = Future()
        self.parent().lan_request.emit(action, args, future)
        return future

    def run(self, action):
        from .tv import Remote, discover
        self.state(set())
        self.action = action
        self.status.setText("…")
        if action == "find":
            self.devices.clear()
            self.status.setText(self.w[1] + "…")
            self.task = self.pool.submit(lambda: asyncio.run(discover()))
        elif action == "start":
            if any(row.streaming for row in self.parent().rows):
                self.status.setText(self.w[9])
                self.state({"find", "start"})
                return
            receiver = self.devices.currentData()
            self.remote = Remote(receiver)
            self.task = self.request("tv_start", (self.key, self.index, receiver.ip))
            self.owns_stream = True
        elif action == "stop":
            self.reject()
            return
        else:
            self.task = self.pool.submit(self.remote.control, action)
        self.timer.start(100)

    def poll(self):
        if not self.task.done():
            return
        self.timer.stop()
        try:
            result = self.task.result()
            if self.action == "find":
                for device in result:
                    self.devices.addItem(f"{device.protocol} · {device.name} · {device.ip}", device)
                self.status.setText("" if result else self.w[6])
                self.state({"find", "start"} if result else {"find"})
            elif self.action == "start":
                self.action = "connect"
                self.task = self.pool.submit(self.remote.start, *result)
                self.timer.start(100)
            else:
                paused = self.action == "pause"
                self.status.setText(self.w[3 if paused else 8])
                self.state({"stop", "play" if paused else "pause"})
        except Exception as exc:
            self.status.setText(tr("Ошибка") + " · " + type(exc).__name__)
            if self.action in ("pause", "play"):
                self.state({"stop", "pause", "play"})
            else:
                self.release()
                self.state({"find", "start"} if self.devices.count() else {"find"})

    def release(self):
        if self.owns_stream:
            self.request("tv_stop")
            self.owns_stream = False
        if self.remote:
            self.pool.submit(self.remote.control, "stop")
            self.remote = None

    def cleanup(self, *_):
        self.timer.stop()
        self.release()
        self.pool.shutdown(wait=False)
