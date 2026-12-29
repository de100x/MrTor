from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .i18n import tr, translate_message, language
from .rss_assistant import rank
from .rss_dialog import WORDS
from .search import CATEGORIES
from .transfer_view import size_text


class SearchDialog(QDialog):
    command = Signal(str, object)

    def __init__(self, parent, sources, plugins=()):
        super().__init__(parent)
        self.setWindowTitle(tr("Поиск торрентов · MrTor"))
        self.resize(800, 490)
        self.sources = [(kind, source) for kind, group in (("torznab", sources), ("plugin", plugins))
                        for source in group if source.enabled]
        self.token = None
        self.pending = 0
        self.errors = []
        self.results = []
        self.opening = None
        self.selection = None
        self.settings_section = ""

        layout = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setAccessibleName(tr("Поисковый запрос"))
        self.query.setPlaceholderText(tr("Название раздачи"))
        self.query.setMaxLength(200)
        self.query.returnPressed.connect(self.search)
        bar.addWidget(self.query, 1)
        self.providers = QComboBox()
        self.providers.setAccessibleName(tr("Источники поиска"))
        self.providers.addItem(tr("Все источники"), None)
        for kind, source in self.sources:
            self.providers.addItem(source.name, (kind, source.name))
        bar.addWidget(self.providers)
        self.categories = QComboBox()
        self.categories.setAccessibleName(tr("Категория поиска"))
        for value, label in CATEGORIES:
            self.categories.addItem(tr(label), value)
        bar.addWidget(self.categories)
        self.search_button = QPushButton(tr("Искать"))
        self.search_button.setEnabled(bool(self.sources))
        self.search_button.setDefault(True)
        self.search_button.clicked.connect(self.search)
        bar.addWidget(self.search_button)
        layout.addLayout(bar)
        self.ranked = QCheckBox(WORDS[language()][10] + " · " + WORDS[language()][11])
        self.ranked.toggled.connect(self.render_results)
        layout.addWidget(self.ranked)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([tr(label) for label in ("Название", "Источник", "Размер", "Сиды")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(self.open_result)
        layout.addWidget(self.table, 1)
        self.status = QLabel("" if self.sources else tr("Добавьте источник Torznab или поисковый плагин."))
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        configure = buttons.addButton(tr("Источники поиска…"), QDialogButtonBox.ButtonRole.ActionRole)
        configure.clicked.connect(lambda: self.configure_sources("search_sources"))
        plugins_button = buttons.addButton(tr("Плагины…"), QDialogButtonBox.ButtonRole.ActionRole)
        plugins_button.clicked.connect(lambda: self.configure_sources("search_plugins"))
        self.add = buttons.addButton(tr("Добавить раздачу…"), QDialogButtonBox.ButtonRole.ActionRole)
        self.add.setEnabled(False)
        self.add.clicked.connect(self.open_result)
        layout.addWidget(buttons)
        self.query.setFocus()

    def configure_sources(self, section):
        self.settings_section = section
        self.accept()

    def search(self):
        query = self.query.text().strip()
        if not query or not self.sources or self.opening is not None:
            return
        self.token = object()
        selected = self.providers.currentData()
        names = [(kind, source.name) for kind, source in self.sources
                 if selected is None or selected == (kind, source.name)]
        self.pending = len(names)
        self.errors.clear()
        self.results.clear()
        self.table.setRowCount(0)
        self.status.setText(tr("Поиск раздач…"))
        self.command.emit("search", (self.token, query, names, self.categories.currentData()))

    def _selection_changed(self):
        self.add.setEnabled(self.table.currentRow() >= 0 and bool(self.table.selectedItems()) and self.opening is None)

    def open_result(self, *_):
        if not self.add.isEnabled():
            return
        self.opening = self.results[self.table.currentRow()]
        self.token = object()
        self._selection_changed()
        self.search_button.setEnabled(False)
        self.status.setText(tr("Открываю раздачу…"))
        self.command.emit("open_search_result", (self.token, self.opening))

    def receive(self, token, provider, result, error):
        if self.token is not token:
            return
        if self.opening is not None:
            title = self.opening.title
            self.opening = None
            if error:
                self.status.setText(translate_message(error))
                self.search_button.setEnabled(True)
                self._selection_changed()
            else:
                self.selection = (result, title)
                self.accept()
            return

        self.pending -= 1
        if error:
            self.errors.append(f"{provider} — {translate_message(error)}")
        else:
            self.results.extend(result)
            self.render_results()
        message = tr("Найдено раздач: {0}", len(self.results))
        if self.pending:
            message += " · " + tr("Ожидаем источники: {0}", self.pending)
        if self.errors:
            message += "\n" + "\n".join(self.errors[:3])
        self.status.setText(message)

    def render_results(self):
        row = self.table.currentRow()
        selected = self.results[row] if 0 <= row < len(self.results) else None
        scoring = self.ranked.isChecked()
        self.results.sort(key=rank if scoring else lambda hit: hit.seeds if hit.seeds is not None else -1,
                          reverse=True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.results))
        for row, hit in enumerate(self.results):
            for col, value in enumerate((hit.title, hit.provider, size_text(hit.size) if hit.size is not None else "—",
                                         str(hit.seeds) if hit.seeds is not None else "—")):
                item = QTableWidgetItem(value)
                if scoring and col == 0:
                    item.setToolTip(WORDS[language()][10] + f" · {rank(hit)}")
                self.table.setItem(row, col, item)
            if hit is selected:
                self.table.selectRow(row)
