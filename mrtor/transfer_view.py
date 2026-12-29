from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from .i18n import language, tr, translate_message
from .theme import tone
from .threat_text import TEXT as SECURITY, describe


COLUMNS = ("Название", "Статус", "Прогресс", "Размер", "Скачивание", "Отдача", "Пиры", "Осталось")
STATES = {
    "metadata": ("Метаданные", "blue", "blue_bg"),
    "checking": ("Проверка", "violet", "violet_bg"),
    "queued": ("В очереди", "muted", "header"),
    "downloading": ("Скачивание", "sky", "sky_bg"),
    "moving": ("Перенос", "violet", "violet_bg"),
    "seeding": ("Раздача", "green", "green_bg"),
    "stopped": ("На паузе", "amber", "amber_bg"),
    "error": ("Ошибка", "red", "red_bg"),
}
DOWNLOAD = frozenset(("downloading", "metadata", "checking"))


def quantity(value):
    units = (tr('Б'), tr('КиБ'), tr('МиБ'), tr('ГиБ'), tr('ТиБ'))
    value = max(0, value)
    index = 0
    while value >= 1024 and index < len(units) - 1:
        value /= 1024
        index += 1
    number = f"{value:.1f}" if index else str(int(value))
    return number.replace(".", ",") if language() != "en" else number, units[index]


def size_text(value):
    number, unit = quantity(value)
    return f"{number} {unit}"


def speed_text(value):
    return tr('{0}/с', size_text(value)) if value else "—"


class TransferModel(QAbstractTableModel):
    RowRole = Qt.ItemDataRole.UserRole + 1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def set_rows(self, rows):
        if [row.key for row in self.rows] != [row.key for row in rows]:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()
        elif rows != self.rows:
            self.rows = rows
            if rows:
                self.dataChanged.emit(self.index(0, 0), self.index(len(rows) - 1, len(COLUMNS) - 1))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return tr(COLUMNS[section])
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        row = self.rows[index.row()]
        column = index.column()
        if role == self.RowRole:
            return row
        if role == Qt.ItemDataRole.TextAlignmentRole and column >= 3:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.ToolTipRole:
            if column == 0 and (row.scanning or row.findings):
                from html import escape
                report = describe(row.findings, language())
                lines = [row.name, SECURITY[language()][1] if row.scanning else "", report]
                if row.source_change:
                    lines.append(tr("Состав раздачи изменился"))
                return "<pre>" + escape("\n".join(filter(None, lines))[:1600]) + "</pre>"
            if column == 0 and row.source_change:
                count, size, new_count, new_size = row.source_change
                return row.name + "\n" + tr("Состав раздачи изменился") + "\n" + tr(
                    "Файлов {0} → {1} · байт {2} → {3}", count, new_count, size, new_size)
            if column == 6:
                return tr('Подключено пиров · {0}\nИз них сидов · {1}', row.peers, row.seeds)
            return translate_message(row.error) if column == 1 and row.error else self.data(index)
        if role == Qt.ItemDataRole.DisplayRole:
            return (row.name, tr("Суперсид" if row.state == "seeding" and row.super_seeding else STATES[row.state][0]),
                    f"{row.progress:.0%}",
                    size_text(row.size) if row.size else "—", speed_text(row.down), speed_text(row.up),
                    f"{row.peers}" if row.peers else "—",
                    f"{row.eta//3600:02}:{row.eta//60%60:02}:{row.eta%60:02}" if row.eta else "—")[column]
        return None


class TransferDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        column = index.column()
        if column not in (0, 1, 2):
            super().paint(painter, option, index)
            return
        row = index.data(TransferModel.RowRole)
        rect = option.rect
        painter.save()
        painter.setClipRect(rect)
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        base = "alternate" if index.row() % 2 else "panel"
        painter.fillRect(rect, QColor(tone("select" if selected else "hover" if hovered else base)))
        if column == 0 and selected:
            painter.fillRect(rect.left(), rect.top(), 3, rect.height(), QColor(tone("accent")))
        painter.setPen(QColor(tone("line")))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        interior = QRectF(rect.adjusted(10, 0, -9, 0))
        fm = option.fontMetrics
        if column == 0:
            if row.source_change and not selected:
                painter.fillRect(rect.adjusted(0, 0, 0, -1), QColor(tone("amber_bg")))
            if row.source_change:
                painter.fillRect(rect.adjusted(0, 0, 4 - rect.width(), -1), QColor(tone("amber")))
            painter.setPen(QColor(tone("amber" if row.source_change else "text")))
            label = fm.elidedText(row.name, Qt.TextElideMode.ElideRight, int(interior.width()))
            secondary = " · ".join(part for part in (row.category, ", ".join(row.tags)) if part)
            level = max((item[0] for item in row.findings), default=0)
            if row.scanning or row.findings:
                marker = "◷" if row.scanning else ("✓", "⚠", "?", "⚠")[level]
                color = "red" if level == 3 else "amber" if level else "accent"
                painter.setPen(QColor(tone(color)))
                painter.drawText(interior, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, marker)
                interior.adjust(22, 0, 0, 0)
                label = fm.elidedText(row.name, Qt.TextElideMode.ElideRight, max(0, int(interior.width())))
                painter.setPen(QColor(tone("text")))
                if row.scanning or level:
                    status = SECURITY[language()][1 if row.scanning else (4, 14, 2, 3)[level]]
                    secondary = status + (" · " + secondary if secondary else "")
            if row.source_change:
                secondary = tr("Неактуальна") + (" · " + secondary if secondary else "")
            if secondary:
                painter.drawText(interior.adjusted(0, 4, 0, -20), Qt.AlignmentFlag.AlignVCenter, label)
                painter.setPen(QColor(tone("amber" if row.source_change else "muted")))
                painter.drawText(interior.adjusted(0, 24, 0, -3), Qt.AlignmentFlag.AlignVCenter,
                                 fm.elidedText(secondary, Qt.TextElideMode.ElideRight, int(interior.width())))
            else:
                painter.drawText(interior, Qt.AlignmentFlag.AlignVCenter, label)
        elif column == 1:
            text, foreground, background = STATES[row.state]
            if row.state == "seeding" and row.super_seeding:
                text = "Суперсид"
            text = tr(text)
            badge = QRectF(interior.left(), interior.center().y() - 12, min(interior.width(), fm.horizontalAdvance(text) + 20), 24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tone(background)))
            painter.drawRoundedRect(badge, 12, 12)
            painter.setPen(QColor(tone(foreground)))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter,
                             fm.elidedText(text, Qt.TextElideMode.ElideRight, int(badge.width()) - 10))
        else:
            text = index.data()
            painter.setPen(QColor(tone("text")))
            painter.drawText(interior.adjusted(0, 0, 0, -11), Qt.AlignmentFlag.AlignVCenter, text)
            track = QRectF(interior.left(), interior.center().y() + 7, interior.width(), 5)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tone("track_active" if selected else "track")))
            painter.drawRoundedRect(track, 2.5, 2.5)
            if row.progress > 0:
                track.setWidth(min(1, row.progress) * track.width())
                painter.setBrush(QColor(tone(STATES[row.state][1])))
                painter.drawRoundedRect(track, 2.5, 2.5)
        painter.restore()
