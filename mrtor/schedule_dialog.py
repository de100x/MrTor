from dataclasses import asdict

from PySide6.QtCore import QLocale, QTime
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QListWidget, QPushButton, QSpinBox, QTimeEdit, QVBoxLayout, QWidget)

from .config import WeekSlot
from .i18n import language, tr

TEXT = {
    "ru": "Умное расписание|Профили по дням недели|Игра|Звонок|Процессы игр|Приложения для звонков|Укажите имена .exe через запятую. В Windows учитываются игра в активном окне и использование микрофона. Одинаковое время означает весь день. 0 — без ограничения.",
    "en": "Smart schedule|Weekly profiles|Game|Call|Game processes|Calling apps|Separate .exe names with commas. Windows detects foreground games and microphone use. Equal times cover the whole day. 0 means unlimited.",
    "de": "Intelligenter Zeitplan|Wochenprofile|Spiel|Anruf|Spielprozesse|Anruf-Apps|EXE-Namen durch Kommas trennen. Windows erkennt Spiele im Vordergrund und Mikrofonnutzung. Gleiche Zeiten gelten ganztägig. 0 bedeutet unbegrenzt.",
    "es": "Horario inteligente|Perfiles semanales|Juego|Llamada|Procesos de juegos|Apps de llamadas|Separa los nombres .exe con comas. Windows detecta juegos en primer plano y el uso del micrófono. Horas iguales indican todo el día. 0 indica sin límite.",
    "fr": "Planification intelligente|Profils hebdomadaires|Jeu|Appel|Processus de jeu|Applications d’appel|Séparez les noms .exe par des virgules. Windows détecte les jeux au premier plan et l’utilisation du micro. Des heures identiques couvrent la journée entière. 0 signifie illimité.",
    "it": "Pianificazione intelligente|Profili settimanali|Gioco|Chiamata|Processi di gioco|App per chiamate|Separa i nomi .exe con virgole. Windows rileva i giochi in primo piano e l’uso del microfono. Orari uguali indicano l’intera giornata. 0 indica nessun limite.",
    "pl": "Inteligentny harmonogram|Profile tygodniowe|Gra|Rozmowa|Procesy gier|Aplikacje do rozmów|Oddziel nazwy .exe przecinkami. Windows wykrywa gry na pierwszym planie i użycie mikrofonu. Identyczne godziny oznaczają cały dzień. 0 oznacza brak limitu.",
    "pt-BR": "Agendamento inteligente|Perfis semanais|Jogo|Chamada|Processos de jogos|Apps de chamadas|Separe os nomes .exe por vírgulas. O Windows detecta jogos em primeiro plano e uso do microfone. Horários iguais cobrem o dia inteiro. 0 indica ausência de limite.",
    "tr": "Akıllı zamanlama|Haftalık profiller|Oyun|Arama|Oyun işlemleri|Arama uygulamaları|.exe adlarını virgülle ayırın. Windows ön plandaki oyunları ve mikrofon kullanımını algılar. Aynı saatler tüm günü kapsar. 0 sınırsız demektir.",
}


def words():
    return TEXT[language()].split("|")


def caption(mode):
    index = {"weekly": 1, "game": 2, "call": 3}.get(mode)
    return words()[index] if index else None


class WeeklyEditor(QWidget):
    def __init__(self, rows):
        super().__init__()
        self.rows = rows
        locale = QLocale(language().replace("-", "_"))
        self.days = [locale.dayName(i, QLocale.FormatType.ShortFormat) for i in range(1, 8)]
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.listing = QListWidget()
        self.listing.setAccessibleName(words()[1])
        self.listing.setMinimumHeight(98)
        self.listing.itemDoubleClicked.connect(lambda: self.edit(self.listing.currentRow()))
        layout.addWidget(self.listing)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        for label, action in (("Добавить", lambda: self.edit(-1)),
                              ("Изменить", lambda: self.edit(self.listing.currentRow()) if self.listing.currentRow() >= 0 else None),
                              ("Удалить", self.remove)):
            button = QPushButton(tr(label))
            button.clicked.connect(action)
            buttons.addWidget(button)
        self.refresh(0)

    def refresh(self, index):
        self.listing.clear()
        for row in self.rows:
            days = " ".join(day for i, day in enumerate(self.days) if row["days"] & (1 << i))
            rates = tr("Пауза") if row["pause"] else f"↓ {row['down'] or '∞'}  ↑ {row['up'] or '∞'}" + tr(" КиБ/с")
            self.listing.addItem(f"{days}   {row['start']}–{row['end']}   {rates}")
        self.listing.setCurrentRow(min(index, len(self.rows) - 1))

    def remove(self):
        index = self.listing.currentRow()
        if index >= 0:
            self.rows.pop(index)
            self.refresh(index)

    def edit(self, index):
        row = dict(self.rows[index]) if index >= 0 else asdict(WeekSlot())
        dialog = QDialog(self)
        dialog.setWindowTitle(words()[1])
        form = QFormLayout(dialog)
        days = QHBoxLayout()
        form.addRow(days)
        checks = []
        for i, day in enumerate(self.days):
            check = QCheckBox(day)
            check.setChecked(bool(row["days"] & (1 << i)))
            checks.append(check)
            days.addWidget(check)
        times = QHBoxLayout()
        form.addRow(times)
        clocks = []
        for key in ("start", "end"):
            clock = QTimeEdit(QTime.fromString(row[key], "HH:mm"))
            clock.setDisplayFormat("HH:mm")
            times.addWidget(clock)
            clocks.append(clock)
        pause = QCheckBox(tr("Пауза"))
        form.addRow(pause)
        rates = []
        for key, label in (("down", "Скачивание"), ("up", "Отдача")):
            spin = QSpinBox()
            spin.setRange(0, 2000000)
            spin.setSuffix(tr(" КиБ/с"))
            spin.setValue(row[key])
            form.addRow(tr(label), spin)
            pause.toggled.connect(spin.setDisabled)
            rates.append(spin)
        pause.setChecked(row["pause"])
        standard = QDialogButtonBox.StandardButton
        buttons = QDialogButtonBox(standard.Ok | standard.Cancel)
        buttons.button(standard.Cancel).setText(tr("Отмена"))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        for check in checks:
            check.toggled.connect(lambda: buttons.button(standard.Ok).setEnabled(any(c.isChecked() for c in checks)))
        if dialog.exec():
            row.update(days=sum(1 << i for i, c in enumerate(checks) if c.isChecked()),
                       start=clocks[0].time().toString("HH:mm"), end=clocks[1].time().toString("HH:mm"), pause=pause.isChecked(),
                       down=rates[0].value(), up=rates[1].value())
            if index < 0:
                index = len(self.rows)
                self.rows.append(row)
            else:
                self.rows[index] = row
            self.refresh(index)
        dialog.deleteLater()
