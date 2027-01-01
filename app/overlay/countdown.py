from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class Countdown(QWidget):
    done = Signal()
    cancelled = Signal()

    def __init__(self, seconds=3, hint="秒后开始，点一下这里取消", parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(200, 200)
        self.total = max(1, int(seconds))
        self.left = self.total
        self.hint = hint
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self._place()

    def _place(self):
        scr = QGuiApplication.primaryScreen()
        if scr is None:
            return
        g = scr.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2)

    def start(self):
        self.show()
        self.raise_()
        self.timer.start()

    def _tick(self):
        self.left -= 1
        if self.left <= 0:
            self.timer.stop()
            self.hide()
            self.done.emit()
            self.deleteLater()
            return
        self.update()

    def stop(self):
        try:
            self.timer.stop()
        except Exception:
            pass
        self.hide()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = QRectF(18, 18, 164, 164)
        grad = QRadialGradient(r.center(), 98)
        grad.setColorAt(0.0, QColor(58, 118, 255, 240))
        grad.setColorAt(0.72, QColor(30, 68, 168, 232))
        grad.setColorAt(1.0, QColor(13, 26, 74, 224))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawEllipse(r)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 72), 2))
        p.drawEllipse(r.adjusted(1.5, 1.5, -1.5, -1.5))
        f = QFont("Segoe UI")
        f.setPixelSize(86)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(255, 255, 255, 246))
        p.drawText(QRectF(18, 34, 164, 104), Qt.AlignCenter, str(self.left))
        f2 = QFont("Microsoft YaHei UI")
        f2.setPixelSize(13)
        p.setFont(f2)
        p.setPen(QColor(228, 234, 255, 214))
        p.drawText(QRectF(18, 134, 164, 26), Qt.AlignCenter, self.hint)
        p.end()

    def mousePressEvent(self, e):
        self.stop()
        self.cancelled.emit()
        self.deleteLater()
