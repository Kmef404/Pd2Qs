from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

_ICON = None


def make_app_icon():
    global _ICON
    if _ICON is not None:
        return _ICON
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(_render(size))
    _ICON = icon
    return icon


def _render(size):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size
    f = s / 100.0

    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#3B82F6"))
    grad.setColorAt(1.0, QColor("#1E4FD8"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(4 * f, 4 * f, 92 * f, 92 * f), 22 * f, 22 * f)
    p.fillPath(path, grad)

    p.setPen(QPen(QColor(255, 255, 255, 240), max(1.6, 7.0 * f), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    L = 22 * f
    m = 24 * f
    p.drawLine(QPointF(m, m + L), QPointF(m, m))
    p.drawLine(QPointF(m, m), QPointF(m + L, m))
    p.drawLine(QPointF(s - m - L, m), QPointF(s - m, m))
    p.drawLine(QPointF(s - m, m), QPointF(s - m, m + L))
    p.drawLine(QPointF(m, s - m - L), QPointF(m, s - m))
    p.drawLine(QPointF(m, s - m), QPointF(m + L, s - m))
    p.drawLine(QPointF(s - m - L, s - m), QPointF(s - m, s - m))
    p.drawLine(QPointF(s - m, s - m), QPointF(s - m, s - m - L))

    p.setPen(QPen(QColor("#FF3B30"), max(1.2, 4.4 * f), Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(38 * f, 62 * f), QPointF(62 * f, 38 * f))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#FF3B30"))
    p.drawEllipse(QRectF(60 * f, 30 * f, 11 * f, 11 * f))

    if size >= 64:
        fnt = QFont("Microsoft YaHei UI")
        fnt.setPixelSize(int(20 * f))
        fnt.setBold(True)
        p.setFont(fnt)
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(QRectF(0, 66 * f, s, 24 * f), Qt.AlignCenter, "Pd")
    p.end()
    return pm
