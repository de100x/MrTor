from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout,
                               QLabel, QLineEdit, QProgressBar, QPushButton, QVBoxLayout)
import segno
import zxingcpp

from .i18n import language, tr
from .lan import Job, Ticket, local

TEXT = {
    "ru": ("Отправить по LAN", "Принять по LAN", "Покажите QR-код только получателю. Он даёт доступ к выбранным раздачам на 5 минут, один раз. Не закрывайте окно.",
           "Откройте снимок QR или вставьте код. Принимайте файлы только от доверенного отправителя. В выбранной папке будет создан новый каталог.",
           "Сохранить QR", "Открыть QR", "Копировать код", "Возобновить активные раздачи", "Нет локального IPv4", "Готово", "Вставить QR", "Выберите раздачи в таблице"),
    "en": ("Send over LAN", "Receive over LAN", "Share this QR only with the recipient. It grants one-time access to the selected torrents for 5 minutes. Keep this window open.",
           "Open a QR image or paste the code. Accept files only from a trusted sender. A new directory will be created inside the selected folder.",
           "Save QR", "Open QR", "Copy code", "Resume active torrents", "No LAN IPv4 address", "Done", "Paste QR", "Select torrents in the table"),
    "de": ("Im LAN senden", "Im LAN empfangen", "QR nur dem Empfänger zeigen. Einmaliger Zugriff auf die Auswahl für 5 Minuten. Fenster offen lassen.",
           "QR-Bild öffnen oder Code einfügen. Nur vertrauenswürdige Dateien annehmen. Im Zielordner entsteht ein neuer Ordner.",
           "QR speichern", "QR öffnen", "Code kopieren", "Aktive Torrents fortsetzen", "Keine LAN-IPv4-Adresse", "Fertig", "QR einfügen", "Torrents in der Tabelle auswählen"),
    "es": ("Enviar por LAN", "Recibir por LAN", "Muestra el QR solo al destinatario. Da acceso a la selección una vez durante 5 minutos. No cierres la ventana.",
           "Abre la imagen QR o pega el código. Acepta solo envíos de confianza. Se creará una subcarpeta en el destino.",
           "Guardar QR", "Abrir QR", "Copiar código", "Reanudar torrents activos", "Sin IPv4 local", "Listo", "Pegar QR", "Selecciona torrents en la tabla"),
    "tr": ("LAN üzerinden gönder", "LAN üzerinden al", "QR kodunu yalnızca alıcıya gösterin. Seçime 5 dakika içinde bir kez erişim verir. Pencereyi açık tutun.",
           "QR görüntüsünü açın veya kodu yapıştırın. Yalnızca güvenilir göndericilerden alın. Hedefte yeni klasör oluşturulur.",
           "QR kaydet", "QR aç", "Kodu kopyala", "Etkin torrentleri sürdür", "Yerel IPv4 yok", "Tamamlandı", "QR yapıştır", "Tablodan torrent seçin"),
    "fr": ("Envoyer sur le réseau local", "Recevoir sur le réseau local", "Ne montrez le QR qu’au destinataire. Accès unique à la sélection pendant 5 minutes. Gardez cette fenêtre ouverte.",
           "Ouvrez une image QR ou collez le code. Acceptez uniquement les envois de confiance. Un sous-dossier sera créé.",
           "Enregistrer le QR", "Ouvrir le QR", "Copier le code", "Reprendre les torrents actifs", "Aucune IPv4 locale", "Terminé", "Coller le QR", "Sélectionnez des torrents dans le tableau"),
    "pt-BR": ("Enviar pela LAN", "Receber pela LAN", "Mostre o QR somente ao destinatário. Acesso único à seleção por 5 minutos. Mantenha a janela aberta.",
              "Abra a imagem QR ou cole o código. Aceite apenas envios confiáveis. Uma subpasta será criada no destino.",
              "Salvar QR", "Abrir QR", "Copiar código", "Retomar torrents ativos", "Sem IPv4 local", "Concluído", "Colar QR", "Selecione torrents na tabela"),
    "pl": ("Wyślij przez LAN", "Odbierz przez LAN", "Pokaż kod QR tylko odbiorcy. Jednorazowy dostęp do wybranych torrentów przez 5 minut. Nie zamykaj okna.",
           "Otwórz obraz QR lub wklej kod. Akceptuj tylko zaufanych nadawców. W folderze docelowym powstanie podfolder.",
           "Zapisz QR", "Otwórz QR", "Kopiuj kod", "Wznów aktywne torrenty", "Brak lokalnego IPv4", "Gotowe", "Wklej QR", "Wybierz torrenty w tabeli"),
    "it": ("Invia tramite LAN", "Ricevi tramite LAN", "Mostra il QR solo al destinatario. Accesso singolo alla selezione per 5 minuti. Lascia aperta la finestra.",
           "Apri un’immagine QR o incolla il codice. Accetta solo mittenti fidati. Verrà creata una sottocartella.",
           "Salva QR", "Apri QR", "Copia codice", "Riprendi torrent attivi", "Nessun IPv4 locale", "Completato", "Incolla QR", "Seleziona i torrent nella tabella")
}


def qr_image(ticket):
    stream = BytesIO()
    segno.make_qr(ticket, error="m").save(stream, kind="png", scale=5, border=4)
    return QImage.fromData(stream.getvalue())


def read_qr(image):
    if image.isNull() or image.width() * image.height() > 32_000_000:
        raise ValueError("QR")
    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    pixels = gray.constBits().cast("B", shape=(gray.height(), gray.bytesPerLine()))
    barcode = zxingcpp.read_barcode(pixels, formats=zxingcpp.BarcodeFormat.QRCode)
    if barcode is None:
        raise ValueError("QR")
    return Ticket.parse(barcode.text).encode()


class LanDialog(QDialog):
    def __init__(self, parent, send):
        super().__init__(parent)
        self.send = send
        self.keys = list(parent.selection)
        self.text = TEXT[language()]
        self.setWindowTitle(self.text[0 if send else 1] + " · MrTor")
        self.setMinimumWidth(495)
        self.job = Job(parent.lan_request.emit)
        self.pool = ThreadPoolExecutor(1)
        self.timer = QTimer(self)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.poll)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(12)
        hint = QLabel(self.text[2 if send else 3])
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.tools = QHBoxLayout()
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.bar = QProgressBar()
        self.bar.hide()
        self.go = QPushButton(self.text[0 if send else 1])
        self.go.setObjectName("primary")
        self.go.clicked.connect(self.start)
        if send:
            names = [row.name for row in parent.rows if row.key in self.keys]
            summary = QLabel(tr("Выбрано раздач: {0}", len(names)) + "\n" + "\n".join(names[:3]))
            summary.setTextFormat(Qt.TextFormat.PlainText)
            summary.setWordWrap(True)
            layout.addWidget(summary)
            self.address = QComboBox()
            self.address.setAccessibleName("LAN IPv4")
            for address in QNetworkInterface.allAddresses():
                if address.isLoopback():
                    continue
                try:
                    self.address.addItem(local(address.toString()))
                except ValueError:
                    pass
            layout.addWidget(self.address)
            if not self.address.count() or not self.keys:
                self.status.setText(self.text[8 if self.keys else 11])
                self.go.setEnabled(False)
            self.picture = QLabel()
            self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(self.picture)
            self.save = self.action(self.text[4], self.save_qr)
            self.copy = self.action(self.text[6], lambda: QApplication.clipboard().setText(self.job.ticket))
            self.save.hide()
            self.copy.hide()
        else:
            self.code = QLineEdit()
            self.code.setPlaceholderText("mrtor-lan:1:…")
            self.code.setMaxLength(256)
            self.code.setEchoMode(QLineEdit.EchoMode.Password)
            layout.addWidget(self.code)
            self.action(self.text[5], self.open_qr)
            self.action(self.text[10], self.paste)
            self.path = QLineEdit(parent.settings.download_path)
            self.path.setAccessibleName(tr("Папка сохранения"))
            layout.addWidget(self.path)
            self.action(tr("Обзор…"), self.choose)
            self.resume = QCheckBox(self.text[7])
            self.resume.setChecked(True)
            layout.addWidget(self.resume)
        layout.addLayout(self.tools)
        layout.addWidget(self.status)
        layout.addWidget(self.bar)
        layout.addWidget(self.go)
        close = QPushButton(tr("Закрыть"))
        close.clicked.connect(self.reject)
        layout.addWidget(close)
        self.finished.connect(self.end)

    def action(self, title, slot):
        button = QPushButton(title)
        button.clicked.connect(slot)
        self.tools.addWidget(button)
        return button

    def choose(self):
        path = QFileDialog.getExistingDirectory(self, tr("Папка сохранения"), self.path.text())
        if path:
            self.path.setText(path)

    def save_qr(self):
        path, _ = QFileDialog.getSaveFileName(self, self.text[4], "MrTor-LAN.png", "PNG (*.png)")
        if path and self.job.ticket and not self.picture.pixmap().save(path, "PNG"):
            self.status.setText(tr("Ошибка"))

    def open_qr(self):
        path, _ = QFileDialog.getOpenFileName(self, self.text[5], "", "QR (*.png *.jpg *.jpeg *.bmp)")
        if path:
            self.load_image(QImage(path))

    def load_image(self, image):
        try:
            self.code.setText(read_qr(image))
            self.status.setText("QR ✓")
        except (ValueError, RuntimeError):
            self.status.setText(tr("Ошибка") + " · QR")

    def paste(self):
        clipboard = QApplication.clipboard()
        mime = clipboard.mimeData()
        if mime and mime.hasImage():
            self.load_image(clipboard.image())
        else:
            self.code.setText(clipboard.text().strip())

    def start(self):
        if self.send:
            self.address.setEnabled(False)
            self.future = self.pool.submit(self.job.send, self.address.currentText(), self.keys)
        else:
            try:
                Ticket.parse(self.code.text())
                folder = Path(self.path.text())
                if not folder.is_absolute():
                    raise ValueError(tr("Папка сохранения"))
                folder.mkdir(parents=True, exist_ok=True)
            except (ValueError, OSError) as exc:
                self.status.setText(tr("Ошибка") + " · QR / " + tr("Папка сохранения"))
                return
            for control in (self.path, self.code, self.resume):
                control.setEnabled(False)
            for i in range(self.tools.count()):
                self.tools.itemAt(i).widget().setEnabled(False)
            self.future = self.pool.submit(self.job.receive, self.code.text(), folder, self.resume.isChecked())
        self.go.hide()
        self.bar.show()
        self.timer.start()

    def poll(self):
        job = self.job
        if self.send:
            ticket = job.ticket
            picture = self.picture.pixmap()
            if ticket and (picture is None or picture.isNull()):
                self.picture.setPixmap(QPixmap.fromImage(qr_image(ticket)))
            visible = bool(ticket) and not self.future.done()
            self.picture.setVisible(visible)
            self.save.setVisible(visible)
            self.copy.setVisible(visible)
        self.bar.setMaximum(100 if job.total else 0)
        self.bar.setValue(int(job.done * 100 / max(1, job.total)))
        self.status.setText((tr("Проверка") if job.phase == "checking" else "LAN") +
                            f" · {job.done / 1048576:.1f} / {job.total / 1048576:.1f} MiB")
        if self.future.done():
            self.timer.stop()
            self.bar.hide()
            try:
                count = self.future.result()
                self.status.setText(self.text[9] + f" · {count} · {job.done / 1048576:.1f} MiB")
            except Exception as exc:
                self.status.setText(tr("Ошибка") + " · " + (str(exc) or type(exc).__name__))

    def end(self, *_):
        self.timer.stop()
        self.job.cancel()
        self.pool.shutdown(wait=False, cancel_futures=True)
