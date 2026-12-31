from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

STYLE = """
QWidget#LongBar { background: rgba(24,24,28,242); border: 1px solid rgba(255,255,255,26);
    border-radius: 10px; }
QLabel#Dot { background: #ff3b30; border-radius: 5px; }
QLabel#DotEnd { background: #f0b429; border-radius: 5px; }
QLabel#Title { color: #f2f2f6; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QLabel#Hint { color: rgba(235,235,240,150); font-family: "Microsoft YaHei UI"; font-size: 11px; }
QPushButton#Done { background: #2d6cff; color: #ffffff; border: none; border-radius: 6px;
    padding: 6px 16px; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QPushButton#Done:hover { background: #3f7bff; }
QPushButton#Cancel { background: #34343d; color: #d6d6de; border: none; border-radius: 6px;
    padding: 6px 14px; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QPushButton#Cancel:hover { background: #3e3e48; }
"""


class LongBar(QWidget):
    doneClicked = Signal()
    cancelClicked = Signal()

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setObjectName("LongBar")
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 10, 8)
        lay.setSpacing(10)

        self.dot = QLabel(self)
        self.dot.setObjectName("Dot")
        self.dot.setFixedSize(QSize(10, 10))
        lay.addWidget(self.dot)

        col = QVBoxLayout()
        col.setSpacing(1)
        self.title = QLabel("滚动截取中", self)
        self.title.setObjectName("Title")
        self.hint = QLabel("用滚轮向下滚动内容，滚到底后点完成", self)
        self.hint.setObjectName("Hint")
        col.addWidget(self.title)
        col.addWidget(self.hint)
        lay.addLayout(col, 1)

        self.done_btn = QPushButton("完成", self)
        self.done_btn.setObjectName("Done")
        self.done_btn.clicked.connect(self.doneClicked.emit)
        lay.addWidget(self.done_btn)

        self.cancel_btn = QPushButton("取消", self)
        self.cancel_btn.setObjectName("Cancel")
        self.cancel_btn.clicked.connect(self.cancelClicked.emit)
        lay.addWidget(self.cancel_btn)

        self._blink = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(600)
        self.adjustSize()

    def _tick(self):
        self._blink = not self._blink
        self.dot.setStyleSheet(
            "background:%s;border-radius:5px;"
            % ("#ff3b30" if self._blink else "rgba(255,59,48,110)")
        )

    def set_state(self, title, hint="", end=False):
        self.title.setText(title)
        if hint:
            self.hint.setText(hint)
        if end:
            self._timer.stop()
            self.dot.setStyleSheet("background:#f0b429;border-radius:5px;")
        else:
            if not self._timer.isActive():
                self._timer.start(600)
            self.dot.setStyleSheet("")
        self.adjustSize()

    def place(self, anchor):
        self.adjustSize()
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
        else:
            self.move(g.center().x() - self.width() // 2, g.top() + 20)
