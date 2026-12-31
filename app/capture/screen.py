from dataclasses import dataclass

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter


@dataclass
class ScreenShot:
    name: str
    rect: QRect
    image: QImage
    dpr: float

    def physical_rect(self):
        return QRect(
            int(self.rect.x() * self.dpr),
            int(self.rect.y() * self.dpr),
            int(self.rect.width() * self.dpr),
            int(self.rect.height() * self.dpr),
        )


def capture_all():
    shots = []
    for scr in QGuiApplication.screens():
        pm = scr.grabWindow(0)
        if pm.isNull():
            continue
        img = pm.toImage().convertToFormat(QImage.Format_RGBA8888)
        img.setDevicePixelRatio(1.0)
        dpr = float(scr.devicePixelRatio()) or 1.0
        shots.append(ScreenShot(scr.name(), scr.geometry(), img, dpr))
    return shots


def virtual_rect(shots):
    if not shots:
        return QRect(0, 0, 1, 1)
    r = QRect(shots[0].rect)
    for s in shots[1:]:
        r = r.united(s.rect)
    return r


def primary_dpr(shots):
    if not shots:
        return 1.0
    screens = QGuiApplication.screens()
    for s in shots:
        for scr in screens:
            if scr.name() == s.name:
                if scr.geometry().intersects(s.rect):
                    return s.dpr
    return shots[0].dpr


def crop_logical(shots, logical_rect, target_dpr=None):
    logical_rect = QRect(logical_rect)
    if logical_rect.width() < 1 or logical_rect.height() < 1:
        return QImage()
    if target_dpr is None:
        best = None
        best_area = -1
        for s in shots:
            inter = logical_rect.intersected(s.rect)
            if inter.isEmpty():
                continue
            area = inter.width() * inter.height()
            if area > best_area:
                best_area = area
                best = s
        target_dpr = best.dpr if best else 1.0
    out_w = max(1, int(round(logical_rect.width() * target_dpr)))
    out_h = max(1, int(round(logical_rect.height() * target_dpr)))
    out = QImage(out_w, out_h, QImage.Format_RGBA8888)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform, True)
    for s in shots:
        inter = logical_rect.intersected(s.rect)
        if inter.isEmpty():
            continue
        sx = int(round((inter.x() - s.rect.x()) * s.dpr))
        sy = int(round((inter.y() - s.rect.y()) * s.dpr))
        sw = int(round(inter.width() * s.dpr))
        sh = int(round(inter.height() * s.dpr))
        sub = s.image.copy(sx, sy, sw, sh)
        if sub.isNull():
            continue
        dx = int(round((inter.x() - logical_rect.x()) * target_dpr))
        dy = int(round((inter.y() - logical_rect.y()) * target_dpr))
        dw = int(round(inter.width() * target_dpr))
        dh = int(round(inter.height() * target_dpr))
        p.drawImage(QRect(dx, dy, dw, dh), sub)
    p.end()
    return out
