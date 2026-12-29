from concurrent.futures import Future
import json

from PySide6.QtCore import QTimer, QUrl, QUrlQuery
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
                               QPlainTextEdit, QComboBox, QCheckBox)

from .i18n import language, tr
from .organize import LABELS


class MediaDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.words = w = LABELS[language()]
        self.setWindowTitle(w[4])
        self.resize(690, 490)
        layout = QVBoxLayout(self)
        self.key = parent.selection[0] if len(parent.selection) == 1 else None
        self.undo = QCheckBox(w[7])
        layout.addWidget(self.undo)
        self.title = QLineEdit()
        self.title.setPlaceholderText(w[10])
        self.search_box = QHBoxLayout()
        layout.addLayout(self.search_box)
        self.search_box.addWidget(self.title, 2)
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        self.token.setPlaceholderText(w[12])
        self.search_box.addWidget(self.token)
        self.search = QPushButton(w[11])
        self.search_box.addWidget(self.search)
        self.results = QComboBox()
        self.results.hide()
        layout.addWidget(self.results)
        self.results.activated.connect(lambda i: self.title.setText(self.results.itemText(i)) if self.results.itemData(i) else None)
        self.network = QNetworkAccessManager(self)
        self.search.clicked.connect(self.lookup)
        note = QLabel(w[13] + ". This product uses the TMDB API but is not endorsed or certified by TMDB.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        layout.addWidget(self.preview)
        self.apply = QPushButton(w[6])
        self.apply.setObjectName("primary")
        self.apply.setEnabled(False)
        layout.addWidget(self.apply)
        self.apply.clicked.connect(lambda: self.request(True))
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.request)
        self.title.textChanged.connect(self.invalidate)
        self.undo.toggled.connect(self.invalidate)
        self.serial = 0
        self.request()

    def invalidate(self):
        self.serial += 1
        self.apply.setEnabled(False)
        self.preview.clear()
        for widget in (self.title, self.search, self.token, self.results):
            widget.setEnabled(not self.undo.isChecked())
        self.timer.start(250)

    def request(self, commit=False):
        if not self.key:
            self.preview.setPlainText(self.words[9])
            return
        if commit:
            self.setEnabled(False)
        serial = self.serial
        future = Future()
        args = (self.key, self.title.text(), self.undo.isChecked(), self.plan if commit else None)
        self.parent().lan_request.emit("media_plan", args, future)

        def poll():
            if serial != self.serial:
                return
            if not future.done():
                QTimer.singleShot(40, self, poll)
                return
            self.setEnabled(True)
            try:
                self.plan = root, diff = future.result()
            except Exception as exc:
                self.preview.setPlainText(str(exc) or tr("Ошибка"))
                self.apply.setEnabled(False)
                return
            if commit:
                self.accept()
                return
            changes = [f"{old}   →   {new}" for old, new in diff.values()]
            self.preview.setPlainText("\n\n".join([root] + (changes or [self.words[8]])))
            self.apply.setEnabled(bool(diff))
        poll()

    def lookup(self):
        if self.parent().settings.vpn_interface:
            from .vpn import labels
            self.preview.setPlainText(labels(language())[4])
            return
        token = self.token.text().strip()
        query = self.title.text().strip()
        if not query or not token or not token.isascii() or any(
                not (c.isalnum() or c in ".-_") for c in token):
            self.results.clear()
            self.results.addItem(self.words[10] + " + " + self.words[12])
            self.results.setEnabled(False)
            self.results.show()
            return
        url = QUrl("https://api.themoviedb.org/3/search/multi")
        params = QUrlQuery()
        params.addQueryItem("query", query)
        params.addQueryItem("language", language())
        url.setQuery(params)
        request = QNetworkRequest(url)
        request.setTransferTimeout(10000)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setRawHeader(b"Authorization", b"Bearer " + token.encode("ascii"))
        self.token.clear()
        self.results.hide()
        self.search.setEnabled(False)
        reply = self.network.get(request)

        def finished():
            self.search.setEnabled(not self.undo.isChecked())
            self.results.clear()
            try:
                rows = json.loads(bytes(reply.readAll()))["results"]
                for row in rows:
                    if row["media_type"] == "movie":
                        year = row.get("release_date", "")[:4]
                        self.results.addItem(row["title"] + (f" ({year})" if year else ""), True)
                    elif row["media_type"] == "tv":
                        self.results.addItem(row["name"], True)
                if not self.results.count():
                    self.results.addItem(self.words[8])
                    self.results.setEnabled(False)
                else:
                    self.results.setCurrentIndex(-1)
                    self.results.setPlaceholderText(self.words[10])
                    self.results.setEnabled(not self.undo.isChecked())
            except (ValueError, KeyError, TypeError):
                self.results.addItem("TMDB · " + tr("Ошибка"))
                self.results.setEnabled(False)
            self.results.show()
            reply.deleteLater()
        reply.finished.connect(finished)
