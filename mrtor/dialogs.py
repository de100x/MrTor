from dataclasses import dataclass
from pathlib import Path
import sys

import regex
from PySide6.QtCore import QSize, Qt, QTime, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTimeEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget)

from .automation import is_web
from . import __version__
from .i18n import LANGUAGES, tr, translate_message
from .config import Category, Feed, Rule, SearchPlugin, SearchSource, SEED_ACTIONS, Settings, TagLimit, THEMES, Watch
from .ip_filter import manual_addresses
from .network_mode import MODES
from .postprocess import validate_template
from .organize import LABELS as MEDIA
from .threat_text import TEXT as SECURITY
from . import vpn
from . import telegram_bot
from .rss_dialog import Assistant, WORDS as RSS_WORDS
from .search import validate_search_url
from .theme import icon
from .transfer_view import size_text
from .web import WebConfig, http_url, password_hash
from .web_controls import add_controls, LABELS
from .i18n import language


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"


def heading(text, name="dialogTitle"):
    widget = QLabel(tr(text))
    widget.setObjectName(name)
    return widget


def form_layout():
    form = QFormLayout()
    form.setContentsMargins(0, 4, 0, 6)
    form.setVerticalSpacing(13)
    form.setHorizontalSpacing(16)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
    return form


def buttons(dialog):
    box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
    box.button(QDialogButtonBox.StandardButton.Save).setText(tr('Сохранить'))
    box.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
    box.button(QDialogButtonBox.StandardButton.Cancel).setText(tr('Отмена'))
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    return box


def split_tags(text):
    return tuple(dict.fromkeys(item.strip() for item in text.split(",") if item.strip()))


class Form:
    def __init__(self, parent, layout, fields, values, categories=(), feeds=()):
        self.fields = fields
        self.inputs = {}
        for field in fields:
            kind = field.kind
            value = values[field.key]
            if kind == "bool":
                widget = QCheckBox()
                widget.setChecked(bool(value))
            elif kind == "ratio":
                widget = QDoubleSpinBox()
                widget.setRange(0, 1000)
                widget.setDecimals(2)
                widget.setValue(value)
            elif kind in ("rate", "count", "minutes", "port", "seed_minutes", "quota"):
                widget = QSpinBox()
                widget.setRange(1 if kind in ("port", "minutes") else 0,
                                {"quota": 2_000_000_000, "rate": 2_000_000, "count": 1000, "port": 65535, "minutes": 1440,
                                 "seed_minutes": 5_256_000}[kind])
                if kind == "rate":
                    widget.setSuffix(tr(' КиБ/с'))
                widget.setValue(value)
            elif kind == "time":
                widget = QTimeEdit(QTime.fromString(value, "HH:mm"))
                widget.setDisplayFormat("HH:mm")
            elif kind in ("category", "feed", "encryption", "theme", "language", "priority", "seed_action", "network_mode", "vpn_interface"):
                widget = QComboBox()
                if kind == "encryption":
                    choices = [(tr('Предпочитать шифрование'), 1), (tr('Только зашифрованные соединения'), 0),
                               (tr('Без протокольного шифрования'), 2)]
                elif kind == "category":
                    choices = [(tr('Без категории'), "")] + [(name, name) for name in categories]
                elif kind == "theme":
                    choices = [(tr(label), name) for name, label in THEMES]
                elif kind == "language":
                    choices = [(label, name) for name, label in LANGUAGES]
                elif kind == "priority":
                    choices = [(tr(label), index) for label, index in (("Низкий", -1), ("Обычный", 0), ("Высокий", 1))]
                elif kind == "seed_action":
                    choices = [(tr(label), action) for action, label in SEED_ACTIONS]
                elif kind == "network_mode":
                    choices = [(tr(label), mode) for mode, label in MODES]
                elif kind == "vpn_interface":
                    choices = [(vpn.labels(language())[1], "")]
                    choices.extend((nic.label + " · " + (nic.address or "—"), nic.uid) for nic in vpn.adapters())
                else:
                    choices = [(tr('Все ленты'), "")] + [(url, url) for url in feeds]
                for label, item in choices:
                    widget.addItem(label, item)
                index = widget.findData(value)
                if index < 0:
                    widget.addItem(str(value), value)
                    index = widget.count() - 1
                widget.setCurrentIndex(index)
            else:
                widget = QLineEdit(str(value))
                widget.setMaxLength(4096)
                if kind == "password":
                    widget.setEchoMode(QLineEdit.EchoMode.Password)
                    widget.setMaxLength(1024)
            container = widget
            if kind in ("path", "ip_filter_file", "plugin_file", "python_file"):
                container = QWidget()
                row = QHBoxLayout(container)
                row.setContentsMargins(0, 0, 0, 0)
                row.addWidget(widget, 1)
                browse = QPushButton(tr('Обзор…'))
                if kind == "path":
                    browse.clicked.connect(lambda _, entry=widget: self.pick_directory(parent, entry))
                elif kind == "ip_filter_file":
                    browse.clicked.connect(lambda _, entry=widget: self.pick_ip_filter(parent, entry))
                elif kind == "plugin_file":
                    browse.clicked.connect(lambda _, entry=widget: self.pick_plugin_file(parent, entry))
                else:
                    browse.clicked.connect(lambda _, entry=widget: self.pick_python_file(parent, entry))
                row.addWidget(browse)
            self.inputs[field.key] = widget
            widget.setAccessibleName(tr(field.label))
            layout.addRow(tr(field.label), container)

    @staticmethod
    def pick_directory(parent, entry):
        chosen = QFileDialog.getExistingDirectory(parent, tr('Выберите папку'), entry.text() or str(Path.home()),
                                                  QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontUseNativeDialog)
        if chosen:
            entry.setText(chosen)

    @staticmethod
    def pick_ip_filter(parent, entry):
        chosen, _ = QFileDialog.getOpenFileName(parent, tr("Список IP eMule / PeerGuardian"), entry.text())
        if chosen:
            entry.setText(chosen)

    @staticmethod
    def pick_plugin_file(parent, entry):
        chosen, _ = QFileDialog.getOpenFileName(parent, tr("Python-файл плагина"), entry.text(), "Python (*.py)")
        if chosen:
            entry.setText(chosen)

    @staticmethod
    def pick_python_file(parent, entry):
        chosen, _ = QFileDialog.getOpenFileName(parent, tr("Интерпретатор Python"), entry.text())
        if chosen:
            entry.setText(chosen)

    def values(self):
        result = {}
        for field in self.fields:
            widget = self.inputs[field.key]
            if isinstance(widget, QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                value = widget.value()
            elif isinstance(widget, QTimeEdit):
                value = widget.time().toString("HH:mm")
            elif isinstance(widget, QComboBox):
                value = widget.currentData()
            elif field.kind == "password":
                value = widget.text()
            else:
                value = widget.text().strip()
            result[field.key] = value
        return result


TRANSFER_FIELDS = (Field("category", "Категория", "category"), Field("tags", "Теги через запятую"))


class AddDialog(QDialog):
    space_requested = Signal(object)

    def __init__(self, parent, settings: Settings, sources=(), source_title=None):
        super().__init__(parent)
        self.setWindowTitle(tr('Добавление раздачи · MrTor'))
        self.resize(650, 470)
        self.sources = list(sources)
        self.result_data = None
        self.estimate = None
        self.preview_token = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(25, 22, 25, 22)
        layout.setSpacing(15)
        layout.addWidget(heading(tr('Добавить раздачу') if len(self.sources) <= 1 else tr('Добавить раздачи')))
        form = form_layout()
        self.magnet = QLineEdit()
        if self.sources:
            source = self.sources[0]
            source_name = source_title or (tr("Файл .torrent") if isinstance(source, bytes)
                                            else source if source.startswith("magnet:") else Path(source).name)
            self.magnet.setText(source_name if len(self.sources) == 1 else tr('Выбрано файлов · {0}', len(self.sources)))
            self.magnet.setReadOnly(True)
            form.addRow(tr('Источник'), self.magnet)
        else:
            self.magnet.setPlaceholderText("magnet:?xt=…")
            form.addRow(tr('Magnet-ссылка'), self.magnet)
        fields = (TRANSFER_FIELDS[0], Field("path", tr('Папка сохранения'), "path"), TRANSFER_FIELDS[1],
                  Field("priority", "Приоритет раздачи", "priority"),
                  Field("sequential", "Скачивать по порядку", "bool"),
                  Field("preallocate", "Предварительно выделить место", "bool"),
                  Field("stopped", tr('Добавить на паузе'), "bool"))
        self.form = Form(self, form, fields, {"category": "", "path": "", "tags": "", "stopped": False,
                                             "preallocate": settings.preallocate, "priority": 0, "sequential": False},
                         [item.name for item in settings.categories])
        entry = self.form.inputs["path"]
        category = self.form.inputs["category"]
        update = lambda: entry.setPlaceholderText(settings.category(category.currentData()).path or settings.download_path)
        category.currentIndexChanged.connect(update)
        update()
        layout.addLayout(form)
        self.space_summary = heading("", "muted")
        self.space_warning = heading("", "spaceWarning")
        for label in (self.space_summary, self.space_warning):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            label.hide()
            layout.addWidget(label)
        layout.addStretch()
        box = buttons(self)
        self.add_button = box.button(QDialogButtonBox.StandardButton.Save)
        self.add_button.setText(tr('Добавить'))
        layout.addWidget(box)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(120)
        self.preview_timer.timeout.connect(self._request_space)
        entry.textChanged.connect(self.refresh_space)
        category.currentIndexChanged.connect(self.refresh_space)
        self.magnet.textChanged.connect(self.refresh_space)

    def refresh_space(self, *_):
        self.preview_timer.stop()
        self.preview_token = object()
        self.estimate = None
        self.space_warning.hide()
        self.add_button.setText(tr("Добавить"))
        sources = self.sources or [self.magnet.text().strip()]
        check = bool(self.sources) or sources[0].lower().startswith("magnet:?")
        self.space_summary.setVisible(check)
        if check:
            self.space_summary.setText(tr("Проверка свободного места…"))
            self.add_button.setEnabled(all(isinstance(source, str) and source.lower().startswith("magnet:")
                                           for source in sources))
            self.preview_timer.start()
        else:
            self.add_button.setEnabled(True)

    def _request_space(self):
        values = self.form.values()
        sources = self.sources or [self.magnet.text().strip()]
        self.space_requested.emit((self.preview_token, sources, values["category"], values["path"]))

    def show_space(self, token, report, error):
        if token is not self.preview_token:
            return
        self.estimate = report
        self.add_button.setEnabled(True)
        if report is None:
            self.space_summary.hide()
            self.space_warning.setText(tr("Не удалось оценить свободное место. {0}", translate_message(error)))
            self.space_warning.show()
            return
        summary = tr("Размер файлов: {0}. Дополнительно: {1}. Свободно: {2}.", size_text(report.total),
                     size_text(report.required), size_text(report.free)) if report.total or not report.waiting_for_metadata else ""
        if report.reserved:
            summary += "\n" + tr("Из этого места {0} нужно текущим загрузкам.", size_text(report.reserved))
        if report.waiting_for_metadata:
            pending = tr("Место для magnet-раздач будет проверено после получения метаданных.")
            summary = "\n".join(part for part in (summary, pending) if part)
        self.space_summary.setText(summary)
        self.space_warning.setVisible(report.insufficient)
        if report.insufficient:
            self.space_warning.setText(tr("Недостаточно свободного места. Раздачи будут добавлены на паузе."))
            self.add_button.setText(tr("Добавить на паузе"))

    def accept(self):
        if not self.add_button.isEnabled():
            return
        sources = self.sources or [self.magnet.text().strip()]
        if not self.sources and not sources[0].lower().startswith("magnet:?"):
            QMessageBox.warning(self, tr('Источник раздачи'), tr('Вставьте ссылку, начинающуюся с magnet:?'))
            return
        data = self.form.values()
        if self.estimate is not None and self.estimate.insufficient:
            data["stopped"] = True
        data["tags"] = split_tags(data["tags"])
        data["sources"] = sources
        self.result_data = data
        super().accept()


class LabelsDialog(QDialog):
    def __init__(self, parent, settings, category, tags):
        super().__init__(parent)
        self.setWindowTitle(tr('Категория и теги · MrTor'))
        self.resize(460, 170)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        form = form_layout()
        self.form = Form(self, form, TRANSFER_FIELDS, {"category": category, "tags": ", ".join(tags)},
                         [item.name for item in settings.categories])
        layout.addLayout(form)
        layout.addStretch()
        layout.addWidget(buttons(self))

    def values(self):
        values = self.form.values()
        return values["category"], split_tags(values["tags"])


GENERAL = (Field("download_path", "Папка сохранения по умолчанию", "path"), Field("completed_path", "Папка завершённых", "path"),
           Field("scan_completed", "Проверять загрузки в Microsoft Defender", "bool"),
           Field("preallocate", "Предварительно выделять место для новых раздач", "bool"),
           Field("theme", "Тема оформления", "theme"), Field("language", "Язык интерфейса", "language"),
           Field("tray", "Сворачивать в трей при закрытии", "bool"),
           Field("autostart", "Запускать MrTor при входе в Windows" if sys.platform == "win32"
                 else "Запускать при входе в систему", "bool"))
CONNECTION = (Field("port", "Входящий порт TCP/UDP", "port"), Field("listen_ipv6", "Слушать на IPv6", "bool"),
              Field("peers_ipv6", "Разрешить IPv6-пиров", "bool"), Field("outgoing_utp", "Разрешить исходящий uTP", "bool"),
              Field("dht", "Поиск пиров через DHT", "bool"),
              Field("pex", "Обмен пирами (PEX)", "bool"), Field("upnp", "Проброс порта через UPnP", "bool"),
              Field("natpmp", "Проброс порта через NAT-PMP", "bool"), Field("encryption", "Шифрование BitTorrent", "encryption"))
LIMITS = (Field("daily_mib", "Трафик за сутки, МиБ (0 — без лимита)", "quota"),
          Field("monthly_mib", "Трафик за месяц, МиБ (0 — без лимита)", "quota"),
          Field("downloads", "Активные загрузки", "count"), Field("seeds", "Активные раздачи", "count"),
          Field("down", "Скачивание", "rate"), Field("up", "Отдача", "rate"),
          Field("schedule", "Альтернативные лимиты по расписанию", "bool"), Field("start", "Начало ежедневно", "time"),
          Field("end", "Окончание ежедневно", "time"), Field("alt_down", "Альт. скачивание", "rate"), Field("alt_up", "Альт. отдача", "rate"))
SPEED_FIELDS = (Field("down", "Лимит скачивания", "rate"), Field("up", "Лимит отдачи", "rate"))
SEED_GOAL = (Field("ratio_limit", "Целевой ратио", "ratio"), Field("seed_minutes", "Время раздачи, мин", "seed_minutes"),
             Field("seed_action", "При достижении цели", "seed_action"))
FINISH_FIELDS = (Field("finish_folder", "Шаблон подпапки"), Field("finish_name", "Шаблон имени файла"))
WEB = (Field("web_enabled", "Включить WebUI и API", "bool"), Field("web_host", "IP-адрес прослушивания"),
       Field("web_port", "HTTPS · TCP", "port"), Field("web_allow", "Разрешённые IP и подсети"),
       Field("web_user", "Имя пользователя"), Field("web_password", "Новый пароль", "password"))
RECORDS = {
    "categories": ("Категории", Category, (Field("name", "Название"), Field("path", "Папка загрузок", "path"),
                    Field("completed", "Папка завершённых", "path"), Field("downloads", "Активные загрузки", "count"),
                    Field("seeds", "Активные раздачи", "count"), *SPEED_FIELDS, *SEED_GOAL, *FINISH_FIELDS),
                   "Папки категории имеют приоритет над общими. Нулевой лимит снимает ограничение категории."),
    "tags": ("Лимиты тегов", TagLimit, (Field("name", "Тег"), *SPEED_FIELDS, *SEED_GOAL),
             "Лимит делится между активными раздачами с тегом. Назначить тег можно в карточке раздачи."),
    "watches": ("Папки наблюдения", Watch, (Field("path", "Папка с .torrent", "path"),
                 Field("category", "Категория", "category"), Field("delete_source", "Удалять .torrent после добавления", "bool")),
                "MrTor добавляет .torrent из выбранных папок после окончания копирования файла."),
    "feeds": ("RSS-ленты", Feed, (Field("url", "Адрес HTTP(S)"), Field("minutes", "Интервал в минутах", "minutes"),
               Field("enabled", "Опрос включён", "bool"), Field("name", "Название")),
              "Добавьте ленту и правило, чтобы включить автоматическую загрузку."),
    "rules": ("Правила RSS", Rule, (Field("include", "Включить по regex"), Field("exclude", "Исключить по regex"),
               Field("feed", "Лента", "feed"), Field("category", "Категория", "category"), Field("path", "Папка сохранения", "path"),
               Field("enabled", "Правило включено", "bool"), *FINISH_FIELDS),
              "Применяется первое подходящее правило. Пустой фильтр включения принимает любое название."),
    "search_sources": ("Источники поиска", SearchSource, (Field("name", "Название"), Field("url", "URL Torznab"),
                        Field("api_key", "Ключ API", "password"), Field("enabled", "Источник включён", "bool")),
                       "Укажите адрес API вашего индексатора Torznab. Ключ требуется, если его запрашивает индексатор."),
    "search_plugins": ("Поисковые плагины", SearchPlugin, (Field("name", "Название"),
                         Field("path", "Python-файл плагина", "plugin_file"), Field("enabled", "Источник включён", "bool"),
                         Field("python", "Интерпретатор Python", "python_file")),
                        "Используйте доверенные Python-плагины. Включённый плагин выполняется с правами вашего пользователя."),
}


class RecordDialog(QDialog):
    def __init__(self, parent, section, values, entries, current):
        super().__init__(parent)
        title, _, fields, _ = RECORDS[section]
        self.setWindowTitle(f"{tr(title)} · MrTor")
        self.resize(580, 140 + 40 * len(fields))
        self.section, self.entries, self.current = section, entries[section], current
        self.result_data = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.addWidget(heading(title))
        if section == "rules":
            assistant = QPushButton(RSS_WORDS[language()][0] + "…")
            assistant.clicked.connect(lambda: self.assist(entries))
            layout.addWidget(assistant)
        form = form_layout()
        self.form = Form(self, form, fields, values, [item["name"] for item in entries["categories"]],
                         [item["url"] for item in entries["feeds"]])
        layout.addLayout(form)
        layout.addStretch()
        layout.addWidget(buttons(self))

    def assist(self, entries):
        helper = Assistant(self, entries)
        if helper.exec() != QDialog.DialogCode.Accepted:
            return
        draft = helper.draft
        inputs = self.form.inputs
        inputs["include"].setText(draft.include)
        inputs["exclude"].setText(draft.exclude)
        for field in ("category", "feed"):
            value = getattr(draft, field)
            if value:
                inputs[field].setCurrentIndex(inputs[field].findData(value))

    def accept(self):
        values = self.form.values()
        try:
            key = {"categories": "name", "tags": "name", "watches": "path", "feeds": "url",
                   "search_sources": "name", "search_plugins": "name"}.get(self.section)
            if key:
                if not values[key]:
                    raise ValueError(tr('Заполните основное поле записи'))
                if self.section == "watches":
                    values[key] = str(Path(values[key]).expanduser().resolve())
                if self.section == "feeds" and not is_web(values[key]):
                    raise ValueError(tr('Укажите полный адрес HTTP(S)'))
                if self.section == "tags" and "," in values[key]:
                    raise ValueError(tr('Имя тега не может содержать запятую'))
                if any(index != self.current and item[key].casefold() == values[key].casefold()
                       for index, item in enumerate(self.entries)):
                    raise ValueError(tr('Такая запись уже существует'))
            if self.section == "rules":
                regex.compile(values["include"])
                regex.compile(values["exclude"])
            if self.section == "search_sources":
                validate_search_url(values["url"])
            if self.section == "search_plugins":
                path = Path(values["path"]).expanduser().resolve()
                if path.suffix.casefold() != ".py" or not path.is_file():
                    raise ValueError("Укажите существующий Python-файл плагина")
                values["path"] = str(path)
                if values["python"]:
                    interpreter = Path(values["python"]).expanduser().absolute()
                    if not interpreter.is_file():
                        raise ValueError("Указанный интерпретатор Python недоступен")
                    values["python"] = str(interpreter)
            if self.section in ("categories", "rules"):
                validate_template(values["finish_folder"], directory=True)
                validate_template(values["finish_name"])
        except (OSError, ValueError, regex.error) as exc:
            QMessageBox.warning(self, tr('Проверьте поля'), translate_message(str(exc)))
            return
        self.result_data = values
        super().accept()


class RecordPage(QWidget):
    def __init__(self, section, entries):
        super().__init__()
        self.section, self.entries = section, entries
        self.items = entries[section]
        title, _, fields, hint = RECORDS[section]
        self.fields = fields
        self.columns = tuple(field for field in fields if field.kind != "password")[:4]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 0, 0)
        layout.addWidget(heading(title))
        note = heading(hint, "muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        controls = QHBoxLayout()
        actions = [(tr('Добавить'), lambda: self.edit(-1)), (tr('Изменить'), self.edit_selected),
                   (tr('Удалить'), self.remove)]
        if section == "rules":
            actions += [(tr('Выше'), lambda: self.move(-1)), (tr('Ниже'), lambda: self.move(1))]
        for label, action in actions:
            button = QPushButton(label)
            button.clicked.connect(action)
            controls.addWidget(button)
        controls.addStretch()
        layout.addLayout(controls)
        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([tr(field.label) for field in self.columns])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.cellDoubleClicked.connect(lambda row, _: self.edit(row))
        layout.addWidget(self.table, 1)
        self.refresh()

    def refresh(self, selected=-1):
        self.table.setRowCount(len(self.items))
        for row, item in enumerate(self.items):
            for column, field in enumerate(self.columns):
                value = item[field.key]
                text = (tr('Да') if value else tr('Нет')) if isinstance(value, bool) else str(value or "—")
                self.table.setItem(row, column, QTableWidgetItem(text))
        if 0 <= selected < len(self.items):
            self.table.selectRow(selected)

    def edit_selected(self):
        if self.table.currentRow() >= 0:
            self.edit(self.table.currentRow())

    def edit(self, index):
        defaults = {field.key: False if field.kind == "bool" else "" for field in self.fields}
        if self.section == "categories":
            defaults.update(down=0, up=0, downloads=0, seeds=0)
        elif self.section == "tags":
            defaults.update(down=0, up=0)
        elif self.section == "feeds":
            defaults.update(minutes=30, enabled=True)
        elif self.section in ("rules", "search_sources"):
            defaults["enabled"] = True
        if self.section in ("categories", "tags"):
            defaults.update(ratio_limit=0.0, seed_minutes=0, seed_action="pause")
        dialog = RecordDialog(self, self.section, self.items[index] if index >= 0 else defaults, self.entries, index)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if index < 0:
            self.items.append(dialog.result_data)
            index = len(self.items) - 1
        else:
            old = self.items[index]
            self.items[index] = dialog.result_data
            for related, field, source_key in {"categories": [("watches", "category", "name"), ("rules", "category", "name")],
                                               "feeds": [("rules", "feed", "url")]}.get(self.section, []):
                for record in self.entries[related]:
                    if record[field] == old[source_key]:
                        record[field] = dialog.result_data[source_key]
        self.refresh(index)

    def remove(self):
        index = self.table.currentRow()
        if index >= 0:
            del self.items[index]
            self.refresh(min(index, len(self.items) - 1))

    def move(self, offset):
        index = self.table.currentRow()
        target = index + offset
        if index >= 0 and 0 <= target < len(self.items):
            self.items[index], self.items[target] = self.items[target], self.items[index]
            self.refresh(target)


class SettingsDialog(QDialog):
    register_protocols = Signal()

    def __init__(self, parent, settings: Settings, section="general", *, portable_downloads: Path | None = None,
                 startup_note=""):
        super().__init__(parent)
        self.setWindowTitle(tr('Настройки · MrTor'))
        self.resize(980, 670)
        self.entries = settings.pack()
        self.entries["web_password"] = ""
        self.entries.update(bot_token="", bot_clear=False)
        self.original_user = settings.web_user
        self.original_otp = settings.web_otp_secret
        self.original_token = settings.web_token_digest
        self.result_data = None
        self.forms = []
        self.keys = []
        self.pages = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(14)
        columns = QHBoxLayout()
        columns.setSpacing(16)
        navigation = QVBoxLayout()
        self.section_filter = QLineEdit()
        self.section_filter.setPlaceholderText(tr("Искать") + "…")
        self.section_filter.setAccessibleName(tr("Искать") + " · " + tr("Настройки"))
        self.section_filter.setClearButtonEnabled(True)
        navigation.addWidget(self.section_filter)
        self.tree = QTreeWidget()
        self.tree.setObjectName("settingsNav")
        self.tree.setAccessibleName(tr("Настройки"))
        self.tree.setHeaderHidden(True)
        self.tree.setFixedWidth(230)
        self.tree.setIndentation(12)
        self.tree.setWordWrap(True)
        self.tree.setRootIsDecorated(False)
        self.stack = QStackedWidget()
        navigation.addWidget(self.tree, 1)
        columns.addLayout(navigation)
        columns.addWidget(self.stack, 1)
        layout.addLayout(columns, 1)
        layout.addWidget(buttons(self))
        self._form("general", tr('Общие'), GENERAL + (Field("media_sort", MEDIA[language()][5], "bool"),
                   Field("inspect_completed", SECURITY[language()][13], "bool")),
                   tr('Новые раздачи сохраняются в папку по умолчанию, если другой путь не указан при добавлении или в категории.'),
                   portable_downloads=portable_downloads, startup_note=startup_note)
        self._form("connection", tr('Соединение'), CONNECTION, tr('Изменение порта может занять несколько секунд.'))
        self._form("limits", tr('Очередь и скорость'), LIMITS, tr('Квота учитывает скачивание и отдачу. При достижении лимита очередь ждёт начала новых суток или месяца. Ноль снимает лимит.'))
        web_panel = self._form("web", tr("WebUI и API"), WEB, LABELS[language()][0])
        from .password_link import password_link
        web_panel.layout().itemAt(2).layout().addRow(password_link())
        add_controls(self, web_panel, settings)
        web_form = self.forms[-1]
        if settings.web_password_hash:
            web_form.inputs["web_password"].setPlaceholderText(tr("Оставьте пустым, чтобы сохранить пароль"))
        if settings.web_enabled:
            open_web = QPushButton(tr("Открыть WebUI"))
            open_web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(http_url(settings.web_host, settings.web_port, True))))
            web_panel.layout().insertWidget(web_panel.layout().count() - 1, open_web)
        self._form("seed_goal", tr("Цели раздачи"), SEED_GOAL,
                   tr("Ноль отключает цель. Достаточно ратио или времени. Дополнительные цели задаются в категории и тегах."))
        self._form("ip_filter", tr("IP-фильтр"),
                   (Field("ip_filter_path", "Список IP eMule / PeerGuardian", "ip_filter_file"),
                    Field("blocked_peers", "Ручной список IP")),
                   tr("Укажите отдельные IPv4 или IPv6 через запятую. Удалите адрес из поля, чтобы снять ручной бан."))
        self._form("network_mode", tr("Сетевые профили"),
                   (Field("network_mode", "Сетевой режим", "network_mode"),
                    Field("metered_pause", "Пауза на лимитированной сети", "bool"),
                    Field("metered_down", "Модем · скачивание", "rate"), Field("metered_up", "Модем · отдача", "rate"),
                    Field("vpn_pause", "Пауза при VPN", "bool"),
                    Field("vpn_down", "VPN · скачивание", "rate"), Field("vpn_up", "VPN · отдача", "rate")),
                   tr("Дом использует обычные лимиты, Ночь — альтернативные. Автоматический режим учитывает тип подключения и расписание."))
        from . import schedule_dialog
        w = schedule_dialog.words()
        fields = [Field("week_enabled", w[1], "bool")]
        for prefix, enabled, title, names in (("game", "games_enabled", w[2], w[4]),
                                               ("call", "calls_enabled", w[3], w[5])):
            fields.extend((Field(enabled, title, "bool"), Field(prefix + "_processes", names),
                           Field(prefix + "_down", title + " · " + tr("Скачивание"), "rate"),
                           Field(prefix + "_up", title + " · " + tr("Отдача"), "rate")))
        panel = self._form("smart", w[0], fields, w[6])
        panel.layout().itemAt(2).layout().insertRow(1, schedule_dialog.WeeklyEditor(self.entries["week_slots"]))
        words = vpn.labels(language())
        self._form("vpn", words[0], (Field("vpn_interface", words[0], "vpn_interface"),), words[6])
        bot = telegram_bot.WORDS[language()]
        self._form("telegram", "Telegram", (
            Field("bot_enabled", bot[0], "bool"), Field("bot_token", bot[1], "password"),
            Field("bot_ids", bot[2]), Field("bot_alerts", bot[3], "bool"),
            Field("bot_down", bot[15], "rate"), Field("bot_up", bot[16], "rate"),
            Field("bot_clear", bot[4], "bool")), bot[5] + " " + bot[21] + ".")
        if settings.bot_secret:
            self.forms[-1].inputs["bot_token"].setPlaceholderText("••••••••")
        from .subtitle_text import words as subtitle_words
        sub = subtitle_words(language())
        self.entries.update(subtitle_key="", subtitle_user="", subtitle_password="", subtitle_clear=False)
        if not settings.subtitle_languages:
            self.entries["subtitle_languages"] = ",".join(dict.fromkeys([language().lower(), "en"]))
        self._form("subtitles", sub[0], (
            Field("subtitle_enabled", sub[1], "bool"), Field("subtitle_languages", sub[2]),
            Field("subtitle_key", "OpenSubtitles API Key", "password"),
            Field("subtitle_user", "Имя пользователя"), Field("subtitle_password", "Новый пароль", "password"),
            Field("subtitle_clear", sub[3], "bool")), sub[4])
        if settings.subtitle_secret:
            self.forms[-1].inputs["subtitle_key"].setPlaceholderText("••••••••")
        automation = QTreeWidgetItem(self.tree, [tr('Автоматизация')])
        automation.setFlags(automation.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        for key, (name, _, _, _) in RECORDS.items():
            page = RecordPage(key, self.entries)
            self.pages.append(page)
            self._add_page(key, name, page, automation if key in (
                "watches", "feeds", "rules", "search_sources", "search_plugins") else self.tree)
        self.tree.expandAll()
        self.tree.setItemsExpandable(False)
        self.empty_results = heading(tr("Ничего не найдено"), "muted")
        self.empty_results.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack.addWidget(self.empty_results)
        self.section_filter.textChanged.connect(self._filter_sections)
        self.section_filter.returnPressed.connect(self.tree.setFocus)
        for action in self.findChildren(QPushButton):
            action.setAutoDefault(False)
        self.tree.currentItemChanged.connect(self._show_page)
        self.tree.setCurrentItem(next(item for key, item in self.keys if key == section))

    def _filter_sections(self, query):
        query = query.strip().casefold()
        visible = []
        for _, item in self.keys:
            page = self.stack.widget(item.data(0, Qt.ItemDataRole.UserRole))
            terms = [item.text(0), item.parent().text(0) if item.parent() else ""]
            if isinstance(page, QScrollArea):
                for kind in (QLabel, QCheckBox, QPushButton):
                    terms.extend(widget.text() for widget in page.widget().findChildren(kind))
            match = any(query in term.casefold() for term in terms)
            item.setHidden(not match)
            if match:
                visible.append(item)
        for i in range(self.tree.topLevelItemCount()):
            group = self.tree.topLevelItem(i)
            if group.childCount():
                group.setHidden(all(group.child(j).isHidden() for j in range(group.childCount())))
        if not visible:
            self.stack.setCurrentWidget(self.empty_results)
        else:
            if self.tree.currentItem() not in visible:
                self.tree.setCurrentItem(visible[0])
            self._show_page(self.tree.currentItem())

    def _show_page(self, item):
        if item is not None and item.data(0, Qt.ItemDataRole.UserRole) is not None:
            self.stack.setCurrentIndex(item.data(0, Qt.ItemDataRole.UserRole))
            if isinstance(self.stack.currentWidget(), RecordPage):
                page = self.stack.currentWidget()
                page.refresh(page.table.currentRow())

    def _add_page(self, key, title, page, parent):
        item = QTreeWidgetItem(parent, [tr(title)])
        item.setData(0, Qt.ItemDataRole.UserRole, self.stack.addWidget(page))
        self.keys.append((key, item))

    def _form(self, key, title, fields, hint, *, portable_downloads=None, startup_note=""):
        panel = QFrame()
        panel.setObjectName("settingsPage")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)
        layout.addWidget(heading(title))
        note = heading(hint, "muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        if key == "telegram":
            invite = QLabel(f'{telegram_bot.INVITE[language()]} '
                            f'<a href="{telegram_bot.CHANNEL_URL}">@MrTor_channel</a>')
            invite.setWordWrap(True)
            invite.setOpenExternalLinks(True)
            layout.addWidget(invite)
        form = form_layout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        fields_form = Form(self, form, fields, self.entries)
        self.forms.append(fields_form)
        if portable_downloads is not None:
            use_portable = QPushButton(tr('Использовать Downloads рядом с MrTor.exe'))
            use_portable.setToolTip(str(portable_downloads))
            use_portable.clicked.connect(lambda: fields_form.inputs["download_path"].setText(str(portable_downloads)))
            form.insertRow(1, "", use_portable)
        if startup_note:
            note = heading(startup_note, "muted")
            note.setWordWrap(True)
            form.addRow(note)
        if key == "general" and sys.platform == "win32":
            register = QPushButton(tr("Зарегистрировать magnet: и mrtor://"))
            register.clicked.connect(self.register_protocols.emit)
            form.addRow(tr("Обработчик ссылок Windows"), register)
        layout.addLayout(form)
        layout.addStretch()
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        self._add_page(key, title, scroll, self.tree)
        return panel

    def accept(self):
        for form in self.forms:
            self.entries.update(form.values())
        if not self.entries["download_path"]:
            QMessageBox.warning(self, tr('Папка сохранения'), tr('Выберите папку сохранения по умолчанию'))
            return
        from . import subtitles, subtitle_text
        try:
            subtitles.configure(self.entries)
        except (ValueError, AttributeError, OSError, TypeError):
            sub = subtitle_text.words(language())
            QMessageBox.warning(self, sub[0], sub[5])
            return
        try:
            configured = self.entries.copy()
            telegram_bot.configure(configured)
            self.entries = configured
        except (ValueError, AttributeError, OSError):
            QMessageBox.warning(self, "Telegram", telegram_bot.WORDS[language()][6])
            return
        password = self.entries.pop("web_password")
        try:
            manual_addresses(self.entries["blocked_peers"])
        except ValueError as exc:
            QMessageBox.warning(self, tr("IP-фильтр"), translate_message(str(exc)))
            return
        if password:
            self.entries["web_password_hash"] = password_hash(password)
        if (password or self.entries["web_user"] != self.original_user or
                self.entries["web_otp_secret"] != self.original_otp) and self.entries["web_token_digest"] == self.original_token:
            self.entries["web_token_digest"], self.entries["web_token_expires"] = "", 0
        if self.entries["web_enabled"]:
            try:
                WebConfig.load(Settings.unpack(self.entries))
            except ValueError as exc:
                QMessageBox.warning(self, tr("WebUI и API"), translate_message(str(exc)))
                return
        self.result_data = self.entries
        super().accept()


class MigrationDialog(QDialog):
    def __init__(self, parent, client):
        super().__init__(parent)
        self.setWindowTitle(tr("Импорт из {0}", client))
        self.resize(625, 260)
        layout = QVBoxLayout(self)
        hint = heading(tr("Закройте исходный клиент. Выберите папку профиля или резервной копии. "
                          "Новую папку данных укажите только при переносе всех выбранных раздач в один каталог."), "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        form = form_layout()
        self.form = Form(self, form, (Field("profile", "Папка исходного профиля", "path"),
                                      Field("override", "Новая папка данных", "path")),
                         {"profile": "", "override": ""})
        layout.addLayout(form)
        layout.addWidget(buttons(self))
        self.result_data = None

    def accept(self):
        values = self.form.values()
        source = Path(values["profile"]).expanduser()
        override = Path(values["override"]).expanduser() if values["override"] else None
        if not values["profile"] or not source.is_dir() or override is not None and not override.is_dir():
            QMessageBox.warning(self, self.windowTitle(), tr("Выберите существующие папки"))
            return
        self.result_data = source.resolve(), override.resolve() if override is not None else None
        super().accept()


class AboutDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("О проекте · MrTor"))
        self.resize(520, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 20)
        layout.setSpacing(12)
        brand = QHBoxLayout()
        symbol = QLabel()
        symbol.setPixmap(icon("brand", size=44).pixmap(QSize(44, 44)))
        brand.addWidget(symbol)
        brand.addWidget(heading("MrTor"))
        brand.addStretch()
        layout.addLayout(brand)
        layout.addWidget(heading(tr("Версия {0}", __version__), "muted"))
        description = heading("MrTor распространяется под лицензией MIT. Программу можно использовать, изменять и "
                              "распространять с сохранением уведомления об авторских правах и текста лицензии.", "status")
        description.setWordWrap(True)
        layout.addWidget(description)
        licenses = heading("Лицензии сторонних компонентов находятся в папке Licenses сборки.", "muted")
        licenses.setWordWrap(True)
        layout.addWidget(licenses)
        contact = QLabel(f'{tr("Контакт")} · <a href="https://t.me/MrTor_channel">t.me/MrTor_channel</a>')
        contact.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        contact.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        layout.addWidget(contact)
        layout.addStretch()
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        box.button(QDialogButtonBox.StandardButton.Close).setText(tr("Закрыть"))
        box.rejected.connect(self.reject)
        layout.addWidget(box)
