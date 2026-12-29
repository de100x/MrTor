from . import __version__
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
import sys

from PySide6.QtCore import QSettings, QItemSelectionModel, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter, QStackedWidget,
                               QSystemTrayIcon, QTabBar, QTableView, QTableWidget, QTableWidgetItem,
                               QSizePolicy, QVBoxLayout, QWidget)

from .i18n import LANGUAGES, language, set_language, tr, translate_message
from .config import Settings
from .download_dialog import DownloadDialog, words as download_words
from .profile_dialog import ProfileDialog, words as profile_words
from .lan_dialog import LanDialog, TEXT as LAN_TEXT
from .organize_dialog import MediaDialog, LABELS as MEDIA_TEXT
from .tv_dialog import TVDialog, WORDS as TV_TEXT
from .threat_text import TEXT as SECURITY, describe
from PySide6.QtWidgets import QInputDialog
from .creator_dialog import CreatorDialog
from .network_mode import MODE_LABELS
from . import schedule_dialog
from . import vpn
from .desktop import register_windows_protocols, set_autostart, windows_autostart_state
from .dialogs import AboutDialog, AddDialog, LabelsDialog, MigrationDialog, SettingsDialog, heading
from .search_dialog import SearchDialog
from .statistics import StatisticsDialog
from .health_dialog import HealthDialog, words as health_words
from .streaming import MEDIA_TYPES
from .theme import apply_theme, icon
from .transfer_view import DOWNLOAD, TransferDelegate, TransferModel, quantity, size_text, speed_text


FILTERS = (
    ("all", "Все передачи", "all"), ("download", "Скачиваются", "down"),
    ("seed", "Раздаются", "up"), ("complete", "Завершённые", "check"),
    ("stopped", "Остановленные", "pause"),
)
DETAIL_TABS = (("info", "Общее"), ("files", "Файлы"), ("peers", "Пиры"),
               ("trackers", "Трекеры"), ("history", "История"))


def refresh_symbol(widget):
    spec = widget.property("mrtorSymbol")
    if spec is None:
        return
    symbol, color, size = spec
    picture = icon(symbol, color, size)
    if isinstance(widget, QLabel):
        widget.setPixmap(picture.pixmap(QSize(size, size)))
    else:
        widget.setIcon(picture)


def set_symbol(widget, symbol, color="muted", size=17):
    widget.setProperty("mrtorSymbol", (symbol, color, size))
    refresh_symbol(widget)


def button(text, symbol=None, name="", color="muted"):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if symbol:
        set_symbol(widget, symbol, color)
        widget.setIconSize(QSize(17, 17))
    return widget


def glyph(symbol, color, size):
    label = QLabel()
    set_symbol(label, symbol, color, size)
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


class Metric(QFrame):
    def __init__(self, title, symbol, tint):
        super().__init__()
        self.setObjectName("metric")
        self.setMinimumHeight(84)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(1)
        top = QHBoxLayout()
        top.setSpacing(7)
        top.addWidget(glyph(symbol, tint, 17))
        label = heading(title, "metricLabel")
        label.setToolTip(title)
        top.addWidget(label)
        top.addStretch()
        layout.addLayout(top)
        value = QHBoxLayout()
        value.setSpacing(6)
        self.number = heading("0", "metricValue")
        self.unit = heading("", "metricUnit")
        value.addWidget(self.number, 0, Qt.AlignmentFlag.AlignBottom)
        value.addWidget(self.unit, 0, Qt.AlignmentFlag.AlignBottom)
        value.addStretch()
        layout.addLayout(value)
        self.foot = heading("", "metricFoot")
        self.foot.setMinimumWidth(0)
        self.foot.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.foot)

    def show_value(self, number, unit, foot):
        self.number.setText(str(number))
        self.unit.setText(unit)
        self.foot.setText(foot)
        self.foot.setToolTip(foot)


class Window(QMainWindow):
    command = Signal(str, object)
    lan_request = Signal(str, object, object)
    space_checked = Signal(object, object, str)
    statistics_ready = Signal(object)
    search_finished = Signal(object, str, object, str)
    closing = Signal()
    update_clicked = Signal()

    def __init__(self, profile, *, portable_downloads: Path | None = None):
        super().__init__()
        self.profile = profile
        self.portable_downloads = portable_downloads
        self.settings = Settings()
        self.ready = False
        self.exiting = False
        self.rows = []
        self.selection = []
        self.detail_path = ""
        self.detail_signature = None
        self.filter = "all"
        self.speed = None
        self.last_notice = ""
        self.update_version = ""
        self.update_busy = False
        self.vpn_pending = False
        self.update_visible = True
        self.first_sources = []
        self.current_playback_url = ""
        self.player_dialog = None
        self.download_dialog = None
        self.diagnostic_dialog = None
        self.tray = None
        self.setWindowTitle(tr('MrTor — BitTorrent-клиент'))
        self.setWindowIcon(icon("brand", size=32))
        self.setMinimumSize(940, 645)
        self.resize(1240, 820)
        self.setAcceptDrops(True)
        self._build_content()
        self._setup_tray()
        self._shortcut("Ctrl+O", self.add_files)
        self._shortcut("Ctrl+L", self.add_magnet)
        self._shortcut(QKeySequence.StandardKey.Find, lambda: self.search.setFocus())
        self._shortcut("Ctrl+,", lambda: self.open_settings())
        self._shortcut("Ctrl+Q", self.exit_app)
        QApplication.styleHints().colorSchemeChanged.connect(self._update_theme, Qt.ConnectionType.QueuedConnection)
        self.set_ready(False)

    def _build_content(self):
        outer = QWidget()
        frame = QVBoxLayout(outer)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        columns = QHBoxLayout()
        columns.setSpacing(0)
        columns.addWidget(self._sidebar())
        columns.addWidget(self._workspace(), 1)
        frame.addLayout(columns, 1)
        frame.addWidget(self._bottom_bar())
        self.setCentralWidget(outer)
        self.table.doubleClicked.connect(lambda _: self._open_directory())

    def _shortcut(self, sequence, callback):
        action = QAction(self)
        action.setShortcut(QKeySequence(sequence))
        action.triggered.connect(callback)
        self.addAction(action)

    def _sidebar(self):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(222)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 18, 14, 14)
        layout.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        brand.addWidget(glyph("brand", "accent", 42))
        word = QVBoxLayout()
        word.setSpacing(0)
        word.addWidget(heading("MrTor", "brand"))
        word.addWidget(heading(tr('BitTorrent-клиент'), "brandHint"))
        brand.addLayout(word, 1)
        layout.addLayout(brand)
        layout.addSpacing(6)
        self.language_combo = QComboBox()
        self.language_combo.setAccessibleName(tr("Язык интерфейса"))
        self.language_combo.setToolTip(tr("Язык интерфейса"))
        for code, label in LANGUAGES:
            self.language_combo.addItem(label, code)
        self.language_combo.setCurrentIndex(self.language_combo.findData(language()))
        self.language_combo.activated.connect(self._select_language)
        layout.addWidget(self.language_combo)
        layout.addSpacing(8)
        layout.addWidget(self._nav_heading(tr('БИБЛИОТЕКА')))
        self.nav = {}
        for key, label, symbol in FILTERS:
            item = button(tr(label), symbol, "nav")
            item.setCheckable(True)
            item.clicked.connect(lambda _, value=key: self._set_filter(value))
            layout.addWidget(item)
            self.nav[key] = item
        self.nav["all"].setChecked(True)
        find = button(tr("Поиск торрентов"), "search", "nav")
        find.clicked.connect(self.open_search)
        layout.addWidget(find)
        layout.addSpacing(12)
        layout.addWidget(self._nav_heading(tr('АВТОМАТИЗАЦИЯ')))
        self.watch_button = button(tr('Папки наблюдения'), "folder", "nav")
        self.rss_button = button(tr('RSS-ленты'), "rss", "nav")
        self.watch_button.clicked.connect(lambda: self.open_settings("watches"))
        self.rss_button.clicked.connect(self._rss_menu)
        layout.addWidget(self.watch_button)
        layout.addWidget(self.rss_button)
        layout.addStretch()
        separator = heading("", "separator")
        separator.setFixedHeight(1)
        layout.addWidget(separator)
        self.library_button = button(tr("Импорт и экспорт"), "all", "nav")
        self.library_button.clicked.connect(self._library_menu)
        layout.addWidget(self.library_button)
        self.statistics_button = button(tr("Статистика"), "speed", "nav")
        self.statistics_button.clicked.connect(self.open_statistics)
        layout.addWidget(self.statistics_button)
        self.settings_button = button(tr('Настройки'), "settings", "nav")
        self.settings_button.clicked.connect(lambda: self.open_settings())
        layout.addWidget(self.settings_button)
        about = button(tr("О проекте"), "info", "nav")
        about.clicked.connect(self._about)
        layout.addWidget(about)
        return sidebar

    @staticmethod
    def _nav_heading(text):
        label = heading(text, "navHeading")
        label.setContentsMargins(10, 0, 0, 6)
        return label

    def _workspace(self):
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(12)
        header = QHBoxLayout()
        header.setSpacing(8)
        self.title = heading(tr('Передачи'), "headline")
        header.addWidget(self.title)
        header.addStretch()
        self.magnet_button = button(tr('Magnet-ссылка'), "link")
        create = button(tr("Создать .torrent"))
        create.clicked.connect(self.open_creator)
        self.add_button = button(tr('Добавить .torrent'), "plus", "primary", "primary_text")
        self.magnet_button.clicked.connect(self.add_magnet)
        self.add_button.clicked.connect(self.add_files)
        header.addWidget(create)
        header.addWidget(self.magnet_button)
        header.addWidget(self.add_button)
        layout.addLayout(header)
        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.down = Metric(tr('Скачивание'), "down", "sky")
        self.up = Metric(tr('Отдача'), "up", "accent")
        self.queue = Metric(tr('Очередь'), "all", "violet")
        for metric in (self.down, self.up, self.queue):
            metrics.addWidget(metric, 1)
        layout.addLayout(metrics)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.setHandleWidth(12)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self._transfer_panel())
        self.splitter.addWidget(self._details_panel())
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([382, 184])
        layout.addWidget(self.splitter, 1)
        return wrapper

    def _transfer_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumHeight(230)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 10, 1, 6)
        layout.setSpacing(8)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(13, 0, 13, 0)
        toolbar.setSpacing(7)
        self.total_label = heading(tr('Список раздач'), "sectionTitle")
        toolbar.addWidget(self.total_label)
        self.total_badge = heading("0", "muted")
        toolbar.addWidget(self.total_badge)
        toolbar.addStretch()
        self.categories = QComboBox()
        self.tags = QComboBox()
        for combo, label in ((self.categories, tr('Все категории')), (self.tags, tr('Все теги'))):
            combo.addItem(label, None)
            combo.setAccessibleName(label)
            combo.setMaximumWidth(146)
            combo.currentIndexChanged.connect(self._render_rows)
            toolbar.addWidget(combo)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr('Поиск раздач'))
        self.search.setAccessibleName(tr('Поиск раздач'))
        self.search.setClearButtonEnabled(True)
        search_symbol = QAction(self.search)
        set_symbol(search_symbol, "search")
        self.search.addAction(search_symbol, QLineEdit.ActionPosition.LeadingPosition)
        self.search.setMaximumWidth(181)
        self.search.textChanged.connect(self._render_rows)
        toolbar.addWidget(self.search)
        self.controls = []
        for text, symbol, handler in ((tr('Возобновить'), "play", lambda: self._change("resume")),
                                       (tr('Приостановить'), "pause", lambda: self._change("pause")),
                                       (tr('Действия'), "more", lambda: self._transfer_menu())):
            action = button("", symbol, "toolbar")
            action.setToolTip(text)
            action.setAccessibleName(text)
            action.clicked.connect(handler)
            toolbar.addWidget(action)
            self.controls.append(action)
        layout.addLayout(toolbar)
        self.transfers = QStackedWidget()
        self.table = QTableView()
        self.table.setObjectName("transfers")
        self.table.setShowGrid(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(52)
        self.table.setMouseTracking(True)
        self.table.setAlternatingRowColors(True)
        self.table.setAccessibleName(tr("Список раздач"))
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._transfer_menu)
        self.model = TransferModel(self.table)
        self.table.setModel(self.model)
        self.table.setItemDelegate(TransferDelegate(self.table))
        self.table.selectionModel().selectionChanged.connect(self._selected)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setMinimumSectionSize(40)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for index, width in enumerate((128, 110, 90, 96, 96, 58, 84), start=1):
            title = self.model.headerData(index, Qt.Orientation.Horizontal)
            header.resizeSection(index, max(width, header.fontMetrics().horizontalAdvance(title) + 24))
        self.column_settings = QSettings(str(Path(self.profile) / "columns.ini"), QSettings.Format.IniFormat)
        header.setSectionsMovable(True)
        if self.column_settings.contains("layout"):
            header.restoreState(self.column_settings.value("layout"))
        header.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header.customContextMenuRequested.connect(self._column_menu)
        header.sectionMoved.connect(self._save_columns)
        header.sectionResized.connect(self._save_columns)
        self.transfers.addWidget(self.table)
        self.empty = QWidget()
        empty = QVBoxLayout(self.empty)
        empty.setSpacing(8)
        empty.addStretch()
        self.empty_icon = glyph("tray", "accent", 29)
        self.empty_icon.setObjectName("emptyIcon")
        self.empty_icon.setFixedSize(64, 64)
        empty.addWidget(self.empty_icon, 0, Qt.AlignmentFlag.AlignHCenter)
        empty.addSpacing(3)
        self.empty_title = heading(tr('Пока нет раздач'), "emptyTitle")
        self.empty_hint = heading(tr('Перетащите .torrent сюда или вставьте magnet-ссылку.'), "muted")
        empty.addWidget(self.empty_title, 0, Qt.AlignmentFlag.AlignHCenter)
        empty.addWidget(self.empty_hint, 0, Qt.AlignmentFlag.AlignHCenter)
        empty.addSpacing(4)
        self.empty_action = button(tr('Открыть .torrent'), "plus")
        self.empty_action.clicked.connect(self.add_files)
        empty.addWidget(self.empty_action, 0, Qt.AlignmentFlag.AlignHCenter)
        empty.addStretch()
        self.transfers.addWidget(self.empty)
        self.transfers.setCurrentWidget(self.empty)
        layout.addWidget(self.transfers, 1)
        return panel

    def _details_panel(self):
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setMinimumHeight(126)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(1, 0, 1, 5)
        layout.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(13, 0, 13, 0)
        header.setSpacing(12)
        header.addWidget(heading(tr('Детали раздачи'), "sectionTitle"))
        self.tabs = QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setDrawBase(False)
        for _, label in DETAIL_TABS:
            self.tabs.addTab(tr(label))
        self.tabs.currentChanged.connect(self._request_details)
        header.addWidget(self.tabs)
        header.addStretch()
        layout.addLayout(header)
        self.details = QStackedWidget()
        placeholder = heading(tr('Выберите раздачу, чтобы посмотреть её детали.'), "muted")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.details.addWidget(placeholder)
        self.info = QWidget()
        self.info_layout = QGridLayout(self.info)
        self.info_layout.setContentsMargins(15, 8, 15, 5)
        self.info_layout.setHorizontalSpacing(12)
        self.info_layout.setColumnStretch(1, 1)
        self.info_pairs = {}
        for index, (key, label) in enumerate((("path", tr('Папка')), ("hash", "Info hash"), ("labels", tr('Категория и теги')),
                                               ("totals", tr('Передано')), ("error", tr('Сообщение')))):
            name = heading(label, "muted")
            value = heading("—", "status")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value.setWordWrap(True)
            self.info_layout.addWidget(name, index, 0, Qt.AlignmentFlag.AlignTop)
            self.info_layout.addWidget(value, index, 1)
            self.info_pairs[key] = (name, value)
        self.info_layout.setRowStretch(5, 1)
        self.details.addWidget(self.info)
        self.detail_table = QTableWidget()
        self.detail_table.setObjectName("detailTable")
        self.detail_table.setShowGrid(False)
        self.detail_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.detail_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.detail_table.verticalHeader().hide()
        self.detail_table.itemChanged.connect(self._file_changed)
        self.detail_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.detail_table.customContextMenuRequested.connect(self._details_menu)
        self.details.addWidget(self.detail_table)
        layout.addWidget(self.details, 1)
        return panel

    def _bottom_bar(self):
        footer = QWidget()
        footer.setObjectName("bottomBar")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(20, 4, 17, 4)
        layout.setSpacing(8)
        layout.addWidget(glyph("network", "accent", 15))
        self.network = heading(tr('Запуск ядра…'), "status")
        layout.addWidget(self.network)
        self.vpn_button = button("", "network", "statusButton")
        self.vpn_button.clicked.connect(lambda: self.open_settings("vpn"))
        layout.addWidget(self.vpn_button)
        self.notice = heading("", "status")
        self.notice.setTextFormat(Qt.TextFormat.PlainText)
        self.notice.setMinimumWidth(0)
        layout.addWidget(self.notice, 1)
        self.update_button = button("", "info", "statusButton")
        self.update_button.clicked.connect(lambda: self.update_clicked.emit())
        self.show_release(self.update_version, self.update_busy, self.update_visible)
        layout.addWidget(self.update_button)
        self.speed_button = button(tr('Обычная скорость'), "speed", "statusButton")
        self.speed_button.clicked.connect(self._speed_menu)
        layout.addWidget(self.speed_button)
        return footer

    def show_release(self, version="", busy=False, visible=True):
        self.update_version, self.update_busy, self.update_visible = version, busy, visible
        self.update_button.setText(f"v{__version__} → v{version}" if version else f"v{__version__}")
        self.update_button.setToolTip(tr("Обновить до {0}", version) if version else tr("Проверить обновления"))
        self.update_button.setEnabled(not busy)
        self.update_button.setVisible(visible)

    def set_ready(self, ready):
        self.ready = ready
        for widget in (self.language_combo, self.add_button, self.magnet_button, self.settings_button, self.watch_button,
                       self.rss_button, self.speed_button, self.empty_action, self.library_button, self.statistics_button):
            widget.setEnabled(ready)
        self._set_controls()
        if ready:
            self._render_rows()

    def _select_language(self, index):
        code = self.language_combo.itemData(index)
        if code and code != self.settings.language:
            self.command.emit("language", code)

    def receive_settings(self, data):
        self.vpn_pending = False
        previous = self.settings
        self.settings = Settings.unpack(data)
        if (self.last_notice.startswith("Не удалось открыть входящий порт.")
                and (previous.port, previous.listen_ipv6, previous.vpn_interface)
                != (self.settings.port, self.settings.listen_ipv6, self.settings.vpn_interface)):
            self.last_notice = ""
            self.notice.clear()
            self.notice.setToolTip("")
        if self.settings.language != language():
            self._rebuild_language()
        self.language_combo.setCurrentIndex(self.language_combo.findData(self.settings.language))
        self._update_theme()
        self.network.setText(tr('Локальная сессия  ·  порт {0}', self.settings.port))
        self._vpn_status(None)
        self.set_ready(True)
        self._facets()
        if self.first_sources:
            sources, self.first_sources = self.first_sources, []
            QTimer.singleShot(0, lambda: self.accept_sources(sources))

    def _rebuild_language(self):
        if self.diagnostic_dialog:
            self.diagnostic_dialog.close()
            self.diagnostic_dialog.deleteLater()
            self.diagnostic_dialog = None
        search, sizes, tab = self.search.text(), self.splitter.sizes(), self.tabs.currentIndex()
        filters = self.categories.currentData(), self.tags.currentData()
        selected, speed = self.selection.copy(), self.speed
        set_language(self.settings.language)
        if self.download_dialog is not None:
            self.download_dialog.retranslate()
        self.setWindowTitle(tr("MrTor — BitTorrent-клиент"))
        previous = self.takeCentralWidget()
        self._build_content()
        self._facets()
        for widget, value in zip((self.categories, self.tags), filters):
            widget.blockSignals(True)
            widget.setCurrentIndex(max(0, widget.findData(value)))
            widget.blockSignals(False)
        self.search.blockSignals(True)
        self.search.setText(search)
        self.search.blockSignals(False)
        self.selection = selected
        self.splitter.setSizes(sizes)
        self._set_filter(self.filter)
        self.tabs.setCurrentIndex(tab)
        self._request_details()
        if speed is not None:
            self.speed = None
            self.snapshot(self.rows, speed)
        if self.tray is not None:
            self._setup_tray_menu()
        if self.last_notice:
            self.notify(self.last_notice)
        previous.deleteLater()

    def _update_theme(self):
        if apply_theme(self.settings.theme):
            for widget in self.findChildren(QObject):
                refresh_symbol(widget)
            self.table.viewport().update()

    def _set_filter(self, key):
        self.filter = key
        for name, widget in self.nav.items():
            widget.setChecked(name == key)
        self.title.setText({"all": tr('Передачи'), "download": tr('Скачиваются'), "seed": tr('Раздаются'),
                            "complete": tr('Завершённые'), "stopped": tr('Остановленные')}[key])
        self._render_rows()

    def _vpn_status(self, tunnel):
        words = vpn.labels(self.settings.language)
        mode = (2 if tunnel else 3) if self.settings.vpn_interface else 1
        self.vpn_button.setText(words[mode])
        self.network.setVisible(mode == 1)
        self.vpn_button.setToolTip(" · ".join(tunnel) if mode == 2 else words[6])
        set_symbol(self.vpn_button, "network", {1: "muted", 2: "accent", 3: "red"}[mode])

    def snapshot(self, rows, speed):
        self._vpn_status(speed[5] if len(speed) > 5 else None)
        self.rows = rows
        downloading = sum(row.state in DOWNLOAD for row in rows)
        seeding = sum(row.state == "seeding" for row in rows)
        queued = sum(row.state == "queued" for row in rows)
        completed = sum(row.complete for row in rows)
        total_down = sum(row.down for row in rows)
        total_up = sum(row.up for row in rows)
        for metric, value, desc in ((self.down, total_down, tr('Активных загрузок · {0}', downloading)),
                                    (self.up, total_up, tr('Активных раздач · {0}', seeding))):
            number, unit = quantity(value)
            metric.show_value(number, unit + tr('/с'), desc)
        self.queue.show_value(queued, tr('в ожидании'), tr('Завершено · {0}', completed))
        if self.speed != speed:
            caption = (MODE_LABELS.get(speed[3]) or schedule_dialog.caption(speed[3])) if len(speed) > 3 else None
            self.speed_button.setText(tr(caption or ('Альтернативная скорость' if speed[0] else 'Обычная скорость')))
            set_symbol(self.speed_button, "speed", "accent" if speed[0] else "muted")
            detail = (tr("Раздачи приостановлены сетевым профилем") if len(speed) > 4 and speed[4]
                      else tr('Скачивание · {0}\nОтдача · {1}', self._limit(speed[1]), self._limit(speed[2])))
            self.speed_button.setToolTip(detail)
            self.speed = speed
        if self.tray:
            self.tray.setToolTip(f"MrTor · ↓ {speed_text(total_down)} · ↑ {speed_text(total_up)}")
        self._facets()
        self._render_rows()

    @staticmethod
    def _limit(value):
        return tr('{0} КиБ/с', value) if value else tr('без лимита')

    def _facets(self):
        categories = {row.category for row in self.rows} | {item.name for item in self.settings.categories}
        tags = {tag for row in self.rows for tag in row.tags} | {item.name for item in self.settings.tags}
        self._facet(self.categories, tr('Все категории'), categories, tr('Без категории'))
        self._facet(self.tags, tr('Все теги'), tags)

    @staticmethod
    def _facet(combo, first, values, empty=None):
        entries = [(first, None)] + [(value or empty, value) for value in sorted(values, key=str.casefold)]
        if [combo.itemData(index) for index in range(combo.count())] == [value for _, value in entries]:
            return
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for text, value in entries:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)

    def _render_rows(self, *_):
        if not hasattr(self, "model"):
            return
        query = self.search.text().strip().casefold()
        category, tag = self.categories.currentData(), self.tags.currentData()
        def matches(row):
            filters = {"all": True, "download": row.state in DOWNLOAD, "seed": row.state == "seeding",
                       "complete": row.complete, "stopped": row.state in ("stopped", "error")}
            return (filters[self.filter] and (category is None or category == row.category)
                    and (tag is None or tag in row.tags)
                    and (not query or query in " ".join((row.name, row.category, *row.tags)).casefold()))

        rows = [row for row in self.rows if matches(row)]
        changed = [row.key for row in rows] != [row.key for row in self.model.rows]
        if changed:
            selected = set(self.selection)
            model_selection = self.table.selectionModel()
            model_selection.blockSignals(True)
            self.model.set_rows(rows)
            for index, row in enumerate(rows):
                if row.key in selected:
                    model_selection.select(self.model.index(index, 0), QItemSelectionModel.SelectionFlag.Select |
                                           QItemSelectionModel.SelectionFlag.Rows)
            model_selection.blockSignals(False)
            self._selected()
        else:
            self.model.set_rows(rows)
        self.total_badge.setText(str(len(rows)))
        if rows:
            self.transfers.setCurrentWidget(self.table)
            return
        self.transfers.setCurrentWidget(self.empty)
        filtered = bool(query or self.filter != "all" or category is not None or tag is not None)
        self.empty_title.setText(tr('Ничего не найдено') if filtered else tr('Пока нет раздач'))
        self.empty_hint.setText(tr('Измените фильтр или поисковый запрос.') if filtered else
                                tr('Перетащите .torrent сюда или вставьте magnet-ссылку.'))
        self.empty_action.setVisible(not filtered)

    def _selected(self, *_):
        previous = self.selection[0] if self.selection else None
        self.selection = [self.model.rows[index.row()].key for index in self.table.selectionModel().selectedRows()]
        self._set_controls()
        if previous != (self.selection[0] if self.selection else None):
            self._request_details()

    def _set_controls(self):
        for control in self.controls:
            control.setEnabled(self.ready and bool(self.selection))

    def _request_details(self, *_):
        key = self.selection[0] if self.selection else ""
        self.detail_signature = None
        self.detail_path = ""
        self.command.emit("details", (key, DETAIL_TABS[self.tabs.currentIndex()][0]))
        self.details.setCurrentIndex(0)

    def show_details(self, key, tab, data):
        if (not self.selection or key != self.selection[0] or data is None
                or tab != DETAIL_TABS[self.tabs.currentIndex()][0]):
            return
        signature = key, tab, data
        if self.detail_signature == signature:
            return
        previous = self.detail_signature
        self.detail_signature = signature
        if tab == "info":
            self.detail_path = data["path"]
            received, sent = data.get("downloaded", 0), data.get("uploaded", 0)
            ratio = f"{sent / received:.2f}" if received else "—"
            values = {"path": data["path"], "hash": data["hash"], "error": data.get("error", ""),
                      "labels": " · ".join(part for part in (data["category"], ", ".join(data["tags"])) if part) or "—",
                      "totals": tr('↓ {0}   ↑ {1}   ·   Ратио {2}', size_text(received), size_text(sent), ratio)}
            for name, (caption, widget) in self.info_pairs.items():
                if name == "error":
                    values[name] = translate_message(values[name])
                caption.setVisible(bool(values[name]))
                widget.setText(values[name])
                widget.setToolTip(values[name])
                widget.setVisible(bool(values[name]))
            self.details.setCurrentWidget(self.info)
            return
        tables = {"files": (tr('Загружать'), tr('Файл'), tr('Размер'), tr('Скачано'), tr('Приоритет')),
                  "peers": (tr('Адрес'), tr('Клиент'), tr('Прогресс'), tr('Скачивание'), tr('Отдача')),
                  "trackers": ("URL", tr('Уровень'), tr('Ответ получен')), "history": (tr('Местное время'), tr('Событие'))}
        table = self.detail_table
        table.blockSignals(True)
        if previous is None or previous[:2] != signature[:2]:
            table.clear()
            table.setColumnCount(len(tables[tab]))
            table.setHorizontalHeaderLabels(tables[tab])
            header = table.horizontalHeader()
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(1 if tab in ("history", "files") else 0, QHeaderView.ResizeMode.Stretch)
        table.setRowCount(len(data))
        for row, values in enumerate(data):
            if tab == "files":
                index, path, size, done, prio = values
                display = ("", path, size_text(size), f"{done / size:.0%}" if size else "—",
                           tr('Высокий') if prio > 4 else tr('Обычный') if prio == 4
                           else tr('Низкий') if prio else tr('Пропуск'))
                self._set_detail_row(row, display)
                check = table.item(row, 0)
                check.setFlags(check.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                check.setData(Qt.ItemDataRole.UserRole, index)
                check.setCheckState(Qt.CheckState.Checked if prio else Qt.CheckState.Unchecked)
            elif tab == "peers":
                address, port, name, progress, down, up = values
                endpoint = f"[{address}]:{port}" if ":" in address else f"{address}:{port}"
                self._set_detail_row(row, (endpoint, name, f"{progress:.0%}", speed_text(down), speed_text(up)))
                table.item(row, 0).setData(Qt.ItemDataRole.UserRole, address)
            elif tab == "trackers":
                url, tier, verified = values
                self._set_detail_row(row, (url, str(tier), tr('Да') if verified else tr('Ожидание')))
            else:
                timestamp, message = values
                local = datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc).astimezone()
                stamp_format = "%Y-%m-%d %H:%M:%S" if language() == "en" else "%d.%m.%Y %H:%M:%S"
                self._set_detail_row(row, (local.strftime(stamp_format), translate_message(message)))
        table.blockSignals(False)
        self.details.setCurrentWidget(table)

    def _set_detail_row(self, row, values):
        for column, text in enumerate(values):
            item = self.detail_table.item(row, column)
            if item is None:
                item = QTableWidgetItem()
                self.detail_table.setItem(row, column, item)
            if item.text() != str(text):
                item.setText(str(text))
                item.setToolTip(str(text))

    def _file_changed(self, item):
        if self.selection and self.tabs.currentIndex() == 1 and item.column() == 0:
            index = item.data(Qt.ItemDataRole.UserRole)
            priority = 4 if item.checkState() == Qt.CheckState.Checked else 0
            self.command.emit("files", (self.selection[0], [(index, priority)]))

    def _details_menu(self, position):
        if self.tabs.currentIndex() == 2:
            row = self.detail_table.rowAt(position.y())
            item = self.detail_table.item(row, 0) if row >= 0 else None
            if item is not None:
                address = item.data(Qt.ItemDataRole.UserRole)
                menu = QMenu(self)
                menu.addAction(tr("Заблокировать пира…"), lambda: self._ban_peer(address))
                menu.exec(self.detail_table.viewport().mapToGlobal(position))
            return
        self._file_menu(position)

    def _ban_peer(self, address):
        if not address:
            return
        answer = QMessageBox.question(self, tr("IP-фильтр"), tr("Заблокировать IP {0} для всех раздач?", address),
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            self.command.emit("ban_peer", address)

    def _file_menu(self, position):
        if not self.selection or self.tabs.currentIndex() != 1:
            return
        row = self.detail_table.rowAt(position.y())
        if row < 0:
            return
        file_check = self.detail_table.item(row, 0)
        index = file_check.data(Qt.ItemDataRole.UserRole)
        key = self.selection[0]
        menu = QMenu(self)
        menu.addAction("VirusTotal · SHA-256…", lambda: self._check_hash(key, index))
        for label, priority in ((tr('Низкий приоритет'), 1), (tr('Обычный приоритет'), 4),
                                (tr('Высокий приоритет'), 7), (tr('Пропустить файл'), 0)):
            menu.addAction(label, lambda checked=False, value=priority: self.command.emit("files", (key, [(index, value)])))
        if Path(self.detail_table.item(row, 1).text()).suffix.lower() in MEDIA_TYPES:
            menu.addSeparator()
            label = ("Включить загрузку и воспроизвести" if file_check.checkState() == Qt.CheckState.Unchecked
                     else "Воспроизвести во время скачивания")
            menu.addAction(tr(label), lambda: self.command.emit("playback", (key, index)))
            menu.addAction(TV_TEXT[language()][0] + "…", lambda: TVDialog(self, key, index).exec()).setEnabled(not self.settings.vpn_interface)
        if any(item.key == key and item.streaming for item in self.rows):
            menu.addAction(tr("Копировать адрес воспроизведения"),
                           lambda: QApplication.clipboard().setText(self.current_playback_url))
            menu.addAction(tr("Остановить воспроизведение"), self.stop_player)
        menu.exec(self.detail_table.viewport().mapToGlobal(position))

    def _check_hash(self, key, index):
        token, ok = QInputDialog.getText(self, "VirusTotal", SECURITY[language()][12],
                                         QLineEdit.EchoMode.Password)
        if ok and token.strip():
            self.command.emit("change", ("vt", [key], (index, token.strip())))

    def _show_scan(self, row):
        box = QMessageBox(self)
        box.setWindowTitle(SECURITY[language()][16])
        box.setTextFormat(Qt.TextFormat.PlainText)
        text = describe(row.findings, language())
        box.setText(row.name + "\n" + text.splitlines()[0])
        box.setDetailedText(text)
        box.exec()

    def _change(self, name, value=None):
        if self.selection:
            self.command.emit("change", (name, self.selection.copy(), value))

    def _save_columns(self, *_):
        self.column_settings.setValue("layout", self.table.horizontalHeader().saveState())

    def _column_menu(self, point):
        header = self.table.horizontalHeader()
        menu = QMenu(self)
        for i in range(1, self.model.columnCount()):
            action = menu.addAction(self.model.headerData(i, Qt.Orientation.Horizontal))
            action.setCheckable(True)
            action.setChecked(not header.isSectionHidden(i))
            action.toggled.connect(lambda visible, index=i: header.setSectionHidden(index, not visible))
        menu.exec(header.mapToGlobal(point))
        self._save_columns()

    def open_diagnostics(self):
        from .diagnostic_dialog import DiagnosticsDialog
        if self.diagnostic_dialog is None:
            self.diagnostic_dialog = DiagnosticsDialog(self)
        dialog = self.diagnostic_dialog
        dialog.show()
        dialog.raise_()
        dialog.timer.start()
        dialog.pending = False
        dialog.refresh()

    def show_diagnostics(self, data):
        if self.diagnostic_dialog and self.diagnostic_dialog.isVisible():
            self.diagnostic_dialog.update_report(data)

    def show_differences(self, result):
        key, digest, name, changes = result
        box = QMessageBox(self)
        box.setWindowTitle(tr("Изменения раздачи"))
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(name + "\n\n" + tr("Добавлено (+), исключено (−), размер изменён (~). Размеры в байтах.") +
                    "\n" + "\n".join(changes.splitlines()[:5])[:480])
        box.setDetailedText(changes)
        box.setInformativeText(tr("Заменить задачу и проверить файлы? Совпадающие части сохранятся. Изменённые данные могут быть перезаписаны. Исключённые файлы останутся на диске."))
        apply = box.addButton(tr("Обновить раздачу"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Cancel))
        box.exec()
        if box.clickedButton() is apply:
            self.command.emit("update_revision", (key, digest))

    def _open_page(self, url):
        box = QMessageBox(self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(tr("Открыть ссылку из метаданных в браузере?") + "\n" + url)
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl(url))

    def _compare_source(self):
        key = self.selection[0]
        path, _ = QFileDialog.getOpenFileName(self, tr("Сравнить с .torrent…"), "", "BitTorrent (*.torrent)")
        if path:
            self.command.emit("compare_source", (key, path))

    def _transfer_menu(self, position=None):
        if not self.ready:
            return
        if position is not None:
            index = self.table.indexAt(position)
            if not index.isValid():
                return
            selection = self.table.selectionModel()
            if not selection.isRowSelected(index.row(), index.parent()):
                selection.setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect |
                                          QItemSelectionModel.SelectionFlag.Rows)
        if not self.selection:
            return
        menu = QMenu(self)
        menu.addAction(tr('Возобновить'), lambda: self._change("resume"))
        menu.addAction(tr('Приостановить'), lambda: self._change("pause"))
        row = next((r for r in self.rows if len(self.selection) == 1 and self.selection[0] == r.key), None)
        if row and row.page:
            menu.addAction(tr("Открыть страницу раздачи"), lambda: self._open_page(row.page))
        if row and row.source_change:
            menu.addAction(tr("Изменения раздачи"), lambda: self.command.emit("differences", row.key))
        menu.addAction(tr("Сравнить с .torrent…"), self._compare_source).setEnabled(len(self.selection) == 1)
        menu.addAction(tr('Перепроверить файлы'), lambda: self._change("recheck"))
        menu.addAction(SECURITY[language()][0], lambda: self._change("scan"))
        if row and row.findings:
            menu.addAction(SECURITY[language()][16] + "…", lambda: self._show_scan(row))
        menu.addAction(tr("Докачать из других раздач"), lambda: self._change("merge")).setEnabled(len(self.selection) == 1)
        selected = [row for row in self.rows if row.key in self.selection]
        prioritization = menu.addMenu(tr("Приоритет раздачи"))
        for priority, label in ((-1, "Низкий"), (0, "Обычный"), (1, "Высокий")):
            choice = prioritization.addAction(tr(label))
            choice.setCheckable(True)
            choice.setChecked(bool(selected) and all(row.priority == priority for row in selected))
            choice.triggered.connect(lambda _, value=priority: self._change("priority", value))
        sequential = menu.addAction(tr("Скачивать по порядку"))
        sequential.setCheckable(True)
        sequential.setChecked(bool(selected) and all(row.sequential for row in selected))
        sequential.triggered.connect(lambda checked: self._change("sequential", checked))
        menu.addSeparator()
        menu.addAction(tr('Поднять в очереди'), lambda: self._change("up")).setEnabled(len(self.selection) == 1)
        menu.addAction(tr('Опустить в очереди'), lambda: self._change("down")).setEnabled(len(self.selection) == 1)
        menu.addAction(tr('Категория и теги…'), self._edit_labels).setEnabled(len(self.selection) == 1)
        menu.addSeparator()
        menu.addAction(tr('Открыть папку'), self._open_directory).setEnabled(len(self.selection) == 1)
        menu.addAction(MEDIA_TEXT[language()][4] + "…", lambda: MediaDialog(self).exec()).setEnabled(len(self.selection) == 1)
        menu.addAction(tr('Копировать magnet'), lambda: self.command.emit("magnet", self.selection[0])).setEnabled(len(self.selection) == 1)
        menu.addSeparator()
        keys = self.selection.copy()
        menu.addAction(tr("Удалить торрент…"), lambda: self._remove("remove", keys))
        menu.addAction(tr("Удалить файлы с диска…"), lambda: self._remove("delete_files", keys))
        menu.addAction(tr("Удалить торрент и файлы…"), lambda: self._remove("remove_with_files", keys))
        location = self.table.viewport().mapToGlobal(position) if position is not None else self.controls[-1].mapToGlobal(self.controls[-1].rect().bottomLeft())
        menu.exec(location)

    def _open_directory(self):
        if not self.selection:
            return
        if self.detail_path and self.tabs.currentIndex() == 0:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.detail_path))
        else:
            self.tabs.setCurrentIndex(0)
            QTimer.singleShot(350, lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.detail_path)) if self.detail_path else None)

    def _edit_labels(self):
        row = next((row for row in self.rows if row.key == self.selection[0]), None)
        if row is not None:
            dialog = LabelsDialog(self, self.settings, row.category, row.tags)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._change("labels", dialog.values())

    def _remove(self, action, keys):
        title, message = {
            "remove": ("Удалить торрент", "Удалить выбранные раздачи из списка? Файлы останутся на диске."),
            "delete_files": ("Удалить файлы с диска",
                             "Удалить файлы выбранных раздач без корзины? Раздачи останутся в списке на паузе."),
            "remove_with_files": ("Удалить торрент и файлы",
                                  "Удалить выбранные раздачи из списка и их файлы с диска без корзины?"),
        }[action]
        selected = [row.name for row in self.rows if row.key in keys]
        dialog = QMessageBox(QMessageBox.Icon.Question if action == "remove" else QMessageBox.Icon.Warning,
                             tr(title), tr(message), QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        if len(selected) == 1:
            dialog.setInformativeText(selected[0])
        else:
            dialog.setInformativeText(tr("Выбрано раздач: {0}", len(selected)))
        dialog.setDefaultButton(QMessageBox.StandardButton.No)
        if dialog.exec() == QMessageBox.StandardButton.Yes:
            self.command.emit("change", (action, keys, None))

    def _rss_menu(self):
        menu = QMenu(self)
        menu.addAction(tr('Управлять лентами…'), lambda: self.open_settings("feeds"))
        menu.addAction(tr('Правила загрузки…'), lambda: self.open_settings("rules"))
        menu.addSeparator()
        menu.addAction(tr('Опросить сейчас'), lambda: (self.command.emit("rss_refresh", None), self.notify(tr('Запрошен опрос RSS-лент'))))
        menu.exec(self.rss_button.mapToGlobal(self.rss_button.rect().bottomLeft()))

    def _fill_speed_menu(self, menu):
        menu.addAction(schedule_dialog.words()[0], lambda: self.open_settings("smart"))
        menu.addAction(tr("Диагностика подключения"), self.open_diagnostics)
        menu.addAction(health_words()[0], self.open_health)
        menu.addSeparator()
        for label, value in ((tr('По расписанию'), None), (tr('Обычные лимиты'), False), (tr('Альтернативные лимиты'), True)):
            menu.addAction(label, lambda checked=False, chosen=value: self.command.emit("speed", chosen))

    def _speed_menu(self):
        menu = QMenu(self)
        self._fill_speed_menu(menu)
        menu.addSeparator()
        menu.addAction(tr('Настроить лимиты…'), lambda: self.open_settings("limits"))
        menu.exec(self.speed_button.mapToGlobal(self.speed_button.rect().topLeft()))

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self._setup_tray_menu()
        self.tray.activated.connect(lambda reason: self.activate() if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                                                                               QSystemTrayIcon.ActivationReason.DoubleClick) else None)
        self.tray.show()

    def _setup_tray_menu(self):
        previous = self.tray.contextMenu()
        menu = QMenu(self)
        menu.addAction(tr('Открыть MrTor'), self.activate)
        menu.addAction(tr('Добавить .torrent…'), self.add_files)
        self._fill_speed_menu(menu.addMenu(tr('Лимит скорости')))
        menu.addSeparator()
        menu.addAction(tr('Выход'), self.exit_app)
        self.tray.setContextMenu(menu)
        if previous is not None:
            previous.deleteLater()

    def notify(self, text):
        self.last_notice = text
        text = translate_message(text)
        self.notice.setText("   ·   " + self.notice.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight,
                                                                               max(90, self.width() - 470)))
        self.notice.setToolTip(text)

    def copy_magnet(self, link):
        QApplication.clipboard().setText(link)
        self.notify(tr('Magnet-ссылка скопирована'))

    def activate(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def open_health(self):
        if self.ready:
            dialog = HealthDialog(self)
            dialog.exec()
            dialog.deleteLater()

    def open_statistics(self):
        if not self.ready:
            return
        dialog = StatisticsDialog(self)
        timer = QTimer(dialog)
        timer.timeout.connect(lambda: self.command.emit("statistics", None))
        self.statistics_ready.connect(dialog.update_data)
        timer.start(1500)
        self.command.emit("statistics", None)
        try:
            dialog.exec()
        finally:
            timer.stop()
            self.statistics_ready.disconnect(dialog.update_data)
            dialog.deleteLater()

    def set_playback_context(self, context):
        self.playback_context = context

    def open_playback(self, page_url, media_url, name):
        self.current_playback_url = media_url.replace("/media/", "/play/", 1)
        try:
            from .media_dialog import MediaDialog
        except ImportError:
            QDesktopServices.openUrl(QUrl(page_url))
            return
        if self.player_dialog is None:
            self.player_dialog = MediaDialog(self)
            self.player_dialog.finished.connect(self._player_closed)
        if getattr(self, "playback_context", None):
            self.player_dialog.set_context(*self.playback_context)
        self.player_dialog.play_stream(page_url, media_url, name)

    def _player_closed(self, *_):
        dialog, self.player_dialog = self.player_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self.command.emit("stop_playback", None)

    def stop_player(self):
        if self.player_dialog is not None:
            self.player_dialog.close()
        else:
            self.command.emit("stop_playback", None)

    def open_settings(self, section="general"):
        if not self.ready:
            return
        autostart = self.settings.autostart
        startup_note = ""
        update_autostart = False
        if sys.platform == "win32":
            try:
                state = windows_autostart_state(self.profile)
            except OSError:
                startup_note = "Не удалось проверить автозапуск в Windows."
            else:
                autostart = state.registered
                update_autostart = state.needs_update
                if state.blocked:
                    startup_note = ("Windows отключила автозапуск этой записи. Разрешите запуск MrTor в "
                                    "разделе «Параметры → Приложения → Автозагрузка».")
                elif self.settings.autostart and not autostart:
                    startup_note = "Автозапуск для этого пути не зарегистрирован. Включите его и сохраните настройки."
        dialog = SettingsDialog(self, replace(self.settings, autostart=autostart), section,
                                portable_downloads=self.portable_downloads, startup_note=startup_note)
        dialog.register_protocols.connect(lambda: self.register_protocols(dialog))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            values = dialog.result_data
            if values["vpn_interface"] and not self.settings.vpn_interface:
                if self.update_busy:
                    QMessageBox.warning(self, "VPN", vpn.labels(language())[5])
                    return
                self.vpn_pending = True
            if autostart != values["autostart"] or update_autostart:
                try:
                    set_autostart(values["autostart"], self.profile)
                except OSError as exc:
                    values["autostart"] = autostart
                    QMessageBox.warning(self, tr('Автозапуск'), translate_message(str(exc)))
            self.command.emit("settings", values)

    def register_protocols(self, parent):
        title = tr("Обработчик ссылок Windows")
        try:
            register_windows_protocols(self.profile)
        except OSError as exc:
            QMessageBox.warning(parent, title, tr("Не удалось зарегистрировать MrTor. {0}", str(exc)))
            return
        settings = "ms-settings:defaultapps"
        if sys.getwindowsversion().build >= 22000:
            settings += "?registeredAppUser=MrTor"
        if not QDesktopServices.openUrl(QUrl(settings)):
            QMessageBox.information(parent, title, tr("Выберите MrTor для MAGNET в приложениях по умолчанию Windows."))

    def add_files(self):
        if self.ready:
            self.activate()
            paths, _ = QFileDialog.getOpenFileNames(self, tr('Открыть .torrent'), "", "BitTorrent (*.torrent)",
                                                   options=QFileDialog.Option.DontUseNativeDialog)
            if paths:
                self.accept_sources(paths)

    def open_creator(self):
        if self.ready:
            dialog = CreatorDialog(self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.command.emit("create_torrent", dialog.result_data)

    def _about(self):
        AboutDialog(self).exec()

    def _library_menu(self):
        menu = QMenu(self)
        menu.addAction(LAN_TEXT[language()][0] + "…", lambda: self.open_lan(True))
        menu.addAction(LAN_TEXT[language()][1] + "…", lambda: self.open_lan(False))
        menu.addSeparator()
        menu.addAction(download_words()[0] + "…", self.open_external)
        menu.addAction(profile_words()[0] + "…", self.open_profile_sync)
        menu.addAction(tr("Экспортировать весь список…"), lambda: self._choose_library(export=True))
        menu.addAction(tr("Импортировать список…"), lambda: self._choose_library(export=False))
        menu.addSeparator()
        for kind, label in (("qbittorrent", "qBittorrent"), ("transmission", "Transmission")):
            menu.addAction(tr("Импорт из {0}…", label), lambda _, value=kind, client=label: self.migrate(value, client))
        menu.exec(self.library_button.mapToGlobal(self.library_button.rect().bottomLeft()))

    def open_external(self):
        if self.settings.vpn_interface:
            self.notify(vpn.labels(language())[4])
            return
        if self.download_dialog is None:
            self.download_dialog = DownloadDialog(self)
        self.download_dialog.retranslate()
        self.download_dialog.show()
        self.download_dialog.raise_()

    def open_profile_sync(self):
        dialog = ProfileDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def open_lan(self, send):
        if self.settings.vpn_interface:
            self.notify(vpn.labels(language())[4])
            return
        dialog = LanDialog(self, send)
        dialog.exec()
        dialog.deleteLater()

    def migrate(self, kind, client):
        dialog = MigrationDialog(self, client)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.command.emit("migrate", (kind, *dialog.result_data))

    def _choose_library(self, *, export):
        caption = tr("Экспорт списка раздач") if export else tr("Импорт списка раздач")
        dialog = QFileDialog(self, caption, str(Path.home()), tr("Список MrTor (*.mrtor.json)"))
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        if export:
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setDefaultSuffix("mrtor.json")
            dialog.selectFile("MrTor.mrtor.json")
        else:
            dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.command.emit("export_library" if export else "import_library", dialog.selectedFiles()[0])

    def migration_result(self, result):
        added, duplicates, failures, fast = result
        self.library_result((added, duplicates, failures),
                            tr("Контрольные данные для быстрого восстановления: {0} из {1}.", fast, added))

    def library_result(self, result, note=""):
        added, duplicates, failures = result
        summary = tr("Импортировано: {0} · Дубликатов: {1} · Ошибок: {2}", added, duplicates, len(failures))
        self.notice.setText(summary)
        message = QMessageBox(self)
        message.setWindowTitle(tr("Импорт списка раздач"))
        message.setIcon(QMessageBox.Icon.Warning if failures else QMessageBox.Icon.Information)
        message.setText(summary)
        if added:
            message.setInformativeText("\n".join(filter(None, (tr("Новые раздачи добавлены на паузе."), note))))
        if failures:
            message.setDetailedText("\n".join(f"{name} — {translate_message(detail)}" for name, detail in failures))
        message.exec()

    def add_magnet(self):
        if self.ready:
            self.accept_sources([])

    def open_search(self):
        if self.settings.vpn_interface:
            self.notify(vpn.labels(language())[4])
            return
        if not self.ready:
            return
        dialog = SearchDialog(self, self.settings.search_sources, self.settings.search_plugins)
        dialog.command.connect(self.command)
        self.search_finished.connect(dialog.receive)
        try:
            dialog.exec()
        finally:
            self.command.emit("cancel_search", None)
            self.search_finished.disconnect(dialog.receive)
            dialog.deleteLater()
        if dialog.settings_section:
            self.open_settings(dialog.settings_section)
        elif dialog.selection:
            source, title = dialog.selection
            self.accept_sources([source], source_title=title)

    def accept_sources(self, sources, *, source_title=None):
        self.activate()
        if not self.ready:
            self.first_sources.extend(sources)
            return
        dialog = AddDialog(self, self.settings, sources, source_title)
        if not sources:
            clipboard = QApplication.clipboard().text().strip()
            if clipboard.lower().startswith("magnet:?"):
                dialog.magnet.setText(clipboard)
        dialog.space_requested.connect(lambda request: self.command.emit("preview_space", request))
        self.space_checked.connect(dialog.show_space)
        dialog.refresh_space()
        try:
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.command.emit("add", dialog.result_data)
        finally:
            self.space_checked.disconnect(dialog.show_space)
            dialog.deleteLater()

    @staticmethod
    def _drop_sources(mime):
        files = [url.toLocalFile() for url in mime.urls() if url.isLocalFile() and url.toLocalFile().lower().endswith(".torrent")]
        if files:
            return files
        text = mime.text().strip()
        return [text] if text.lower().startswith("magnet:?") else []

    def dragEnterEvent(self, event):
        if self.ready and self._drop_sources(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        sources = self._drop_sources(event.mimeData())
        if self.ready and sources:
            event.acceptProposedAction()
            QTimer.singleShot(0, lambda: self.accept_sources(sources))

    def closeEvent(self, event):
        if self.exiting:
            event.accept()
            return
        event.ignore()
        if self.tray is not None and self.settings.tray and self.ready:
            self.hide()
        else:
            self.exit_app()

    def exit_app(self):
        if self.exiting:
            return
        self.exiting = True
        self.set_ready(False)
        self.network.setText(tr('Сохранение состояния…'))
        if self.tray is not None:
            self.tray.hide()
        self.closing.emit()
