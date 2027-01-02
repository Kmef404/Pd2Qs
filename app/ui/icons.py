import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

_CACHE = {}


def _pen(p, color, w=1.6, cap=Qt.RoundCap):
    pen = QPen(QColor(color))
    pen.setWidthF(w)
    pen.setCapStyle(cap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)


def _glyph(p, ch, color, x, y, h, bold=True):
    fnt = QFont("Microsoft YaHei UI")
    fnt.setPixelSize(max(8, int(round(float(h) * 1.42))))
    fnt.setBold(bold)
    path = QPainterPath()
    path.addText(0, 0, fnt, ch)
    br = path.boundingRect()
    if br.height() <= 0 or br.width() <= 0:
        return
    k = float(h) / br.height()
    p.save()
    p.translate(x, y)
    p.scale(k, k)
    p.translate(-br.left(), -br.top())
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path)
    p.restore()


def _draw(p, name, color, s):
    f = s / 20.0
    _pen(p, color, 1.7 * f)
    if name == "move":
        path = QPainterPath(QPointF(4.2 * f, 2.6 * f))
        path.lineTo(4.2 * f, 15.4 * f)
        path.lineTo(7.3 * f, 12.2 * f)
        path.lineTo(9.6 * f, 17.4 * f)
        path.lineTo(11.7 * f, 16.4 * f)
        path.lineTo(9.4 * f, 11.4 * f)
        path.lineTo(13.6 * f, 11.1 * f)
        path.closeSubpath()
        p.setPen(QPen(QColor(color), 1.1 * f))
        p.setBrush(QColor(color))
        p.drawPath(path)
        return
    if name == "rect":
        p.drawRect(QRectF(3.2 * f, 4.6 * f, 13.6 * f, 10.8 * f))
        return
    if name == "ellipse":
        p.drawEllipse(QRectF(3.0 * f, 4.6 * f, 14.0 * f, 10.8 * f))
        return
    if name == "arrow":
        p.drawLine(QPointF(4 * f, 16 * f), QPointF(14.4 * f, 5.6 * f))
        path = QPainterPath(QPointF(16.4 * f, 3.6 * f))
        path.lineTo(14.9 * f, 9.4 * f)
        path.lineTo(10.6 * f, 5.1 * f)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        return
    if name == "line":
        p.drawLine(QPointF(4 * f, 16 * f), QPointF(16 * f, 4 * f))
        return
    if name == "poly":
        path = QPainterPath(QPointF(3 * f, 14 * f))
        path.lineTo(7.6 * f, 7.4 * f)
        path.lineTo(12.2 * f, 12.4 * f)
        path.lineTo(17 * f, 5.4 * f)
        p.drawPath(path)
        return
    if name == "leaf":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        path = QPainterPath(QPointF(4.2 * f, 16.2 * f))
        path.lineTo(5.6 * f, 14.0 * f)
        n = 18
        for i in range(n + 1):
            a = -0.30 - 1.28 * i / float(n)
            path.lineTo(QPointF(4.2 * f + 13.6 * f * math.cos(a),
                                16.2 * f + 13.6 * f * math.sin(a)))
        path.lineTo(4.2 * f, 16.2 * f)
        path.closeSubpath()
        p.drawPath(path)
        return
    if name == "eraser":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        body = QPolygonF(
            [
                QPointF(3.8 * f, 13.2 * f),
                QPointF(10.6 * f, 3.8 * f),
                QPointF(16.6 * f, 7.8 * f),
                QPointF(9.8 * f, 17.2 * f),
            ]
        )
        p.drawPolygon(body)
        pen = QPen(QColor(28, 28, 32, 190))
        pen.setWidthF(1.5 * f)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(7.0 * f, 9.0 * f), QPointF(13.0 * f, 13.2 * f))
        pen2 = QPen(QColor(color))
        pen2.setWidthF(1.3 * f)
        pen2.setCapStyle(Qt.RoundCap)
        p.setPen(pen2)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(3.0 * f, 18.2 * f), QPointF(13.6 * f, 18.2 * f))
        return
    if name == "check":
        path = QPainterPath(QPointF(4.4 * f, 10.6 * f))
        path.lineTo(8.4 * f, 15.0 * f)
        path.lineTo(16.0 * f, 5.4 * f)
        pen = QPen(QColor(color))
        pen.setWidthF(2.2 * f)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        return
    if name == "pen":
        p.drawLine(QPointF(4.6 * f, 15.4 * f), QPointF(14.6 * f, 5.4 * f))
        p.drawLine(QPointF(12.4 * f, 3.6 * f), QPointF(16.4 * f, 7.6 * f))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        path = QPainterPath(QPointF(4.6 * f, 15.4 * f))
        path.lineTo(7.4 * f, 14.4 * f)
        path.lineTo(5.2 * f, 12.2 * f)
        path.closeSubpath()
        p.drawPath(path)
        return
    if name == "marker":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        path = QPainterPath(QPointF(5.4 * f, 17.0 * f))
        path.lineTo(14.0 * f, 8.4 * f)
        path.lineTo(11.6 * f, 6.0 * f)
        path.lineTo(3.0 * f, 14.6 * f)
        path.closeSubpath()
        p.drawPath(path)
        p.setPen(QPen(QColor(color), 1.4 * f))
        p.drawLine(QPointF(4.6 * f, 18.4 * f), QPointF(17.6 * f, 4.0 * f))
        return
    if name == "text":
        font = QFont("Segoe UI")
        font.setPixelSize(int(14 * f))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QPen(QColor(color)))
        p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "A")
        return
    if name == "number":
        p.drawEllipse(QRectF(3.4 * f, 3.4 * f, 13.2 * f, 13.2 * f))
        font = QFont("Segoe UI")
        font.setPixelSize(int(11 * f))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QPen(QColor(color)))
        p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "1")
        return
    if name == "mosaic":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for i in range(3):
            for j in range(3):
                if (i + j) % 2 == 0:
                    p.drawRect(QRectF((3.2 + i * 4.6) * f, (3.2 + j * 4.6) * f, 4.0 * f, 4.0 * f))
        return
    if name == "automosaic":
        p.drawEllipse(QRectF(2.6 * f, 2.6 * f, 14.8 * f, 14.8 * f))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for i in range(2):
            for j in range(2):
                if (i + j) % 2 == 0:
                    p.drawRect(QRectF((7.0 + i * 3.6) * f, (7.0 + j * 3.6) * f, 3.2 * f, 3.2 * f))
        return
    if name == "highlight":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(2.6 * f, 8.0 * f, 14.8 * f, 5.4 * f))
        return
    if name == "fill":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(3.6 * f, 4.2 * f, 12.8 * f, 11.6 * f))
        return
    if name == "picker":
        p.drawLine(QPointF(9.6 * f, 10.4 * f), QPointF(4.4 * f, 15.6 * f))
        p.drawLine(QPointF(4.0 * f, 16.0 * f), QPointF(3.4 * f, 17.2 * f))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(10.2 * f, 3.6 * f, 6.4 * f, 6.4 * f))
        return
    if name in ("undo", "redo"):
        mir = name == "redo"

        def X(v):
            return (20.0 - v) * f if mir else v * f

        def Y(v):
            return v * f

        _pen(p, color, 2.6 * f)
        path = QPainterPath(QPointF(X(5.0), Y(15.4)))
        path.lineTo(QPointF(X(11.4), Y(15.4)))
        path.cubicTo(QPointF(X(16.4), Y(15.4)), QPointF(X(16.4), Y(8.4)), QPointF(X(11.4), Y(8.4)))
        path.lineTo(QPointF(X(6.6), Y(8.4)))
        p.drawPath(path)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        head = QPainterPath(QPointF(X(2.6), Y(8.4)))
        head.lineTo(QPointF(X(7.0), Y(5.4)))
        head.lineTo(QPointF(X(7.0), Y(11.4)))
        head.closeSubpath()
        p.drawPath(head)
        return
    if name == "save":
        p.drawLine(QPointF(10 * f, 3.4 * f), QPointF(10 * f, 12.6 * f))
        path = QPainterPath(QPointF(6.0 * f, 8.6 * f))
        path.lineTo(10 * f, 12.6 * f)
        path.lineTo(14 * f, 8.6 * f)
        p.drawPath(path)
        p.drawLine(QPointF(3.6 * f, 16.6 * f), QPointF(16.4 * f, 16.6 * f))
        return
    if name == "copy":
        p.drawRect(QRectF(3.4 * f, 3.4 * f, 9.6 * f, 9.6 * f))
        p.drawRect(QRectF(7.0 * f, 7.0 * f, 9.6 * f, 9.6 * f))
        return
    if name == "pin":
        p.drawLine(QPointF(10 * f, 11.4 * f), QPointF(10 * f, 17.4 * f))
        path = QPainterPath(QPointF(6.0 * f, 3.4 * f))
        path.lineTo(14.0 * f, 3.4 * f)
        path.lineTo(12.4 * f, 6.6 * f)
        path.lineTo(12.4 * f, 11.0 * f)
        path.lineTo(15.0 * f, 11.0 * f)
        path.lineTo(5.0 * f, 11.0 * f)
        path.lineTo(7.6 * f, 11.0 * f)
        path.lineTo(7.6 * f, 6.6 * f)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.drawPath(path)
        return
    if name == "ocr":
        p.drawRect(QRectF(3.0 * f, 3.6 * f, 14.0 * f, 12.8 * f))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for i in range(3):
            p.drawRect(QRectF((5.4) * f, (7.0 + i * 2.8) * f, (9.0 - i * 2.0) * f, 1.3 * f))
        return
    if name == "retype":
        p.drawRect(QRectF(2.4 * f, 2.4 * f, 15.2 * f, 15.2 * f))
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(int(11.5 * f))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QPen(QColor(color)))
        p.drawText(QRectF(2.4 * f, 2.0 * f, 15.2 * f, 15.2 * f), Qt.AlignCenter, "改")
        return
    if name == "trans":
        f1 = QFont("Microsoft YaHei UI")
        f1.setPixelSize(int(round(s * 1.42)))
        f1.setBold(True)
        big = QPainterPath()
        big.addText(0, 0, f1, "文")
        br = big.boundingRect()
        if br.width() > 0 and br.height() > 0:
            k1 = (0.62 * s) / br.height()
            if br.width() * k1 > 0.68 * s:
                k1 = (0.68 * s) / br.width()
            w1 = br.width() * k1
            h1 = br.height() * k1
            p.save()
            p.translate((s - w1) / 2.0 - 0.07 * s, 0.10 * s)
            p.scale(k1, k1)
            p.translate(-br.left(), -br.top())
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawPath(big)
            p.restore()
            f2 = QFont("Microsoft YaHei UI")
            f2.setPixelSize(int(round(s * 0.62 * 1.42)))
            f2.setBold(True)
            sm = QPainterPath()
            sm.addText(0, 0, f2, "A")
            br2 = sm.boundingRect()
            if br2.width() > 0 and br2.height() > 0:
                k2 = (0.37 * s) / br2.height()
                w2 = br2.width() * k2
                h2 = br2.height() * k2
                p.save()
                p.translate(s - 0.09 * s - w2, s - 0.07 * s - h2)
                p.scale(k2, k2)
                p.translate(-br2.left(), -br2.top())
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                p.drawPath(sm)
                p.restore()
        return
    if name == "longshot":
        p.drawRect(QRectF(6.4 * f, 2.6 * f, 7.2 * f, 11.0 * f))
        p.drawLine(QPointF(10 * f, 12.4 * f), QPointF(10 * f, 17.6 * f))
        path = QPainterPath(QPointF(7.4 * f, 15.0 * f))
        path.lineTo(10 * f, 17.6 * f)
        path.lineTo(12.6 * f, 15.0 * f)
        p.drawPath(path)
        return
    if name == "pause":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(6.0 * f, 4.4 * f, 3.2 * f, 11.2 * f), 1.2 * f, 1.2 * f)
        p.drawRoundedRect(QRectF(11.0 * f, 4.4 * f, 3.2 * f, 11.2 * f), 1.2 * f, 1.2 * f)
        return
    if name == "play":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        path = QPainterPath(QPointF(6.6 * f, 4.2 * f))
        path.lineTo(15.4 * f, 10.0 * f)
        path.lineTo(6.6 * f, 15.8 * f)
        path.closeSubpath()
        p.drawPath(path)
        return
    if name == "stop":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(5.6 * f, 5.6 * f, 8.8 * f, 8.8 * f), 1.6 * f, 1.6 * f)
        return
    if name == "mic":
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(7.8 * f, 3.0 * f, 4.4 * f, 8.0 * f), 2.2 * f, 2.2 * f)
        _pen(p, color, 1.6 * f)
        path = QPainterPath(QPointF(4.6 * f, 9.4 * f))
        path.arcTo(QRectF(4.6 * f, 5.0 * f, 10.8 * f, 10.8 * f), 180, -180)
        p.drawPath(path)
        p.drawLine(QPointF(10.0 * f, 14.6 * f), QPointF(10.0 * f, 17.2 * f))
        return
    if name == "watermark":
        p.drawRect(QRectF(3.0 * f, 4.0 * f, 14.0 * f, 12.0 * f))
        _pen(p, color, 1.3 * f)
        for i, off in enumerate((5.2, 9.0, 12.8)):
            p.drawLine(QPointF(off * f - 1.6 * f, 13.6 * f), QPointF(off * f + 2.0 * f, 6.4 * f))
        return
    if name == "close":
        p.drawLine(QPointF(5.0 * f, 5.0 * f), QPointF(15.0 * f, 15.0 * f))
        p.drawLine(QPointF(15.0 * f, 5.0 * f), QPointF(5.0 * f, 15.0 * f))
        return
    if name == "minimize":
        p.drawLine(QPointF(4.6 * f, 11.0 * f), QPointF(15.4 * f, 11.0 * f))
        return
    if name == "maximize":
        p.drawRect(QRectF(5.0 * f, 5.0 * f, 10.0 * f, 10.0 * f))
        return
    if name == "restore":
        p.drawRect(QRectF(5.0 * f, 8.0 * f, 8.6 * f, 8.6 * f))
        p.drawLine(QPointF(7.4 * f, 5.4 * f), QPointF(16.0 * f, 5.4 * f))
        p.drawLine(QPointF(16.0 * f, 5.4 * f), QPointF(16.0 * f, 14.0 * f))
        return
    if name == "trash":
        p.drawLine(QPointF(4.4 * f, 6.4 * f), QPointF(15.6 * f, 6.4 * f))
        p.drawLine(QPointF(8.2 * f, 6.4 * f), QPointF(8.6 * f, 4.2 * f))
        p.drawLine(QPointF(8.6 * f, 4.2 * f), QPointF(11.4 * f, 4.2 * f))
        p.drawLine(QPointF(11.4 * f, 4.2 * f), QPointF(11.8 * f, 6.4 * f))
        p.drawLine(QPointF(6.0 * f, 6.4 * f), QPointF(6.8 * f, 16.0 * f))
        p.drawLine(QPointF(6.8 * f, 16.0 * f), QPointF(13.2 * f, 16.0 * f))
        p.drawLine(QPointF(13.2 * f, 16.0 * f), QPointF(14.0 * f, 6.4 * f))
        return
    if name == "record":
        p.drawEllipse(QRectF(4.0 * f, 4.0 * f, 12.0 * f, 12.0 * f))
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QRectF(7.0 * f, 7.0 * f, 6.0 * f, 6.0 * f))
        return
    if name == "collage":
        p.drawRect(QRectF(2.8 * f, 3.4 * f, 7.0 * f, 6.4 * f))
        p.drawRect(QRectF(10.6 * f, 3.4 * f, 6.6 * f, 10.4 * f))
        p.drawRect(QRectF(2.8 * f, 10.6 * f, 7.0 * f, 6.0 * f))
        return
    if name == "plus":
        p.drawLine(QPointF(10 * f, 4.6 * f), QPointF(10 * f, 15.4 * f))
        p.drawLine(QPointF(4.6 * f, 10 * f), QPointF(15.4 * f, 10 * f))
        return
    if name == "crop":
        p.drawLine(QPointF(3.4 * f, 6.4 * f), QPointF(13.6 * f, 6.4 * f))
        p.drawLine(QPointF(13.6 * f, 6.4 * f), QPointF(13.6 * f, 16.6 * f))
        p.drawLine(QPointF(6.4 * f, 3.4 * f), QPointF(6.4 * f, 13.6 * f))
        p.drawLine(QPointF(6.4 * f, 13.6 * f), QPointF(16.6 * f, 13.6 * f))
        return
    if name == "front":
        p.drawLine(QPointF(3.6 * f, 4.0 * f), QPointF(16.4 * f, 4.0 * f))
        p.drawLine(QPointF(10 * f, 17.0 * f), QPointF(10 * f, 7.4 * f))
        path = QPainterPath(QPointF(6.2 * f, 11.2 * f))
        path.lineTo(10 * f, 7.2 * f)
        path.lineTo(13.8 * f, 11.2 * f)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        return
    if name == "back":
        p.drawLine(QPointF(3.6 * f, 16.0 * f), QPointF(16.4 * f, 16.0 * f))
        p.drawLine(QPointF(10 * f, 3.0 * f), QPointF(10 * f, 12.6 * f))
        path = QPainterPath(QPointF(6.2 * f, 8.8 * f))
        path.lineTo(10 * f, 12.8 * f)
        path.lineTo(13.8 * f, 8.8 * f)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        return
    if name == "gif":
        p.setBrush(Qt.NoBrush)
        _pen(p, color, 1.5 * f)
        p.drawRoundedRect(QRectF(2.4 * f, 4.0 * f, 15.2 * f, 12.0 * f), 2.4 * f, 2.4 * f)
        font = QFont("Segoe UI")
        font.setPixelSize(int(6.6 * f))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QPen(QColor(color)))
        p.drawText(QRectF(2.4 * f, 3.6 * f, 15.2 * f, 12.4 * f), Qt.AlignCenter, "GIF")
        return
    if name == "settings":
        p.drawEllipse(QRectF(4.4 * f, 4.4 * f, 11.2 * f, 11.2 * f))
        p.drawEllipse(QRectF(8.0 * f, 8.0 * f, 4.0 * f, 4.0 * f))
        return
    if name == "book":
        path = QPainterPath(QPointF(10 * f, 5.8 * f))
        path.lineTo(3.8 * f, 4.2 * f)
        path.lineTo(3.8 * f, 15.4 * f)
        path.lineTo(10 * f, 17.2 * f)
        path.lineTo(16.2 * f, 15.4 * f)
        path.lineTo(16.2 * f, 4.2 * f)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(10 * f, 5.8 * f), QPointF(10 * f, 17.2 * f))
        return


    if name == "gear":
        cx, cy = 10.0 * f, 10.0 * f
        p.setBrush(Qt.NoBrush)
        for dx, dy in (
            (0.0, -1.0),
            (0.0, 1.0),
            (-1.0, 0.0),
            (1.0, 0.0),
            (0.71, -0.71),
            (-0.71, -0.71),
            (0.71, 0.71),
            (-0.71, 0.71),
        ):
            pen = QPen(QColor(color))
            pen.setWidthF(2.6 * f)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(
                QPointF(cx + dx * 3.9 * f, cy + dy * 3.9 * f),
                QPointF(cx + dx * 7.1 * f, cy + dy * 7.1 * f),
            )
        _pen(p, color, 1.9 * f)
        p.drawEllipse(QPointF(cx, cy), 4.6 * f, 4.6 * f)
        p.drawEllipse(QPointF(cx, cy), 1.7 * f, 1.7 * f)
        return
    if name == "camera":
        p.setBrush(Qt.NoBrush)
        _pen(p, color, 1.6 * f)
        p.drawRoundedRect(QRectF(2.4 * f, 6.2 * f, 15.2 * f, 10.2 * f), 2.2 * f, 2.2 * f)
        path = QPainterPath(QPointF(6.4 * f, 6.2 * f))
        path.lineTo(7.6 * f, 3.8 * f)
        path.lineTo(12.4 * f, 3.8 * f)
        path.lineTo(13.6 * f, 6.2 * f)
        p.drawPath(path)
        p.drawEllipse(QPointF(10.0 * f, 11.3 * f), 3.4 * f, 3.4 * f)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(14.6 * f, 8.5 * f), 0.85 * f, 0.85 * f)
        return
    if name == "vdouble":
        outer = QPainterPath()
        outer.setFillRule(Qt.OddEvenFill)
        outer.addRoundedRect(QRectF(3.0 * f, 1.8 * f, 14.0 * f, 16.4 * f), 1.4 * f, 1.4 * f)
        outer.addRoundedRect(QRectF(5.6 * f, 4.4 * f, 8.8 * f, 11.2 * f), 0.9 * f, 0.9 * f)
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(outer)
        pen = QPen(QColor(color))
        pen.setWidthF(1.9 * f)
        pen.setCapStyle(Qt.FlatCap)
        p.setPen(pen)
        p.drawLine(QPointF(10 * f, 6.4 * f), QPointF(10 * f, 13.6 * f))
        p.setPen(Qt.NoPen)
        top = QPainterPath(QPointF(10 * f, 5.0 * f))
        top.lineTo(QPointF(12.2 * f, 8.4 * f))
        top.lineTo(QPointF(7.8 * f, 8.4 * f))
        top.closeSubpath()
        p.drawPath(top)
        bot = QPainterPath(QPointF(10 * f, 15.0 * f))
        bot.lineTo(QPointF(12.2 * f, 11.6 * f))
        bot.lineTo(QPointF(7.8 * f, 11.6 * f))
        bot.closeSubpath()
        p.drawPath(bot)
        return
    if name == "moviecam":
        p.setBrush(Qt.NoBrush)
        _pen(p, color, 1.6 * f)
        p.drawRoundedRect(QRectF(2.4 * f, 7.6 * f, 9.2 * f, 9.6 * f), 2.4 * f, 2.4 * f)
        p.drawEllipse(QRectF(3.0 * f, 2.0 * f, 5.8 * f, 5.8 * f))
        p.drawEllipse(QRectF(8.6 * f, 3.4 * f, 4.0 * f, 4.0 * f))
        tri = QPainterPath(QPointF(11.9 * f, 12.4 * f))
        tri.lineTo(QPointF(18.2 * f, 7.4 * f))
        tri.lineTo(QPointF(18.2 * f, 17.4 * f))
        tri.closeSubpath()
        p.drawPath(tri)
        return
    if name == "blocks":
        u = 6.9 * f
        ox = 3.1 * f
        oy = 3.1 * f
        pieces = [
            [(0, 0), (2, 0), (1, 1)],
            [(0, 0), (1, 1), (0, 2)],
            [(2, 0), (2, 1), (1, 1)],
            [(1, 1), (2, 1), (1.5, 1.5)],
            [(1, 1), (1.5, 1.5), (1, 2), (0.5, 1.5)],
            [(1.5, 1.5), (2, 1), (2, 2), (1, 2)],
            [(0, 2), (0.5, 1.5), (1, 2)],
        ]
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        for pts in pieces:
            n = len(pts)
            cx = sum(v[0] for v in pts) / float(n)
            cy = sum(v[1] for v in pts) / float(n)
            poly = QPolygonF(
                [
                    QPointF(
                        ox + (cx + (v[0] - cx) * 0.72) * u,
                        oy + (cy + (v[1] - cy) * 0.72) * u,
                    )
                    for v in pts
                ]
            )
            p.drawPolygon(poly)
        return


def make_icon(name, color="#e9e9ec", size=20):
    key = (name, color, size)
    if key in _CACHE:
        return _CACHE[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    try:
        _draw(p, name, color, size)
    except Exception:
        pass
    p.end()
    icon = QIcon(pm)
    _CACHE[key] = icon
    return icon
