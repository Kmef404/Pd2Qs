from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget


class RegionFrame(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(Qt.NoFocus)
        self.area = QRect()
        self.gif = False
        self.paused = False
        self.text = ""

    def start(self, area, gif=False, text=""):
        from ..logbook import trace

        trace("record frame start gif=%s %dx%d" % (gif, area.width(), area.height()))
        self.area = QRect(area)
        if self.area.isNull() or self.area.width() < 4 or self.area.height() < 4:
            return
        self.gif = bool(gif)
        self.text = text or ""
        self.paused = False
        scr = QGuiApplication.screenAt(self.area.center()) or QGuiApplication.primaryScreen()
        if scr is not None:
            self.setGeometry(scr.geometry())
        else:
            self.setGeometry(self.area.adjusted(-16, -34, 16, 16))
        self.show()
        self.raise_()
        self.update()

    def set_paused(self, flag):
        self.paused = bool(flag)
        self.update()

    def set_text(self, text):
        self.text = text or ""
        self.update()

    def paintEvent(self, _event):
        if self.area.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        off = self.geometry().topLeft()
        r = self.area.translated(-off)
        whole = QRect(0, 0, self.width(), self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 96))
        p.drawRect(QRect(whole.left(), whole.top(), whole.width(), max(0, r.top())))
        p.drawRect(QRect(whole.left(), r.bottom() + 1, whole.width(), max(0, whole.bottom() - r.bottom())))
        p.drawRect(QRect(whole.left(), r.top(), max(0, r.left()), max(0, r.height())))
        p.drawRect(QRect(r.right() + 1, r.top(), max(0, whole.right() - r.right()), max(0, r.height())))
        if self.paused:
            col = QColor("#ffc24b")
        elif self.gif:
            col = QColor("#2f9dff")
        else:
            col = QColor("#ff5b4f")
        pen = QPen(col)
        pen.setWidthF(2.0)
        pen.setJoinStyle(Qt.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(r.adjusted(-3, -3, 3, 3))
        pen2 = QPen(col)
        pen2.setWidthF(3.0)
        pen2.setCapStyle(Qt.FlatCap)
        p.setPen(pen2)
        seg = 14
        x0, y0 = r.left() - 3, r.top() - 3
        x1, y1 = r.right() + 3, r.bottom() + 3
        for cx, cy, dx, dy in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            p.drawLine(cx, cy, cx + dx * seg, cy)
            p.drawLine(cx, cy, cx, cy + dy * seg)
        if self.text:
            f = p.font()
            f.setFamily("Microsoft YaHei UI")
            f.setPixelSize(12)
            f.setBold(True)
            p.setFont(f)
            w = p.fontMetrics().horizontalAdvance(self.text) + 18
            h = 20
            bx = r.left() - 3
            by = r.top() - 3 - h - 5
            if by < 2:
                by = r.bottom() + 3 + 5
            bx = max(2, min(bx, self.width() - w - 2))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(18, 18, 22, 225))
            p.drawRoundedRect(QRect(bx, by, w, h), 5, 5)
            p.setPen(QColor("#f2f2f6"))
            p.drawText(QRect(bx, by, w, h), Qt.AlignCenter, self.text)
        p.end()
