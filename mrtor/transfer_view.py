from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from .i18n import language, tr, translate_message
from .theme import tone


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
    return number.replace(".", ",") if language() == "ru" else number, units[index]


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
        if role == Qt.ItemDataRole.ToolTipRole:
            if column == 0 and row.source_change:
                count, size, new_count, new_size = row.source_change
                return row.name + "\n" + tr("Состав раздачи изменился") + "\n" + tr(
                    "Файлов {0} → {1} · байт {2} → {3}", count, new_count, size, new_size)
            if column == 6:
                return tr('Подключено пиров · {0}\nИз них сидов · {1}', row.peers, row.seeds)
            return translate_message(row.error) if column == 1 and row.error else row.name if column == 0 else None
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
        painter.fillRect(rect, QColor(tone("select" if selected else "panel")))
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
            badge = QRectF(interior.left(), interior.center().y() - 11, min(interior.width(), fm.horizontalAdvance(text) + 16), 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(tone(background)))
            painter.drawRoundedRect(badge, 6, 6)
            painter.setPen(QColor(tone(foreground)))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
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
                painter.setBrush(QColor(tone("accent")))
                painter.drawRoundedRect(track, 2.5, 2.5)
        painter.restore()
