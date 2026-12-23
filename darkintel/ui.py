"""Presentation components for the optional Qt desktop application."""
from datetime import datetime
from html import escape
from pathlib import Path

from PySide6.QtCore import Qt, QRectF, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHeaderView, QHBoxLayout,
    QLabel, QPushButton, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "packaging" / "darkintel.svg"
MINT = "#52ddbf"
TEAL = "#087e72"
INK = "#12293e"
SLATE = "#536b7d"
AMBER = "#a35716"
STYLE = """
QWidget { color:#173149; font-size:14px; font-family:'Inter','Ubuntu','Noto Sans','DejaVu Sans',sans-serif }
QWidget#shell, QScrollArea, QScrollArea > QWidget > QWidget {background:#f3f6f9; border:none}
QFrame#panel {background:#ffffff; border:1px solid #dce4ea; border-radius:12px}
QFrame#rail {background:#10263a}
QLabel {background:transparent}
QLabel#title {font-weight:700; font-size:25px; color:#11293d}
QLabel#head {font-size:17px; font-weight:650}
QLabel#number {font-size:29px; font-weight:700}
QLabel#hint {font-size:13px; color:#556d80}
QLabel#eyebrow {font-size:11px; font-weight:700; color:#08776c; letter-spacing:1.5px}
QLabel#railHeading {font-size:11px; font-weight:700; color:#92aaba; letter-spacing:1.4px}
QLabel#railText {font-size:12px; color:#b5c9d8}
QLabel#brand {font-size:23px; font-weight:bold; color:white}
QLabel#tag {font-size:12px; font-weight:600; color:#067468; background:#e1f5f0; border-radius:5px; padding:4px 9px}
QPushButton {border:1px solid #d0dce4; border-radius:7px; padding:10px 15px; background:white; font-weight:600}
QPushButton:hover {background:#ebf3f7; border-color:#9cb1c0}
QPushButton:focus {border-color:#159e91}
QPushButton#primary {background:#087e72; color:white; border-color:#087e72}
QPushButton#primary:hover {background:#00675e}
QPushButton#primary:disabled, QPushButton:disabled {color:#8797a4; background:#e3ebef; border-color:#e3ebef}
QPushButton#nav {text-align:left; padding:10px 12px; color:#c2d1de; border:0; background:transparent; font-weight:500}
QPushButton#nav:hover {background:#1a384e}
QPushButton#nav:disabled {color:#7995a8; background:transparent}
QPushButton#nav:checked {background:#1c4353; color:#6be6cd; font-weight:600}
QPushButton#open {background:#52ddbf; color:#10263a; border:0; padding:12px; font-weight:700}
QPushButton#open:hover {background:#77ecd5}
QPushButton#link {color:#05796d; padding:5px; border:0; background:transparent}
QPushButton#link:hover {background:#e4f5f2}
QDialog {background:#f3f6f9}
QCheckBox {spacing:9px}
QLineEdit, QPlainTextEdit {border:1px solid #cfdae2; border-radius:7px; background:white; padding:9px;
selection-background-color:#087e72; selection-color:white}
QPlainTextEdit {font:13px 'DejaVu Sans Mono',monospace}
QTableWidget {background:white; alternate-background-color:#f7f9fb; border:1px solid #dce4ea;
border-radius:6px; padding:0; outline:0; selection-background-color:#e2f4f0; selection-color:#10263a}
QTableWidget::item {padding:8px}
QHeaderView {background:#eaf0f4}
QHeaderView::section {background:#eaf0f4; color:#455e70; padding:10px; border:none; font-weight:600; font-size:13px}
QProgressBar {border:none; border-radius:4px; background:#e2eced; max-height:7px}
QProgressBar::chunk {background:#087e72; border-radius:4px}
QToolTip {background:white; color:#173149; border:1px solid #d0dce4}
"""
PATHS = {
    "overview": "M3 3h7v8H3z M14 3h7v4h-7z M3 15h7v6H3z M14 11h7v10h-7z",
    "fields": "M5 3h14v18H5z M9 8h6 M9 12h6 M9 16h4",
    "events": "M12 3a9 9 0 1 0 .01 0 M12 7v5l4 2",
    "sources": "M12 3a9 9 0 1 0 .01 0 M3 12h18 M12 3q-8 9 0 18q8-9 0-18",
    "verify": "M12 2l8 3v7q0 6-8 10q-8-4-8-10V5z M8 12l3 3 5-6",
    "open": "M3 19V5h7l2 3h9v11z M3 19l3-8h15",
    "demo": "M5 3h14v18H5z M10 8l5 4-5 4z",
    "export": "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
    "edit": "M4 20l4-1L21 6l-3-3L5 16zM15 6l3 3",
    "echo": "M4 10h13l-4-4m7 8H7l4 4",
    "notice": "M12 3l10 17H2z M12 9v4 M12 16h.01",
}


def icon(name, color=TEAL):
    def pix(c):
        src = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
               f'<path d="{PATHS[name]}" fill="none" stroke="{c}" stroke-width="1.8" '
               'stroke-linejoin="round" stroke-linecap="round"/></svg>')
        tile = QPixmap(44, 44)
        tile.fill(Qt.transparent)
        p = QPainter(tile)
        QSvgRenderer(src.encode()).render(p)
        p.end()
        return tile
    result = QIcon(pix(color))
    result.addPixmap(pix(MINT), QIcon.Normal, QIcon.On)
    return result


def label(text, role="", wrap=False):
    w = QLabel()
    w.setTextFormat(Qt.PlainText)
    w.setText(str(text))
    w.setObjectName(role)
    w.setWordWrap(wrap)
    return w


def button(text, callback, role="", glyph="", color=TEAL):
    w = QPushButton(text)
    w.setAutoDefault(False)
    w.setCursor(Qt.PointingHandCursor)
    w.setObjectName(role)
    if glyph:
        w.setIcon(icon(glyph, color))
        w.setIconSize(QSize(19, 19))
    w.clicked.connect(lambda checked=False: callback())
    return w


def box(parent, spacing=12, margin=0, horizontal=False):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(spacing)
    return layout


def panel(parent, margin=20, stretch=0):
    w = QFrame()
    w.setObjectName("panel")
    parent.addWidget(w, stretch)
    return box(w, margin=margin)


def line(parent, gap=12):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    parent.addLayout(layout)
    return layout


def grid(headers, rows, weights, minimum=260):
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.verticalHeader().hide()
    t.verticalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setMinimumHeight(minimum)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            item = QTableWidgetItem(str(val))
            item.setToolTip("<p>" + escape(str(val)) + "</p>")
            t.setItem(i, j, item)
    for j, weight in enumerate(weights):
        if weight:
            t.setColumnWidth(j, weight)
        else:
            t.horizontalHeader().setSectionResizeMode(j, QHeaderView.Stretch)
    return t


class Timeline(QWidget):
    """Draw the selected local intervals against the nearest request boundaries."""
    def __init__(self, case):
        super().__init__()
        self.events = sorted(case.events, key=lambda e: e.centre.timestamp())[:5]
        self.case = case
        self.setFixedHeight(65 + len(self.events) * 40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAccessibleName("Reported event intervals and request boundaries")

    def paintEvent(self, event):
        from .model import _dt
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        left, right = 54, w - 38
        lo = min(e.start.timestamp() for e in self.events)
        hi = max(e.end.timestamp() for e in self.events)
        pad = max((hi - lo) * .1, 60)
        lo, hi = lo - pad, hi + pad
        x = lambda t: round(left + (t - lo) * (right - left) / (hi - lo))
        font = p.font()
        font.setPixelSize(12)
        p.setFont(font)
        for i in range(5):
            stamp = lo + (hi - lo) * i / 4
            xx = x(stamp)
            p.setPen(QColor("#e3ebf0"))
            p.drawLine(xx, 24, xx, self.height()-30)
            p.setPen(QColor(SLATE))
            text = datetime.fromtimestamp(stamp, self.case.tz).strftime("%H:%M" if hi-lo < 86400 else "%d %b")
            p.drawText(xx - 35, self.height() - 24, 70, 20, Qt.AlignCenter, text)
        for i, e in enumerate(self.events):
            y = 28 + i*40
            start, end = x(e.start.timestamp()), x(e.end.timestamp())
            p.setPen(QColor(INK))
            p.drawText(0, y, 44, 26, Qt.AlignVCenter, e.id)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#18a28c" if i % 2 == 0 else "#4272aa"))
            p.drawRoundedRect(QRectF(start, y, max(5, end - start), 26), 5, 5)
            if end-start > 72:
                p.setPen(QColor("#ffffff"))
                p.drawText(start, y, end-start, 26, Qt.AlignCenter, f"{e.hits} reported")
        stops = [(x(t), key) for a in self.case.meta.get("asks", []) for key in ("start", "end")
                 if lo <= (t := _dt(a[key], self.case.tz, key).timestamp()) <= hi]
        for xx, key in stops[:4]:
            p.setPen(QPen(QColor(AMBER), 1.5, Qt.DashLine))
            p.drawLine(xx, 20, xx, self.height()-30)
            p.drawText(max(0, min(w-92, xx-46)), 0, 92, 18, Qt.AlignCenter, "Request " + key)
        p.end()


STYLE += """
QComboBox, QListWidget, QTextBrowser {background:white; color:#173149; border:1px solid #cfdae2; border-radius:7px; padding:6px}
QComboBox {padding:8px}
QComboBox QAbstractItemView {background:white; color:#173149; selection-background-color:#d9f0ed; selection-color:#173149}
QListWidget::item {padding:10px;border-bottom:1px solid #edf1f4}
QListWidget::item:selected {background:#d9f0ed;color:#12364a}
QTabWidget::pane {border:0}
QTabBar::tab {background:#e7edf2; padding:11px 15px; font-weight:600; color:#4b6376}
QTabBar::tab:selected {background:#ffffff; color:#087e72; border-bottom:3px solid #087e72}
QLabel#hero {font-size:30px; font-weight:700; color:#10263a}
QFrame#drop {background:white; border:2px dashed #87bdba; border-radius:16px}
QLabel#sub {font-size:15px; color:#486278}
QPushButton#choice {background:white; border:1px solid #d3dfe6; color:#213c50; text-align:left; padding:14px}
QPushButton#choice:hover {border:1px solid #087e72; color:#087e72}
QToolTip {font-size:13px}
"""
