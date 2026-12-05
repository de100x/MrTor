from pathlib import Path

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

from .dialogs import buttons, form_layout
from .i18n import tr
from .torrent_creator import TorrentOptions


class CreatorDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Создать .torrent"))
        self.resize(665, 490)
        self.result_data = None
        layout = QVBoxLayout(self)
        form = form_layout()
        layout.addLayout(form)
        row = QHBoxLayout()
        self.source = QLineEdit()
        row.addWidget(self.source, 1)
        choose_file = QPushButton(tr("Выбрать файл…"))
        choose_folder = QPushButton(tr("Выбрать папку…"))
        choose_file.clicked.connect(lambda: self.pick_source(False))
        choose_folder.clicked.connect(lambda: self.pick_source(True))
        row.addWidget(choose_file)
        row.addWidget(choose_folder)
        form.addRow(tr("Источник"), row)
        self.trackers = QPlainTextEdit()
        self.trackers.setPlaceholderText(tr("Один URL на строку"))
        self.trackers.setMaximumHeight(80)
        form.addRow(tr("Трекеры"), self.trackers)
        self.web_seeds = QPlainTextEdit()
        self.web_seeds.setPlaceholderText(tr("Один URL на строку"))
        self.web_seeds.setMaximumHeight(80)
        form.addRow(tr("HTTP(S) web seed"), self.web_seeds)
        self.version = QComboBox()
        for label, version in (("Hybrid (v1 + v2)", "hybrid"), ("BitTorrent v1", "v1"), ("BitTorrent v2", "v2")):
            self.version.addItem(label, version)
        form.addRow(tr("Формат"), self.version)
        self.piece = QComboBox()
        self.piece.addItem(tr("Автоматически"), 0)
        for kib in (16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384):
            self.piece.addItem(f"{kib} {tr('КиБ')}", kib * 1024)
        form.addRow(tr("Размер части"), self.piece)
        self.align = QCheckBox(tr("Выравнивать файлы по границе части"))
        self.align.setChecked(True)
        self.align.setEnabled(False)
        self.version.currentIndexChanged.connect(self.update_alignment)
        self.private = QCheckBox(tr("Приватная раздача"))
        self.seed = QCheckBox(tr("Добавить в MrTor и раздавать"))
        for control in (self.align, self.private, self.seed):
            form.addRow("", control)
        self.notice = QLabel()
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        layout.addWidget(buttons(self))

    def update_alignment(self):
        legacy = self.version.currentData() == "v1"
        self.align.setEnabled(legacy)
        if not legacy:
            self.align.setChecked(True)

    def pick_source(self, folder):
        if folder:
            value = QFileDialog.getExistingDirectory(self, tr("Выбрать папку…"))
        else:
            value, _ = QFileDialog.getOpenFileName(self, tr("Выбрать файл…"))
        if value:
            self.source.setText(value)

    def accept(self):
        text = self.source.text().strip()
        source = Path(text).expanduser()
        if not text or not (source.is_file() or source.is_dir()) or not source.name:
            self.notice.setText(tr("Выберите существующий файл или папку"))
            return
        save = QFileDialog(self, tr("Сохранить .torrent"), str(source.parent), tr("Файлы BitTorrent (*.torrent)"))
        save.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        save.setDefaultSuffix("torrent")
        save.selectFile(source.name + ".torrent")
        if save.exec() != QDialog.DialogCode.Accepted:
            return
        lines = lambda control: tuple(line.strip() for line in control.toPlainText().splitlines() if line.strip())
        self.result_data = (TorrentOptions(source, lines(self.trackers), lines(self.web_seeds),
                                           self.private.isChecked(), self.align.isChecked(),
                                           self.version.currentData(), self.piece.currentData()),
                            Path(save.selectedFiles()[0]), self.seed.isChecked())
        super().accept()
