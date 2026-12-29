from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QPushButton, QVBoxLayout)

from .download_sources import SOURCES
from .external_download import Job
from .i18n import language, tr
from .transfer_view import size_text

LABELS = {
    "ru": "Внешние загрузчики|Показать файлы|Скачать|Только разрешённые материалы. Запускайте лишь проверенные программы. Поддерживаются прямые HTTPS-файлы.|Нет доступных файлов|Остановлено. Проверьте лимиты и VPN.|Файл уже существует|Файл заблокирован или нет доступа|Проверьте ссылку, программу и место на диске|Проверка файла",
    "en": "External downloaders|List files|Download|Only download permitted content. Run trusted programs only. Direct HTTPS files are supported.|No available files|Stopped. Check limits and VPN.|File already exists|File blocked or access denied|Check URL, program and disk space|Checking file",
    "de": "Externe Downloader|Dateien anzeigen|Herunterladen|Nur erlaubte Inhalte und vertrauenswürdige Programme verwenden. Direkte HTTPS-Dateien werden unterstützt.|Keine Dateien verfügbar|Gestoppt. Limits und VPN prüfen.|Datei existiert bereits|Datei blockiert oder Zugriff verweigert|URL, Programm und Speicherplatz prüfen|Datei wird geprüft",
    "es": "Descargas externas|Mostrar archivos|Descargar|Solo contenido autorizado y programas de confianza. Se admiten archivos HTTPS directos.|No hay archivos disponibles|Detenido. Comprueba límites y VPN.|El archivo ya existe|Archivo bloqueado o acceso denegado|Comprueba enlace, programa y espacio libre|Verificando archivo",
    "fr": "Téléchargements externes|Lister les fichiers|Télécharger|Contenus autorisés et programmes fiables uniquement. Fichiers HTTPS directs pris en charge.|Aucun fichier disponible|Arrêté. Vérifiez les limites et le VPN.|Le fichier existe déjà|Fichier bloqué ou accès refusé|Vérifiez le lien, le programme et l’espace disque|Vérification du fichier",
    "it": "Download esterni|Elenca file|Scarica|Solo contenuti autorizzati e programmi affidabili. Sono supportati file HTTPS diretti.|Nessun file disponibile|Interrotto. Verifica limiti e VPN.|Il file esiste già|File bloccato o accesso negato|Verifica URL, programma e spazio libero|Verifica file",
    "pt-BR": "Downloads externos|Listar arquivos|Baixar|Use apenas conteúdo autorizado e programas confiáveis. Arquivos HTTPS diretos são aceitos.|Nenhum arquivo disponível|Interrompido. Verifique limites e VPN.|Arquivo já existe|Arquivo bloqueado ou acesso negado|Confira o link, o programa e o espaço livre|Verificando arquivo",
    "pl": "Zewnętrzne pobieranie|Pokaż pliki|Pobierz|Tylko dozwolone treści i zaufane programy. Obsługiwane są bezpośrednie pliki HTTPS.|Brak dostępnych plików|Zatrzymano. Sprawdź limity i VPN.|Plik już istnieje|Plik zablokowany lub brak dostępu|Sprawdź adres, program i miejsce na dysku|Sprawdzanie pliku",
    "tr": "Harici indiriciler|Dosyaları listele|İndir|Yalnızca izinli içerik ve güvenilir uygulamalar kullanın. Doğrudan HTTPS dosyaları desteklenir.|Dosya bulunamadı|Durduruldu. Sınırları ve VPN’i kontrol edin.|Dosya zaten var|Dosya engellendi veya erişim reddedildi|Bağlantıyı, programı ve disk alanını kontrol edin|Dosya denetleniyor",
}


def words():
    return LABELS[language()].split("|")


class DownloadDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.job = None
        self.programs = {}
        self.setWindowTitle(words()[0])
        self.resize(690, 480)
        layout = QVBoxLayout(self)
        self.note = QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.form = QFormLayout()
        layout.addLayout(self.form)
        self.source = QComboBox()
        self.source.addItems(list(SOURCES))
        self.form.addRow(tr("Источник"), self.source)
        self.url = QLineEdit()
        self.form.addRow("URL", self.url)
        self.exe = QPushButton()
        self.exe.clicked.connect(self.program)
        self.form.addRow(tr("Файл"), self.exe)
        self.find = QPushButton()
        self.find.clicked.connect(lambda: self.start(False))
        layout.addWidget(self.find)
        self.files = QListWidget()
        layout.addWidget(self.files)
        self.folder = QPushButton(parent.settings.download_path)
        self.folder.clicked.connect(self.choose)
        layout.addWidget(self.folder)
        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.save, self.cancel, self.dismiss = QPushButton(), QPushButton(), QPushButton()
        for button in (self.save, self.cancel, self.dismiss):
            buttons.addWidget(button)
            button.setAutoDefault(False)
        self.save.clicked.connect(lambda: self.start(True))
        self.cancel.clicked.connect(lambda: self.job.cancel.set() if self.job else None)
        self.dismiss.clicked.connect(self.close)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.source.currentTextChanged.connect(self.reset)
        self.url.textChanged.connect(self.invalidate)
        self.files.currentRowChanged.connect(self.controls)
        self.reset()
        self.retranslate()

    def retranslate(self):
        w = words()
        self.setWindowTitle(w[0])
        self.note.setText(w[3])
        self.form.labelForField(self.source).setText(tr("Источник"))
        self.form.labelForField(self.exe).setText(tr("Файл"))
        if not self.job:
            self.status.clear()
        self.find.setText(w[1])
        self.save.setText(w[2])
        self.cancel.setText(tr("Отмена"))
        self.dismiss.setText(tr("Закрыть"))
        self.folder.setToolTip(tr("Выбрать папку…"))
        if not self.programs.get(self.source.currentText()):
            self.exe.setText(tr("Обзор…"))

    def invalidate(self):
        self.files.clear()
        self.status.clear()
        self.controls()

    def reset(self):
        source = self.source.currentText()
        self.form.setRowVisible(self.exe, source in ("yt-dlp", "MrTor JSON v1"))
        self.exe.setText(self.programs.get(source, tr("Обзор…")))
        self.url.setPlaceholderText({"Internet Archive": "https://archive.org/details/…",
                                     "PeerTube": "https://…/w/…"}.get(source, "https://…"))
        self.invalidate()

    def program(self):
        path, _ = QFileDialog.getOpenFileName(self, self.source.currentText(), "", "Program (*.exe)")
        if path:
            self.programs[self.source.currentText()] = path
            self.reset()

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr("Папка сохранения"), self.folder.text())
        if path:
            self.folder.setText(path)

    def controls(self):
        busy = self.job is not None
        for widget in (self.source, self.url, self.exe, self.files, self.folder):
            widget.setEnabled(not busy)
        self.cancel.setEnabled(busy)
        self.find.setEnabled(not busy and bool(self.url.text().strip()) and
                             (self.exe.isHidden() or self.source.currentText() in self.programs))
        self.save.setEnabled(not busy and self.files.currentRow() >= 0)
        self.bar.setVisible(busy)

    def start(self, download):
        if self.job:
            return
        if not download:
            self.invalidate()
        source = self.source.currentText()
        item = self.files.currentItem().data(Qt.ItemDataRole.UserRole) if download else None
        self.job = Job(source, self.url.text().strip(), self.programs.get(source, ""), item, self.folder.text())
        self.bar.setRange(0, 0)
        self.status.setText("…")
        self.controls()
        self.parent().command.emit("external_download", self.job)
        self.timer.start(200)

    def poll(self):
        job = self.job
        w = words()
        if not job.done:
            if job.total:
                self.bar.setRange(0, 1000)
                self.bar.setValue(min(1000, int(1000 * job.received / job.total)))
            if job.choice:
                self.status.setText(w[9] if job.scanning else size_text(job.received) + " / " +
                                    (size_text(job.total) if job.total else "?"))
            return
        self.timer.stop()
        self.job = None
        if job.error:
            self.status.setText(w[{"cancel": 5, "exists": 6, "blocked": 7}.get(job.error, 8)])
        elif job.choice:
            self.status.setText("✓ " + str(job.result))
        else:
            for choice in job.result:
                text = " · ".join(filter(None, (choice.name, choice.label,
                                  size_text(choice.size) if choice.size else "", urlsplit(choice.url).hostname)))
                row = QListWidgetItem(text)
                row.setData(Qt.ItemDataRole.UserRole, choice)
                self.files.addItem(row)
            self.status.setText("" if job.result else w[4])
            self.files.setCurrentRow(0)
        self.controls()
        if not self.isVisible() and self.status.text():
            self.parent().notify(self.status.text())
