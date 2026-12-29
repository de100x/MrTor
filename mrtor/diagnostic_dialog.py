from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QVBoxLayout)

from .diagnostic_text import TEXT
from .diagnostics import wan_status
from .i18n import language, tr
from .transfer_view import size_text


def report(data, wan="", redact=False):
    w = TEXT[language()]
    yes = lambda flag: tr("Да") if flag else tr("Нет")
    port, sockets = data["port"], data["sockets"]
    lines = [tr("Порт в настройках · {0}", data["configured"]),
             tr("Локальный порт {0} открыт · {1}", port, yes(data["listening"]))]
    advice = []
    if data["blocked"]:
        advice.append(w["blocked"])
    elif not data["listening"] or (sockets is not None and not sockets):
        advice.append(w["port"])
    elif port != data["configured"]:
        advice.append(w["fallback"])
    for version in (4, 6):
        protocols = " / ".join(sorted(proto for v, proto in sockets or () if v == version))
        lines.append(f"IPv{version}   ·   " + (protocols or (tr("Нет") if sockets is not None else "?")))
    lines.append(tr("Запрошено прослушивание IPv6 · {0}", yes(data["ipv6"])) + "   ·   " +
                 tr("Разрешить IPv6-пиров") + "   " + yes(data["peers6"]))
    if data["error"] and not redact:
        lines.append(tr("Последняя ошибка порта") + " · " + data["error"])
    lines.append("")
    mapped = False
    for method, enabled in data["enabled"].items():
        events = []
        if enabled:
            for (name, _), (proto, external, error) in data["mappings"].items():
                if method != name:
                    continue
                if error is not None:
                    events.append(tr("Ошибка") + f" {error}")
                else:
                    events.append(f"{proto} → {external}")
                    mapped |= external > 0 and proto == "TCP"
        lines.append(method + "   ·   " + (", ".join(sorted(set(events))) or
                                            (tr("Ожидание") if enabled else tr("Нет"))))
    if not redact:
        for version, addr in sorted(data["external"].items()):
            lines.append(f"{w['observed']} IPv{version}   ·   {addr}")
    lines.extend(["", w["incoming"]])
    for scope in (True, False):
        seen = [f"IPv{v} {proto} × {count}" for (v, is_public, proto), count in sorted(data["incoming"].items())
                if is_public == scope]
        lines.append(w["public_peers" if scope else "local"] + "   ·   " + (", ".join(seen) or "0"))
    if data["vpn"]:
        advice.append(w["vpn"])
    else:
        state = wan_status(wan, data["external"].get(4))
        advice.append(w[state])
        if (state not in ("shared", "private") and not mapped and data["listening"]
                and not any(v == 4 and pub and proto == "TCP" for v, pub, proto in data["incoming"])):
            advice.append(w["mapping"])
        if state in ("private", "shared") and not data["ipv6"]:
            advice.append(tr("Настройки") + " → " + tr("Соединение") + " → " + tr("Слушать на IPv6"))
        if data["ipv6"] and data["routed"] is not None and 6 not in data["routed"]:
            advice.append(w["v6"])
    lines.extend(["", tr("Пауза по лимиту трафика · {0}", yes(data["quota"]))])
    for label, amount, cap in zip(("За сутки", "За месяц"), data["usage"], data["caps"]):
        if cap:
            lines.append(f"{tr(label)} · {size_text(amount)} / {size_text(cap * 1048576)}")
    if not data["blocked"]:
        advice.append(w["verify"])
    return "\n".join(lines + [""] + ["• " + item for item in advice])


class DiagnosticsDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Диагностика подключения"))
        self.resize(740, 610)
        self.data = None
        self.pending = False
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("WAN IPv4 · NAT / CGNAT"))
        self.wan = QLineEdit()
        self.wan.setMaxLength(15)
        self.wan.setPlaceholderText("xxx.xxx.xxx.xxx")
        self.wan.setAccessibleName("WAN IPv4")
        self.wan.textChanged.connect(self.render)
        top.addWidget(self.wan)
        layout.addLayout(top)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output)
        actions = QHBoxLayout()
        layout.addLayout(actions)
        self.timer = QTimer(self)
        self.timer.setInterval(4000)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(self.timer.stop)
        w = TEXT[language()]
        for title, action in ((w["refresh"], self.refresh), (w["reset"], lambda: self.refresh(True)),
                              (w["copy"], self.copy), (tr("Настройки"), self.settings), (tr("Закрыть"), self.close)):
            button = QPushButton(title)
            button.setAutoDefault(False)
            button.clicked.connect(action)
            actions.addWidget(button)

    def settings(self):
        self.close()
        self.parent().open_settings("connection")

    def refresh(self, reset=False):
        if not self.pending or reset:
            self.pending = True
            self.parent().command.emit("diagnostics", "reset" if reset else None)

    def update_report(self, data):
        self.pending = False
        self.data = data
        self.wan.setEnabled(not data["vpn"])
        self.render()

    def render(self):
        if self.data:
            content = report(self.data, self.wan.text())
            if content != self.output.toPlainText():
                scroll = self.output.verticalScrollBar()
                position = scroll.value()
                self.output.setPlainText(content)
                scroll.setValue(position)

    def copy(self):
        if self.data:
            QApplication.clipboard().setText(report(self.data, self.wan.text(), redact=True))
