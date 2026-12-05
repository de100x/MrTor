from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QVBoxLayout, QWidget

from .dialogs import heading
from .i18n import language, tr
from .theme import tone
from .transfer_view import size_text, speed_text


class DailyChart(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(235)
        self.setAccessibleName(tr("Средняя скорость по дням"))
        self.days = {}

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(96, 17, -18, -27)
        today = date.today()
        start = today - timedelta(days=29)
        peak = max((max(item["downloadRate"], item["uploadRate"]) for item in self.days.values()), default=0)
        maximum = max(1, peak)
        painter.setPen(QColor(tone("muted")))
        if not self.days:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, tr("Дневная статистика появится после записи трафика"))
            return
        for fraction in (0, .5, 1):
            y = rect.bottom() - rect.height() * fraction
            painter.setPen(QColor(tone("line")))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            painter.setPen(QColor(tone("muted")))
            label = speed_text(round(peak * fraction)) if peak * fraction >= 1 else tr("0 Б/с")
            painter.drawText(QRectF(0, y - 9, rect.left() - 9, 18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
        for day in (0, 7, 14, 21, 29):
            x = rect.left() + rect.width() * day / 29
            stamp = (start + timedelta(days=day)).strftime("%m/%d" if language() == "en" else "%d.%m")
            painter.drawText(QRectF(x - 24, rect.bottom() + 6, 48, 20), Qt.AlignmentFlag.AlignCenter, stamp)
        for field, color in (("downloadRate", "sky"), ("uploadRate", "accent")):
            painter.setPen(QPen(QColor(tone(color)), 2))
            previous = None
            for day in range(30):
                item = self.days.get((start + timedelta(days=day)).isoformat())
                if item is None:
                    previous = None
                    continue
                point = QPointF(rect.left() + rect.width() * day / 29,
                                rect.bottom() - rect.height() * item[field] / maximum)
                if previous is not None:
                    painter.drawLine(previous, point)
                painter.drawEllipse(point, 2.3, 2.3)
                previous = point


class StatisticsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Статистика · MrTor"))
        self.resize(740, 470)
        main = QVBoxLayout(self)
        main.setContentsMargins(22, 18, 22, 18)
        summary = QHBoxLayout()
        self.labels = {}
        for key, title in (("current-stats", "За сессию"), ("cumulative-stats", "За всё время")):
            column = QVBoxLayout()
            column.addWidget(heading(title))
            form = QFormLayout()
            for field, label in (("downloadedBytes", "Скачано"), ("uploadedBytes", "Отдано"), ("ratio", "Ратио")):
                value = self.labels[key, field] = heading("—", "muted")
                form.addRow(tr(label), value)
            column.addLayout(form)
            summary.addLayout(column, 1)
        main.addLayout(summary)
        main.addWidget(heading("Средняя скорость по дням"))
        legend = heading("↓ " + tr("Скачивание") + "     ↑ " + tr("Отдача") + "    ·    " + tr("Последние 30 дней"), "muted")
        main.addWidget(legend)
        self.chart = DailyChart()
        main.addWidget(self.chart, 1)
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        box.button(QDialogButtonBox.StandardButton.Close).setText(tr("Закрыть"))
        box.rejected.connect(self.reject)
        main.addWidget(box)

    def update_data(self, report):
        for (key, field), label in self.labels.items():
            value = report[key][field]
            if field == "ratio":
                label.setText((f"{value:.2f}".replace(".", ",") if language() == "ru" else f"{value:.2f}")
                              if value is not None else "—")
            else:
                label.setText(size_text(value))
        self.chart.days = {item["date"]: item for item in report["days"]}
        self.chart.update()
