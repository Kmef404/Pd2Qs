from PySide6.QtCore import QEvent, QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

SWATCHES = [
    "#FF3B30", "#FF6B22", "#FF9500", "#FFCC00", "#C8E64B", "#34C759",
    "#00C7BE", "#32ADE6", "#2D6CFF", "#5856D6", "#AF52DE", "#FF2D92",
]

QSS = """
QWidget#ColorPopup {
    background: rgba(32,32,38,250);
    border: 1px solid rgba(255,255,255,46);
    border-radius: 9px;
}
QToolButton#Sw {
    border: 1px solid rgba(255,255,255,70);
    border-radius: 5px;
}
QToolButton#Sw:hover {
    border: 2px solid #ffffff;
}
QLineEdit#Hex {
    background: rgba(255,255,255,16);
    color: #ececf2;
    border: 1px solid rgba(255,255,255,40);
    border-radius: 5px;
    padding: 2px 6px;
    font-family: "Consolas";
    font-size: 12px;
}
QPushButton#Ok {
    background: rgba(45,108,255,220);
    color: #ffffff;
    border: none;
    border-radius: 5px;
    padding: 3px 10px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QPushButton#Ok:hover {
    background: rgba(66,126,255,240);
}
"""


class ColorPopup(QWidget):
    picked = Signal(str)

    def __init__(self, current="#FF3B30", parent=None):
        super().__init__(parent)
        self.setObjectName("ColorPopup")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet(QSS)
        self.hide()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 9, 9, 9)
        lay.setSpacing(7)
        grid = QGridLayout()
        grid.setSpacing(5)
        cols = 6
        for i, c in enumerate(SWATCHES):
            btn = QToolButton(self)
            btn.setObjectName("Sw")
            btn.setFixedSize(QSize(22, 22))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(c)
            btn.setStyleSheet(
                "QToolButton#Sw{background:%s;border:1px solid rgba(255,255,255,70);"
                "border-radius:5px;}" % c
            )
            btn.clicked.connect(lambda _=False, v=c: self._choose(v))
            grid.addWidget(btn, i // cols, i % cols)
        lay.addLayout(grid)
        row = QHBoxLayout()
        row.setSpacing(5)
        self.hex = QLineEdit(self)
        self.hex.setObjectName("Hex")
        self.hex.setPlaceholderText("#RRGGBB")
        self.hex.setFixedHeight(22)
        self.hex.setMaxLength(7)
        self.hex.setText(current if current.startswith("#") else "#" + current)
        row.addWidget(self.hex, 1)
        ok = QPushButton("确定", self)
        ok.setObjectName("Ok")
        ok.setFixedHeight(22)
        ok.setCursor(Qt.PointingHandCursor)
        row.addWidget(ok)
        lay.addLayout(row)
        self.hex.returnPressed.connect(self._apply_hex)
        ok.clicked.connect(self._apply_hex)
        self._guard = None

    def _apply_hex(self):
        txt = self.hex.text().strip()
        if not txt.startswith("#"):
            txt = "#" + txt
        c = QColor(txt)
        if c.isValid():
            self._choose(c.name().upper())

    def _choose(self, color):
        self.picked.emit(str(color).upper())
        self.hide()

    def show_at(self, pt):
        self.adjustSize()
        par = self.parentWidget()
        w = self.width()
        h = self.height()
        x = pt.x() - w // 2
        y = pt.y() - h - 8
        if par is not None:
            if y < 2:
                y = pt.y() + 30
            if x + w > par.width() - 4:
                x = par.width() - w - 4
            if x < 4:
                x = 4
            if y + h > par.height() - 4:
                y = max(2, par.height() - h - 4)
            if self._guard is None:
                self._guard = par
                par.installEventFilter(self)
        self.move(QPoint(int(x), int(y)))
        self.show()
        self.raise_()
        self.hex.setFocus()
        self.hex.selectAll()

    def eventFilter(self, obj, ev):
        par = self.parentWidget()
        t = ev.type()
        if t == QEvent.KeyPress:
            if ev.key() == Qt.Key_Escape:
                self.hide()
                return True
        if t == QEvent.MouseButtonPress and obj is par:
            p = ev.position().toPoint()
            if not self.geometry().contains(p):
                self.hide()
                return True
        return super().eventFilter(obj, ev)

    def hideEvent(self, e):
        super().hideEvent(e)
        if self._guard is not None:
            try:
                self._guard.removeEventFilter(self)
            except Exception:
                pass
            self._guard = None
