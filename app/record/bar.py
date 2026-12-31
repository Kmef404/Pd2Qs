from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from ..ui.icons import make_icon

STYLE = """
QWidget#RecBar {
    background: rgba(24,24,28,238);
    border: 1px solid rgba(255,255,255,26);
    border-radius: 10px;
}
QToolButton { border: none; border-radius: 5px; padding: 3px; }
QToolButton:hover { background: rgba(255,255,255,30); }
QLabel#Time { color: #f2f2f6; font-family: Consolas; font-size: 15px; font-weight: 600; }
QLabel#Hint { color: rgba(235,235,240,170); font-family: "Microsoft YaHei UI"; font-size: 11px; }
"""


class RecordBar(QWidget):
    pauseToggled = Signal()
    stopClicked = Signal()
    hideClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setObjectName("RecBar")
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(8)

        self.dot = QLabel(self)
        self.dot.setFixedSize(QSize(12, 12))
        lay.addWidget(self.dot)

        self.time_label = QLabel("00:00", self)
        self.time_label.setObjectName("Time")
        lay.addWidget(self.time_label)

        self.hint = QLabel("", self)
        self.hint.setObjectName("Hint")
        lay.addWidget(self.hint)

        self.pause_btn = QToolButton(self)
        self.pause_btn.setToolTip("暂停 / 继续")
        self.pause_btn.setIcon(make_icon("pause", "#e9e9ec"))
        self.pause_btn.setIconSize(QSize(18, 18))
        self.pause_btn.setFixedSize(QSize(26, 26))
        self.pause_btn.clicked.connect(self.pauseToggled.emit)
        lay.addWidget(self.pause_btn)

        self.stop_btn = QToolButton(self)
        self.stop_btn.setToolTip("停止录制")
        self.stop_btn.setIcon(make_icon("stop", "#ff5b4f"))
        self.stop_btn.setIconSize(QSize(18, 18))
        self.stop_btn.setFixedSize(QSize(26, 26))
        self.stop_btn.clicked.connect(self.stopClicked.emit)
        lay.addWidget(self.stop_btn)

        self.hide_btn = QToolButton(self)
        self.hide_btn.setToolTip("隐藏控制条（用热键停止）")
        self.hide_btn.setIcon(make_icon("close", "#b9b9c2"))
        self.hide_btn.setIconSize(QSize(16, 16))
        self.hide_btn.setFixedSize(QSize(24, 24))
        self.hide_btn.clicked.connect(self.hideClicked.emit)
        lay.addWidget(self.hide_btn)

        self._blink = True
        self._paused = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(500)
        self.adjustSize()

    def start(self, hint="", anchor=None):
        self.hint.setText(hint)
        self._paused = False
        self.pause_btn.setIcon(make_icon("pause", "#e9e9ec"))
        self.time_label.setText("00:00")
        self.adjustSize()
        self.place(anchor)
        self.show()
        self.raise_()
        self._timer.start(500)

    def place(self, anchor=None):
        scr = QGuiApplication.primaryScreen()
        g = scr.availableGeometry()
        if anchor is not None and not anchor.isNull():
            scr = QGuiApplication.screenAt(anchor.center()) or scr
            g = scr.availableGeometry()
            x = anchor.center().x() - self.width() // 2
            y = anchor.top() - self.height() - 10
            if y < g.top() + 4:
                y = min(anchor.bottom() + 10, g.bottom() - self.height() - 4)
            x = max(g.left() + 4, min(x, g.right() - self.width() - 4))
            self.move(x, y)
            return
        self.move(g.center().x() - self.width() // 2, g.top() + 20)

    def set_time(self, seconds, label=""):
        s = int(seconds)
        self.time_label.setText("%02d:%02d" % (s // 60, s % 60))
        if label:
            self.hint.setText(label)

    def _tick(self):
        self._blink = not self._blink
        self.dot.update()
        self.dot.repaint()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = self.dot.geometry()
        p.setPen(Qt.NoPen)
        if self._paused:
            p.setBrush(QColor("#f0b429"))
        elif self._blink:
            p.setBrush(QColor("#ff3b30"))
        else:
            p.setBrush(QColor(255, 59, 48, 60))
        p.drawEllipse(r.adjusted(1, 1, -1, -1))
        p.end()

    def set_paused(self, on):
        self._paused = on
        self.pause_btn.setIcon(make_icon("play" if on else "pause", "#e9e9ec"))
        self.dot.update()

    def set_simple(self, on):
        self.pause_btn.setVisible(not on)
        self.stop_btn.setVisible(not on)
        self.hide_btn.setVisible(not on)
        self.adjustSize()
