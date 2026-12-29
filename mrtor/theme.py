from string import Template

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication


# Dark and light values share the same roles in Qt, the stylesheet and custom painting.
COLORS = {
    "window": ("#0d151f", "#f1f5f8"), "sidebar": ("#121f2b", "#e7eef4"),
    "panel": ("#172534", "#ffffff"), "input": ("#111d29", "#f9fbfd"),
    "alternate": ("#1a2a38", "#f5f8fb"), "header": ("#192938", "#edf3f7"),
    "line": ("#293b4b", "#d5dfe8"), "border": ("#35485a", "#bccbd7"),
    "hover_border": ("#567082", "#7d9aaa"), "button": ("#203042", "#f2f7fa"),
    "hover": ("#2b4054", "#e0eaf2"), "pressed": ("#294653", "#d3e5eb"),
    "select": ("#24464d", "#dcefea"), "select_border": ("#28535a", "#a2cfc3"),
    "text": ("#e8f0f7", "#172c3b"), "muted": ("#afc1d3", "#41596b"),
    "disabled": ("#798c9d", "#657a8a"), "disabled_fill": ("#182634", "#ebf0f4"),
    "accent": ("#48dfba", "#08745f"), "accent_soft": ("#123c3c", "#dff3ec"),
    "primary": ("#48dfba", "#0e735f"), "primary_hover": ("#78edcf", "#095c4e"),
    "primary_text": ("#102b2c", "#ffffff"), "track": ("#2b4151", "#d8e4ec"),
    "track_active": ("#395361", "#c0d9d4"), "scroll": ("#405569", "#a0b4c3"),
    "blue": ("#8bb7fa", "#264f91"), "blue_bg": ("#203950", "#e7efff"),
    "violet": ("#c4a5f7", "#654497"), "violet_bg": ("#392c51", "#f0e9fa"),
    "sky": ("#72d9fb", "#14627e"), "sky_bg": ("#1a3b4d", "#e0f0f6"),
    "green": ("#67e2bf", "#146b53"), "green_bg": ("#19413e", "#ddf3e9"),
    "amber": ("#f0cf88", "#77520a"), "amber_bg": ("#42392b", "#fff0cf"),
    "red": ("#ffa6a6", "#9c323e"), "red_bg": ("#4d303a", "#fae8ec"),
}


def tone(role):
    app = QApplication.instance()
    light = app is not None and app.property("mrtorDark") is False
    color = COLORS[role][light]
    mode = app.property("mrtorSkin") if app else None
    if mode == "oldschool":
        c = QColor(color)
        grey = (c.red() * 3 + c.green() * 6 + c.blue()) // 10
        return {"window": "#ffffff", "text": "#101010", "accent": "#111111",
                "primary": "#111111", "line": "#777777"}.get(role, f"#{grey:02x}" + f"{grey:02x}" * 2)
    if mode == "retro":
        return {"window":"#222233","sidebar":"#303048","panel":"#171725","input":"#080e0a",
                "alternate":"#141c18","header":"#41435c","accent":"#93ff52","primary":"#97fa4b",
                "text":"#f2f4ff","select":"#36486d","border":"#81849c","track_active":"#ffd05e",
                "button":"#44465c","line":"#646780","muted":"#ccd1de"}.get(role,color)
    return color


def apply_theme(mode):
    app = QApplication.instance()
    dark = mode in ("dark", "retro") or (mode == "system" and app.styleHints().colorScheme() == Qt.ColorScheme.Dark)
    if app.property("mrtorDark") == dark and app.property("mrtorSkin") == mode:
        return False
    app.setProperty("mrtorDark", dark)
    app.setProperty("mrtorSkin", mode)
    colors = {key: tone(key) for key in COLORS}
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, key in ((roles.Window, "window"), (roles.Base, "input"), (roles.AlternateBase, "alternate"),
                      (roles.WindowText, "text"), (roles.Text, "text"), (roles.Button, "button"),
                      (roles.ButtonText, "text"), (roles.PlaceholderText, "muted"), (roles.Highlight, "select"),
                      (roles.HighlightedText, "text"), (roles.ToolTipBase, "header"), (roles.ToolTipText, "text"),
                      (roles.Mid, "border"), (roles.Dark, "border"), (roles.Light, "hover"),
                      (roles.Link, "accent"), (roles.LinkVisited, "violet")):
        palette.setColor(role, QColor(colors[key]))
    for role in (roles.Text, roles.WindowText, roles.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(colors["disabled"]))
    app.setPalette(palette)
    css = STYLE.substitute(colors)
    if mode in ("oldschool", "retro"):
        import re
        css = re.sub(r"border-radius: [0-9]+px", "border-radius: 0px", css)
        if mode == "oldschool":
            css += """
            QWidget { font-family: "Courier New"; font-weight: 600; }
            QLabel#headline, QLabel#brand { border-bottom: 3px double black; }
            QLabel#navHeading { border-bottom: 1px dashed black; }
            QFrame#metric { border: none; border-right: 1px solid black; }
            QHeaderView::section { border-bottom: 2px solid black; }
            """
        else:
            css += """
            QLabel#brand, QLabel#metricValue, QTableView { background:#080d09; color:#96ff54; font-family:Consolas; }
            QLabel#brand { padding: 3px; border: 2px inset #646780; }
            QLabel#headline, QLabel#navHeading { color:#ffd359; }
            QFrame#panel, QFrame#metric, QPushButton { border: 2px outset #71748e; }
            QPushButton:pressed { border: 2px inset #71748e; }
            QHeaderView::section { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #595c79,stop:1 #292a40); }
            """
    app.setStyleSheet(css)
    return True


def icon(name, color="muted", size=20):
    picture = QPixmap(size * 2, size * 2)
    picture.setDevicePixelRatio(2)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24, size / 24)
    stroke = QPen(QColor(tone(color)), 1.65)
    stroke.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroke.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(stroke)

    if QApplication.instance().property("mrtorSkin") == "oldschool":
        glyph = {"brand":"MT", "plus":"+", "info":"i", "settings":"#","check":"x",
                 "down":"v","up":"^","pause":"||","play":">","more":"...", "all":"=",
                 "search":"?", "link":"@", "folder":"[]", "network":"%", "rss":"~", "speed":"!"}.get(name)
        if glyph:
            font = painter.font()
            font.setFamily("Courier New")
            font.setPixelSize(13 if len(glyph)>1 else 21)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(0,0,24,24), Qt.AlignmentFlag.AlignCenter, glyph)
            painter.end()
            return QIcon(picture)

    def line(*points):
        path = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            path.lineTo(QPointF(*point))
        painter.drawPath(path)

    if name == "brand":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#48dfba"))
        painter.drawRoundedRect(QRectF(0, 0, 24, 24), 6, 6)
        stroke.setColor(QColor("#102b2c"))
        stroke.setWidthF(1.9)
        painter.setPen(stroke)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        line((5.5, 16.9), (5.5, 7.2), (9.8, 12.9), (14, 7.2), (14, 16.9))
        line((14, 7.2), (20, 7.2))
        line((17.7, 7.2), (17.7, 16.9))
    elif name in ("down", "up"):
        if name == "down":
            line((12, 4), (12, 19))
            line((6, 13), (12, 19), (18, 13))
        else:
            line((12, 20), (12, 5))
            line((6, 11), (12, 5), (18, 11))
    elif name == "all":
        for x in (4, 13):
            for y in (4, 13):
                painter.drawRoundedRect(QRectF(x, y, 7, 7), 1.6, 1.6)
    elif name == "check":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        line((8, 12), (11, 15), (16, 9.5))
    elif name == "info":
        painter.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        line((12, 11), (12, 16))
        painter.drawEllipse(QPointF(12, 8), 0.65, 0.65)
    elif name in ("pause", "play"):
        if name == "pause":
            line((9, 5.5), (9, 18.5))
            line((15, 5.5), (15, 18.5))
        else:
            line((8, 4.5), (19, 12), (8, 19.5), (8, 4.5))
    elif name == "folder":
        line((3.5, 18.5), (3.5, 6), (9, 6), (11, 8), (20.5, 8), (20.5, 18.5), (3.5, 18.5))
    elif name == "rss":
        painter.drawArc(QRectF(-6, 4, 26, 26), 0, 90 * 16)
        painter.drawArc(QRectF(0, 10, 14, 14), 0, 90 * 16)
        painter.drawEllipse(QRectF(5, 17, 2, 2))
    elif name == "settings":
        for y, x in ((6, 9), (12, 15), (18, 11)):
            line((4, y), (20, y))
            painter.setBrush(QColor(tone("sidebar")))
            painter.drawEllipse(QRectF(x - 2, y - 2, 4, 4))
            painter.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "plus":
        line((12, 5), (12, 19))
        line((5, 12), (19, 12))
    elif name == "link":
        painter.translate(12, 12)
        painter.rotate(-40)
        painter.drawRoundedRect(QRectF(-10.5, -3.8, 11, 7.6), 3.5, 3.5)
        painter.drawRoundedRect(QRectF(-0.5, -3.8, 11, 7.6), 3.5, 3.5)
    elif name == "search":
        painter.drawEllipse(QRectF(4.5, 4.5, 10.5, 10.5))
        line((13.5, 13.5), (19, 19))
    elif name == "more":
        for x in (6, 12, 18):
            painter.drawEllipse(QPointF(x, 12), 0.8, 0.8)
    elif name == "speed":
        line((13, 3), (5, 13), (11, 13), (10, 21), (19, 10), (13, 10), (13, 3))
    elif name == "network":
        line((5, 18), (5, 15))
        line((10, 18), (10, 12))
        line((15, 18), (15, 9))
        line((20, 18), (20, 6))
    elif name == "tray":
        line((4, 16), (4, 19), (20, 19), (20, 16))
        line((12, 4), (12, 14))
        line((8, 10), (12, 14), (16, 10))
    painter.end()
    return QIcon(picture)


STYLE = Template("""
QWidget { color: $text; font-family: 'Segoe UI', 'Noto Sans', sans-serif; font-size: 13px; }
QMainWindow, QDialog { background: $window; }
QFrame#sidebar { background: $sidebar; border-right: 1px solid $line; }
QLabel#brand { font-size: 24px; font-weight: 750; }
QLabel#brandHint { color: $muted; font-size: 12px; }
QLabel#navHeading { color: $muted; font-size: 11px; font-weight: 650; }
QLabel#headline { font-size: 27px; font-weight: 700; }
QLabel#dialogTitle { font-size: 23px; font-weight: 700; padding-bottom: 5px; }
QLabel#sectionTitle { font-size: 16px; font-weight: 660; }
QLabel#muted, QLabel#status { color: $muted; }
QLabel#muted, QLabel#status, QLabel#accent, QLabel#navHeading { background: transparent; }
QLabel#accent { color: $accent; }
QLabel#spaceWarning { color: $amber; font-weight: 650; }
QLabel#emptyTitle { font-size: 22px; font-weight: 680; background: transparent; }
QLabel#emptyIcon { background: $accent_soft; border: 1px solid $select_border; border-radius: 20px; }
QFrame#metric, QFrame#panel { background: $panel; border: 1px solid $line; border-radius: 12px; }
QFrame#metric QLabel { background: transparent; }
QLabel#metricValue { font-size: 21px; font-weight: 680; }
QLabel#metricUnit { color: $muted; font-size: 13px; padding-bottom: 2px; }
QLabel#metricLabel { color: $muted; font-size: 13px; font-weight: 550; }
QLabel#metricFoot { color: $muted; font-size: 12px; }
QLabel#separator { border-top: 1px solid $line; }
QWidget#bottomBar { background: $sidebar; border-top: 1px solid $line; }
QPushButton { color: $text; background: $button; border: 1px solid $border; border-radius: 7px;
              padding: 7px 12px; min-height: 17px; font-weight: 600; }
QPushButton:hover { background: $hover; border-color: $hover_border; }
QPushButton:pressed { background: $pressed; }
QPushButton:focus { border-color: $accent; }
QPushButton:disabled { color: $disabled; background: $disabled_fill; border-color: $line; }
QPushButton#primary { background: $primary; border-color: $primary; color: $primary_text; font-weight: 720; }
QPushButton#primary:hover { background: $primary_hover; border-color: $primary_hover; }
QPushButton#primary:disabled { background: $disabled_fill; border-color: $line; color: $disabled; }
QPushButton#nav { background: transparent; border: 1px solid transparent; text-align: left; padding: 8px 11px; }
QPushButton#nav:hover { background: $hover; }
QPushButton#nav:checked { background: $select; border-left: 3px solid $accent; padding-left: 9px; color: $accent; font-weight: 600; }
QPushButton#toolbar { padding: 5px 8px; min-width: 17px; }
QPushButton#statusButton { background: transparent; border-color: transparent; color: $muted; padding: 4px 8px; }
QPushButton#statusButton:hover { background: $hover; }
QLineEdit, QComboBox, QSpinBox, QTimeEdit { background: $input; border: 1px solid $border; border-radius: 7px;
                                          padding: 7px 9px; min-height: 17px; selection-background-color: $select; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTimeEdit:focus { border-color: $accent; }
QComboBox QAbstractItemView, QMenu { background: $panel; border: 1px solid $border; selection-background-color: $select; }
QMenu::item { padding: 7px 22px 7px 18px; }
QMenu::item:selected { background: $select; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator { height: 1px; background: $line; margin: 4px 9px; }
QTableView, QTreeWidget { background: $panel; alternate-background-color: $alternate; border: 1px solid $line;
                           border-radius: 6px; selection-background-color: $select; selection-color: $text; outline: 0; }
QTableView#transfers, QTableView#detailTable { border: none; border-radius: 0; background: $panel; }
QPushButton#nav:focus, QPushButton#statusButton:focus, QPushButton#toolbar:focus { border-color: $accent; }
QPushButton#primary:focus { border-color: $text; }
QTableView:focus, QTableView#transfers:focus, QTableView#detailTable:focus, QTreeWidget:focus { border: 1px solid $accent; }
QHeaderView { background: $header; }
QHeaderView::section { background: $header; color: $muted; padding: 7px 9px; border: none;
                       border-top: 1px solid $line; border-bottom: 1px solid $line; font-size: 12px; font-weight: 640; }
QTableView::item { padding: 0 8px; border-bottom: 1px solid $line; }
QTreeWidget::item { padding: 9px 5px; }
QTreeWidget#settingsNav { background: $sidebar; padding: 5px; border-radius: 10px; }
QTreeWidget#settingsNav::item { padding: 8px; border-radius: 6px; }
QTreeWidget#settingsNav::item:hover { background: $hover; }
QTreeWidget#settingsNav::item:selected { background: $select; color: $accent; font-weight: 600; }
QFrame#settingsPage { background: $panel; border: 1px solid $line; border-radius: 10px; }
QTableView#transfers::item:hover:!selected { background: $hover; }
QTreeWidget::item:selected { background: $select; color: $accent; }
QTabBar::tab { background: transparent; color: $muted; padding: 9px 10px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $accent; border-bottom-color: $accent; font-weight: 660; }
QTabBar::tab:hover { color: $text; }
QScrollBar:vertical { width: 10px; border: 0; background: $input; }
QScrollBar:horizontal { height: 10px; border: 0; background: $input; }
QScrollBar::handle { background: $scroll; border-radius: 4px; min-height: 23px; min-width: 23px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: $header; border: 1px solid $border; color: $text; }
""")
