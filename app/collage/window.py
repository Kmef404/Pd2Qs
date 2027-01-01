import math
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QImage,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import (
    QApplication,
    QColorDialog,
    QFileDialog,
    QFrame,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStyle,
    QStyleOptionGraphicsItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_TITLE, CFG
from ..ui.icons import make_icon
from ..ui.settings import NoWheelSpinBox

HANDLE = 9.0
ROT_GAP = 34.0

STYLE = """
QMainWindow, QWidget#Root { background: #1b1b1f; }
QWidget#TopBar { background: #232329; border-bottom: 1px solid #303038; }
QToolButton { border: none; border-radius: 5px; padding: 4px; }
QToolButton:hover { background: rgba(255,255,255,26); }
QToolButton:checked { background: #2d6cff; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 5px 12px; }
QPushButton:hover { background: #34343e; }
QPushButton#Primary { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Primary:hover { background: #3f7bff; }
QFrame#Sep { background: #3a3a44; }
QLabel#Zoom { color: #9a9aa5; font-size: 11px; }

QLabel { color: #d8d8e0; }
QSpinBox { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 5px; padding: 2px 4px; }
QGraphicsView { border: none; }
QRubberBand { background: rgba(45,108,255,46); border: 1px solid #2d6cff; }
"""

CURSORS = {
    "tl": Qt.SizeFDiagCursor,
    "br": Qt.SizeFDiagCursor,
    "tr": Qt.SizeBDiagCursor,
    "bl": Qt.SizeBDiagCursor,
    "t": Qt.SizeVerCursor,
    "b": Qt.SizeVerCursor,
    "l": Qt.SizeHorCursor,
    "r": Qt.SizeHorCursor,
}


class CanvasItem(QGraphicsPixmapItem):
    def __init__(self, pm):
        super().__init__(pm)
        self.setFlags(
            QGraphicsItem.ItemIsSelectable
            | QGraphicsItem.ItemIsMovable
            | QGraphicsItem.ItemSendsGeometryChanges
        )
        self.setAcceptHoverEvents(True)
        self.setTransformationMode(Qt.SmoothTransformation)
        self.setTransformOriginPoint(QPointF(pm.width() / 2.0, pm.height() / 2.0))
        self.win = None
        self._mode = None
        self._press_scene = None
        self._press_sxy = (1.0, 1.0)
        self._press_angle = 0.0
        self._press_rot = 0.0
        self._cropping = False
        self._crop = None

    def _sxy(self):
        t = self.transform()
        sx = t.m11() if abs(t.m11()) > 1e-4 else 0.02
        sy = t.m22() if abs(t.m22()) > 1e-4 else 0.02
        return sx, sy

    def _set_sxy(self, sx, sy):
        if abs(sx) < 0.02:
            sx = 0.02 if sx >= 0 else -0.02
        if abs(sy) < 0.02:
            sy = 0.02 if sy >= 0 else -0.02
        sx = math.copysign(min(30.0, abs(sx)), sx)
        sy = math.copysign(min(30.0, abs(sy)), sy)
        self.setTransform(QTransform().scale(sx, sy))

    def _s(self):
        sx, sy = self._sxy()
        return max(0.02, max(abs(sx), abs(sy)))

    def _rect(self):
        if self._cropping and self._crop is not None:
            return QRectF(self._crop)
        return QRectF(0, 0, self.pixmap().width(), self.pixmap().height())

    def boundingRect(self):
        r = super().boundingRect()
        pad = (HANDLE * 3 + ROT_GAP * 1.6) / self._s()
        return r.adjusted(-pad, -pad, pad, pad)

    def _band(self, rect=None):
        hs = HANDLE / self._s()
        r = rect if rect is not None else QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        return min(hs * 2.3, max(6.0 / self._s(), min(r.width(), r.height()) / 3.0))

    def shape(self):
        path = QPainterPath()
        r = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        band = self._band(r)
        path.addRect(r.adjusted(-band, -band, band, band))
        if not self._cropping:
            hs = HANDLE / self._s()
            rh = self._rot_handle()
            path.addEllipse(rh, hs * 2.0, hs * 2.0)
        return path

    def _handles(self):
        r = self._rect()
        return {
            "tl": r.topLeft(),
            "t": QPointF(r.center().x(), r.top()),
            "tr": r.topRight(),
            "l": QPointF(r.left(), r.center().y()),
            "r": QPointF(r.right(), r.center().y()),
            "bl": r.bottomLeft(),
            "b": QPointF(r.center().x(), r.bottom()),
            "br": r.bottomRight(),
        }

    def _rot_handle(self):
        r = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        return QPointF(r.center().x(), r.top() - ROT_GAP / self._s())

    def paint(self, p, option, widget=None):
        opt = QStyleOptionGraphicsItem(option)
        opt.state &= ~QStyle.State_Selected
        super().paint(p, opt, widget)
        if not self.isSelected():
            return
        p.save()
        hs = HANDLE / self._s()
        if self._cropping:
            self._paint_crop(p, hs)
            p.restore()
            return
        p.setPen(QPen(QColor(45, 108, 255), 1.6 / self._s()))
        p.setBrush(Qt.NoBrush)
        rect = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        p.drawRect(rect)
        rh = self._rot_handle()
        p.setPen(QPen(QColor(45, 108, 255), 1.3 / self._s(), Qt.DashLine))
        p.drawLine(QPointF(rect.center().x(), rect.top()), QPointF(rh.x(), rh.y() + hs * 1.35))
        p.setBrush(QColor(255, 255, 255))
        p.setPen(QPen(QColor(45, 108, 255), 1.4 / self._s()))
        for pt in self._handles().values():
            p.drawRect(QRectF(pt.x() - hs / 2, pt.y() - hs / 2, hs, hs))
        rr = hs * 1.65
        p.setBrush(QColor(255, 255, 255))
        p.setPen(QPen(QColor(45, 108, 255), 2.0 / self._s()))
        p.drawEllipse(rh, rr, rr)
        ar = rr * 0.56
        arc = QRectF(rh.x() - ar, rh.y() - ar, ar * 2.0, ar * 2.0)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(45, 108, 255), 2.0 / self._s()))
        p.drawArc(arc, 105 * 16, 285 * 16)
        ang = math.radians(30.0)
        px = rh.x() + ar * math.cos(ang)
        py = rh.y() - ar * math.sin(ang)
        ex = -math.sin(ang)
        ey = -math.cos(ang)
        nx = -ey
        ny = ex
        tip = QPointF(px + ex * ar * 0.75, py + ey * ar * 0.75)
        b1 = QPointF(px - ex * ar * 0.10 + nx * ar * 0.55, py - ey * ar * 0.10 + ny * ar * 0.55)
        b2 = QPointF(px - ex * ar * 0.10 - nx * ar * 0.55, py - ey * ar * 0.10 - ny * ar * 0.55)
        path = QPainterPath(tip)
        path.lineTo(b1)
        path.lineTo(b2)
        path.closeSubpath()
        p.setBrush(QColor(45, 108, 255))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        p.restore()

    def _paint_crop(self, p, hs):
        full = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        r = self._crop
        if r is None or r.width() < 1 or r.height() < 1:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 170), 1.4 / self._s(), Qt.DashLine))
            p.drawRect(full.adjusted(1 / self._s(), 1 / self._s(), -1 / self._s(), -1 / self._s()))
            return
        r = QRectF(r)
        path = QPainterPath()
        path.addRect(full)
        inner = QPainterPath()
        inner.addRect(r)
        p.fillPath(path.subtracted(inner), QColor(0, 0, 0, 130))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 1.6 / self._s()))
        p.drawRect(r)
        p.setPen(QPen(QColor(255, 255, 255, 70), 1.0 / self._s()))
        for i in (1, 2):
            x = r.left() + r.width() * i / 3.0
            y = r.top() + r.height() * i / 3.0
            p.drawLine(QPointF(x, r.top()), QPointF(x, r.bottom()))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
        p.setPen(QPen(QColor(255, 255, 255), 2.6 / self._s()))
        arm = min(min(r.width(), r.height()) * 0.18, 26.0 / self._s())
        for cx, cy, dx, dy in (
            (r.left(), r.top(), -1, -1),
            (r.right(), r.top(), 1, -1),
            (r.left(), r.bottom(), -1, 1),
            (r.right(), r.bottom(), 1, 1),
        ):
            p.drawLine(QPointF(cx, cy), QPointF(cx + arm * dx, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + arm * dy))

    def _hit(self, pos):
        hs = HANDLE / self._s()
        if self._cropping:
            return None
        rect = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        if (pos - self._rot_handle()).manhattanLength() <= hs * 1.9:
            return "rot"
        band = self._band(rect)
        in_x = rect.left() - band <= pos.x() <= rect.right() + band
        in_y = rect.top() - band <= pos.y() <= rect.bottom() + band
        near_l = abs(pos.x() - rect.left()) <= band and in_y
        near_r = abs(pos.x() - rect.right()) <= band and in_y
        near_t = abs(pos.y() - rect.top()) <= band and in_x
        near_b = abs(pos.y() - rect.bottom()) <= band and in_x
        if near_l and near_t:
            return "tl"
        if near_r and near_t:
            return "tr"
        if near_l and near_b:
            return "bl"
        if near_r and near_b:
            return "br"
        if near_l:
            return "l"
        if near_r:
            return "r"
        if near_t:
            return "t"
        if near_b:
            return "b"
        if rect.contains(pos):
            return "move"
        return None

    def hoverMoveEvent(self, e):
        if self._cropping:
            self.setCursor(Qt.CrossCursor)
            super().hoverMoveEvent(e)
            return
        key = self._hit(e.pos())
        base = key.split(":")[-1] if key else None
        if base in CURSORS:
            self.setCursor(CURSORS[base])
        elif key == "rot":
            self.setCursor(Qt.CrossCursor)
        elif key in ("move", "crop:move"):
            self.setCursor(Qt.SizeAllCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        super().hoverMoveEvent(e)

    def _anchor_for(self, name):
        r = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        return {
            "tl": r.bottomRight(),
            "tr": r.bottomLeft(),
            "bl": r.topRight(),
            "br": r.topLeft(),
            "t": QPointF(r.center().x(), r.bottom()),
            "b": QPointF(r.center().x(), r.top()),
            "l": QPointF(r.right(), r.center().y()),
            "r": QPointF(r.left(), r.center().y()),
        }.get(name, r.center())

    def _set_sxy_keep(self, sx, sy, name):
        r = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
        c = r.center()
        self.setTransformOriginPoint(c)
        rt = QTransform()
        rt.rotate(self.rotation())
        u = c + rt.map(self._anchor_for(name) - c)
        t0 = self.transform()
        self._set_sxy(sx, sy)
        t1 = self.transform()
        self.setPos(self.pos() + (t0.map(u) - t1.map(u)))

    def scale_at(self, scene_pt, factor, clamp=True):
        q = self.mapFromScene(scene_pt)
        sx, sy = self._sxy()
        self._set_sxy(sx * factor, sy * factor)
        after = self.mapToScene(q)
        d = scene_pt - after
        self.setPos(self.pos() + d)
        if clamp:
            self.clamp_to_canvas()

    def clamp_to_canvas(self):
        win = self.win
        if win is None:
            return
        cw = float(win.canvas_w)
        ch = float(win.canvas_h)
        r = self.mapRectToScene(QRectF(0, 0, self.pixmap().width(), self.pixmap().height()))
        dx = 0.0
        dy = 0.0
        if r.width() <= cw:
            if r.left() < 0:
                dx = -r.left()
            elif r.right() > cw:
                dx = cw - r.right()
        elif r.left() > 0:
            dx = -r.left()
        elif r.right() < cw:
            dx = cw - r.right()
        if r.height() <= ch:
            if r.top() < 0:
                dy = -r.top()
            elif r.bottom() > ch:
                dy = ch - r.bottom()
        elif r.top() > 0:
            dy = -r.top()
        elif r.bottom() < ch:
            dy = ch - r.bottom()
        if dx or dy:
            self.setPos(self.pos() + QPointF(dx, dy))

    def start_crop(self):
        self._cropping = True
        self._crop = None
        self.update()

    def end_crop(self):
        self._cropping = False
        self._crop = None
        self.update()

    def apply_crop(self):
        w = self.pixmap().width()
        h = self.pixmap().height()
        changed = False
        r = None
        if self._crop is not None:
            r = self._crop.toRect().intersected(QRect(0, 0, w, h))
        if r is not None and r.width() >= 2 and r.height() >= 2 and (r.width() < w or r.height() < h):
            p_keep = self.mapToScene(r.center())
            pm = self.pixmap().copy(r)
            self.prepareGeometryChange()
            self.setPixmap(pm)
            c2 = QRectF(0, 0, pm.width(), pm.height()).center()
            self.setTransformOriginPoint(c2)
            self.setPos(p_keep - self.transform().map(c2))
            self.clamp_to_canvas()
            changed = True
        self._cropping = False
        self._crop = None
        self.update()
        return changed

    def mousePressEvent(self, e):
        if self._cropping:
            if e.button() == Qt.LeftButton:
                self._mode = "cropnew"
                self._crop_start = self.mapFromScene(e.scenePos())
                self._crop = None
                self.update()
                e.accept()
                return
            e.accept()
            return
        key = self._hit(e.pos())
        if key and key != "move" and not self.isSelected():
            key = "move"
        if key and key != "move" and e.button() == Qt.LeftButton:
            self._mode = key
            self._press_scene = e.scenePos()
            self._press_sxy = self._sxy()
            self._press_angle = self.rotation()
            center = self.mapToScene(self.transformOriginPoint())
            self._press_rot = math.degrees(
                math.atan2(e.scenePos().y() - center.y(), e.scenePos().x() - center.x())
            )
            if key != "rot":
                t, ok = self.sceneTransform().inverted()
                self._inv0 = t if ok else QTransform()
            if self.win:
                self.win.begin_edit()
            e.accept()
            return
        self._mode = None
        if self.win:
            self.win.begin_edit()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._mode == "cropnew":
            cur = self.mapFromScene(e.scenePos())
            full = QRectF(0, 0, self.pixmap().width(), self.pixmap().height())
            r = QRectF(self._crop_start, cur).normalized().intersected(full)
            self._crop = r if r.width() >= 1 and r.height() >= 1 else None
            self.update()
            e.accept()
            return
        if self._mode and self._press_scene is not None:
            if self._mode == "rot":
                center = self.mapToScene(self.transformOriginPoint())
                ang = math.degrees(
                    math.atan2(e.scenePos().y() - center.y(), e.scenePos().x() - center.x())
                )
                self.setRotation(self._press_angle + (ang - self._press_rot))
                e.accept()
                return
            d = self._inv0.map(e.scenePos()) - self._inv0.map(self._press_scene)
            sx0, sy0 = self._press_sxy
            w = max(20.0, float(self.pixmap().width()))
            h = max(20.0, float(self.pixmap().height()))
            m = self._mode
            if m in ("l", "r"):
                sx = sx0 + (d.x() if m == "r" else -d.x()) / w
                self._set_sxy_keep(sx, sy0, m)
            elif m in ("t", "b"):
                sy = sy0 + (d.y() if m == "b" else -d.y()) / h
                self._set_sxy_keep(sx0, sy, m)
            else:
                gx = 1.0 if m in ("tr", "br") else -1.0
                gy = 1.0 if m in ("bl", "br") else -1.0
                k = 1.0 + (d.x() * gx / w + d.y() * gy / h) / 2.0
                self._set_sxy_keep(sx0 * k, sy0 * k, m)
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        m = self._mode
        self._mode = None
        self._press_scene = None
        if m == "cropnew":
            e.accept()
            return
        super().mouseReleaseEvent(e)
        self.clamp_to_canvas()
        if self.win:
            self.win.commit_edit()

    def wheelEvent(self, e):
        e.ignore()

    def contextMenuEvent(self, e):
        menu = QMenu()
        menu.setStyleSheet(
            "QMenu{background:#232328;color:#e8e8ee;border:1px solid rgba(255,255,255,30);"
            "padding:4px;}QMenu::item{padding:5px 24px;}QMenu::item:selected{background:#2d6cff;}"
        )
        for text, fn in (
            ("置顶", lambda: self._raise()),
            ("置底", lambda: self._lower()),
            ("旋转 +90°", lambda: self.rotate_by(90)),
            ("旋转 -90°", lambda: self.rotate_by(-90)),
            ("水平翻转", self._flip_h),
            ("垂直翻转", self._flip_v),
            ("重置", self._reset),
            ("删除", self._delete),
        ):
            a = QAction(text, menu)
            a.triggered.connect(self._wrap(fn))
            menu.addAction(a)
        menu.exec(e.screenPos())

    def _wrap(self, fn):
        def go():
            if self.win:
                self.win.begin_edit()
            fn()
            if self.win:
                self.win.commit_edit()

        return go

    def rotate_by(self, deg):
        self.setRotation(self.rotation() + deg)

    def _raise(self):
        mx = max([it.zValue() for it in self.scene().items() if isinstance(it, CanvasItem)] or [0])
        self.setZValue(mx + 1)

    def _lower(self):
        mn = min([it.zValue() for it in self.scene().items() if isinstance(it, CanvasItem)] or [0])
        self.setZValue(mn - 1)

    def _flip_h(self):
        t = self.transform()
        self.setTransform(QTransform().scale(-1, 1).multiply(t))

    def _flip_v(self):
        t = self.transform()
        self.setTransform(QTransform().scale(1, -1).multiply(t))

    def _reset(self):
        self.setTransform(QTransform())
        self.setRotation(0)
        self.setTransformOriginPoint(
            QPointF(self.pixmap().width() / 2.0, self.pixmap().height() / 2.0)
        )
        if self.win is not None:
            self.setPos(
                (self.win.canvas_w - self.pixmap().width()) / 2.0,
                (self.win.canvas_h - self.pixmap().height()) / 2.0,
            )
        self.clamp_to_canvas()

    def _delete(self):
        if self.scene():
            self.scene().removeItem(self)


class CanvasView(QGraphicsView):
    filesDropped = Signal(list)

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setAcceptDrops(True)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.win = None
        self._edit_item = None
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.timeout.connect(self._finish_wheel)

    def _finish_wheel(self):
        it = self._edit_item
        self._edit_item = None
        if it is not None and it.win is not None:
            it.win.commit_edit()

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor("#0f0f13"))
        w = self.win
        if w is None:
            return
        canvas = QRectF(0, 0, w.canvas_w, w.canvas_h)
        br = w.scene.backgroundBrush()
        bg = br.color() if br.style() != Qt.NoBrush else QColor("#ffffff")
        p.fillRect(canvas, bg)
        p.setBrush(Qt.NoBrush)
        shadow = QPen(QColor(0, 0, 0, 120))
        shadow.setWidthF(3.0)
        shadow.setCosmetic(True)
        p.setPen(shadow)
        p.drawRect(canvas.adjusted(-1.4, -1.4, 1.4, 1.4))
        line = QColor(58, 62, 78) if bg.lightness() > 140 else QColor(198, 202, 218)
        pen = QPen(line)
        pen.setWidthF(3.0)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.drawRect(canvas)
        s = self.transform().m11()
        arm = 18.0 / (abs(s) if abs(s) > 1e-6 else 1.0)
        wide = QPen(QColor(70, 130, 255))
        wide.setWidthF(2.2)
        wide.setCosmetic(True)
        p.setPen(wide)
        for cx, cy, dx, dy in (
            (canvas.left(), canvas.top(), 1, 1),
            (canvas.right(), canvas.top(), -1, 1),
            (canvas.left(), canvas.bottom(), 1, -1),
            (canvas.right(), canvas.bottom(), -1, -1),
        ):
            p.drawLine(QPointF(cx, cy), QPointF(cx + arm * dx, cy))
            p.drawLine(QPointF(cx, cy), QPointF(cx, cy + arm * dy))

    def _item_under(self, pos):
        it = self.itemAt(pos)
        if isinstance(it, CanvasItem):
            local = it.mapFromScene(self.mapToScene(pos))
            full = QRectF(0, 0, it.pixmap().width(), it.pixmap().height())
            if full.contains(local):
                return it
        sel = [i for i in self.scene().selectedItems() if isinstance(i, CanvasItem)]
        if len(sel) == 1:
            return sel[0]
        return None

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d == 0:
            d = e.pixelDelta().y() * 8
        if d == 0:
            e.accept()
            return
        it = self._item_under(e.position().toPoint())
        if it is None:
            e.accept()
            return
        p = self.mapToScene(e.position().toPoint())
        f = 1.07 ** (max(-360, min(360, d)) / 120.0)
        f = max(0.85, min(1.2, f))
        if it.win is not None and self._edit_item is None:
            it.win.begin_edit()
            self._edit_item = it
        if not it.isSelected():
            self.scene.clearSelection()
            it.setSelected(True)
        it.scale_at(p, f, clamp=False)
        if f < 1.0:
            it.clamp_to_canvas()
        self._edit_timer.start(420)
        e.accept()

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.filesDropped.emit(paths)
            e.acceptProposedAction()
            return
        super().dropEvent(e)


class CollageWindow(QMainWindow):
    def __init__(self, image=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("%s · 拼图" % APP_TITLE)
        self.setStyleSheet(STYLE)
        self.resize(1200, 800)
        self.scene = QGraphicsScene(self)
        self.canvas_w = 1600
        self.canvas_h = 1000
        if image is not None and not image.isNull():
            self.canvas_w = image.width()
            self.canvas_h = image.height()
        self.scene.setSceneRect(0, 0, self.canvas_w, self.canvas_h)
        self.scene.setBackgroundBrush(QColor("#ffffff"))
        self._undo = []
        self._redo = []
        self._pending = None
        self._cropping_item = None
        self._crop_z = None

        root = QWidget()
        root.setObjectName("Root")
        lay = QVBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setObjectName("TopBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 6, 10, 6)
        bl.setSpacing(4)

        def add(tip, icon, fn, check=False):
            b = QToolButton()
            b.setToolTip(tip)
            b.setIcon(make_icon(icon))
            b.setIconSize(QSize(20, 20))
            b.setFixedSize(QSize(30, 30))
            if check:
                b.setCheckable(True)
            b.clicked.connect(fn)
            bl.addWidget(b)
            return b

        def sep():
            f = QFrame()
            f.setObjectName("Sep")
            f.setFrameShape(QFrame.VLine)
            f.setFixedSize(1, 20)
            bl.addWidget(f)
            return f

        add("添加图片", "plus", self.add_files)
        add("粘贴 (Ctrl+V)", "pin", self.paste_image)
        add("删除选中 (Del)", "trash", self.delete_selected)
        sep()
        self.b_undo = add("撤销 (Ctrl+Z)", "undo", self.undo)
        self.b_redo = add("重做 (Ctrl+Y)", "redo", self.redo)
        self.b_reset = QPushButton("重置")
        self.b_reset.setToolTip("重置选中图片的缩放、旋转与翻转")
        self.b_reset.clicked.connect(self.reset_selected)
        bl.addWidget(self.b_reset)
        self.b_crop = add("裁剪选中图片（点一次进入裁剪，确定或取消后退出）", "crop", self.start_crop, True)
        sep()
        add("置顶", "front", lambda: self._z(+1))
        add("置底", "back", lambda: self._z(-1))
        bl.addWidget(QLabel("  画布"))
        self.w_spin = NoWheelSpinBox()
        self.w_spin.setFixedWidth(120)
        self.w_spin.setRange(64, 20000)
        self.w_spin.setValue(self.canvas_w)
        self.w_spin.setPrefix("W ")
        self.w_spin.valueChanged.connect(self.apply_canvas)
        bl.addWidget(self.w_spin)
        self.h_spin = NoWheelSpinBox()
        self.h_spin.setFixedWidth(120)
        self.h_spin.setRange(64, 20000)
        self.h_spin.setValue(self.canvas_h)
        self.h_spin.setPrefix("H ")
        self.h_spin.valueChanged.connect(self.apply_canvas)
        bl.addWidget(self.h_spin)
        add("背景色", "fill", self.pick_bg)
        bl.addStretch(1)
        self.b_crop_cancel = QPushButton("取消")
        self.b_crop_cancel.clicked.connect(self.cancel_crop)
        bl.addWidget(self.b_crop_cancel)
        self.b_crop_ok = QPushButton("确定")
        self.b_crop_ok.setObjectName("Primary")
        self.b_crop_ok.clicked.connect(self.apply_crop)
        bl.addWidget(self.b_crop_ok)
        self.b_crop_ok.hide()
        self.b_crop_cancel.hide()
        b_fit = QPushButton("适应窗口")
        b_fit.clicked.connect(self.fit_window)
        bl.addWidget(b_fit)
        b_exp = QPushButton("导出")
        b_exp.clicked.connect(self.export_image)
        bl.addWidget(b_exp)
        lay.addWidget(bar)

        self.view = CanvasView(self.scene)
        self.view.win = self
        self.view.filesDropped.connect(self.load_paths)
        self.scene.selectionChanged.connect(self._on_sel_changed)
        lay.addWidget(self.view, 1)
        self.setCentralWidget(root)

        if image is not None and not image.isNull():
            self.add_pixmap(QPixmap.fromImage(image), center=True)
        self.statusBar().showMessage(
            "拖入图片或 Ctrl+V 粘贴，边缘单向拉伸、四角等比缩放，图片上方箭头旋转，滚轮以鼠标为中心缩放选中的图片，右键更多操作"
        )
        self.fit_window()
        self._sync_undo()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self._cropping_item is not None:
            self.cancel_crop()
            return
        if e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
            return
        if e.matches(QKeySequence.Paste):
            self.paste_image()
            return
        if e.matches(QKeySequence.Copy):
            self.copy_to_clipboard()
            return
        if e.matches(QKeySequence.Undo):
            self.undo()
            return
        if e.matches(QKeySequence.Redo) or (
            e.key() == Qt.Key_Y and e.modifiers() & Qt.ControlModifier
        ):
            self.redo()
            return
        if e.matches(QKeySequence.SelectAll):
            for it in self.scene.items():
                if isinstance(it, CanvasItem):
                    it.setSelected(True)
            return
        super().keyPressEvent(e)

    def _items(self):
        return [it for it in self.scene.items() if isinstance(it, CanvasItem)]

    def _single_sel(self):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, CanvasItem)]
        return sel[0] if len(sel) == 1 else None

    def _state(self):
        out = []
        for it in self._items():
            out.append(
                {
                    "pm": it.pixmap(),
                    "pos": it.pos(),
                    "tf": it.transform(),
                    "rot": it.rotation(),
                    "z": it.zValue(),
                    "sel": it.isSelected(),
                }
            )
        return out

    def _sig_of(self, state):
        out = []
        for s in state:
            t = s["tf"]
            out.append(
                (
                    s["pm"].cacheKey(),
                    round(s["pos"].x(), 2),
                    round(s["pos"].y(), 2),
                    round(t.m11(), 4),
                    round(t.m22(), 4),
                    round(s["rot"], 2),
                    round(s["z"], 2),
                )
            )
        out.sort()
        return out

    def begin_edit(self):
        self._pending = self._state()

    def commit_edit(self):
        if self._pending is None:
            return
        before = self._pending
        self._pending = None
        if self._sig_of(before) == self._sig_of(self._state()):
            return
        self._undo.append(before)
        if len(self._undo) > 80:
            self._undo.pop(0)
        self._redo.clear()
        self._sync_undo()

    def _sync_undo(self):
        u = bool(self._undo)
        r = bool(self._redo)
        self.b_undo.setEnabled(u)
        self.b_redo.setEnabled(r)
        self.b_undo.setIcon(make_icon("undo", "#f2f2f7" if u else "#5e5e68"))
        self.b_redo.setIcon(make_icon("redo", "#f2f2f7" if r else "#5e5e68"))

    def _restore(self, state):
        for it in self._items():
            self.scene.removeItem(it)
        for s in state:
            it = CanvasItem(s["pm"])
            it.win = self
            it.setPos(s["pos"])
            it.setTransform(s["tf"])
            it.setRotation(s["rot"])
            it.setZValue(s["z"])
            self.scene.addItem(it)
            it.setSelected(bool(s["sel"]))

    def undo(self):
        if not self._undo:
            self.statusBar().showMessage("没有可撤销的操作")
            return
        self._redo.append(self._state())
        self._restore(self._undo.pop())
        self._sync_undo()
        self.statusBar().showMessage("已撤销")

    def redo(self):
        if not self._redo:
            self.statusBar().showMessage("没有可重做的操作")
            return
        self._undo.append(self._state())
        self._restore(self._redo.pop())
        self._sync_undo()
        self.statusBar().showMessage("已重做")

    def reset_selected(self):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, CanvasItem)]
        if not sel:
            self.statusBar().showMessage("先选中要重置的图片")
            return
        self.begin_edit()
        for it in sel:
            it._reset()
        self.commit_edit()
        self.statusBar().showMessage("已重置 %d 张图片" % len(sel))

    def start_crop(self):
        if self._cropping_item is not None:
            self.cancel_crop()
            return
        it = self._single_sel()
        if it is None:
            self.b_crop.setChecked(False)
            self.statusBar().showMessage("先选中一张图片再裁剪")
            return
        self.b_crop.setChecked(True)
        if self._cropping_item is not None and self._cropping_item is not it:
            self._cropping_item.end_crop()
        self._cropping_item = it
        self._crop_z = it.zValue()
        mx = max([i.zValue() for i in self._items()] or [0])
        if it.zValue() <= mx:
            self.begin_edit()
            it.setZValue(mx + 1)
            self.commit_edit()
        it.start_crop()
        self.b_crop_ok.show()
        self.b_crop_cancel.show()
        self.statusBar().showMessage("在图片上按住左键拖出要保留的范围，点确定应用，Esc 取消")

    def apply_crop(self):
        it = self._cropping_item
        if it is None:
            self.b_crop.setChecked(False)
            self.b_crop_ok.hide()
            self.b_crop_cancel.hide()
            return
        if getattr(it, "_crop", None) is None:
            self.b_crop_ok.show()
            self.b_crop_cancel.show()
            self.statusBar().showMessage("还没有框选范围，请在图片上按住左键拖出裁剪框")
            return
        self._cropping_item = None
        self._crop_z = None
        self.b_crop.setChecked(False)
        self.b_crop_ok.hide()
        self.b_crop_cancel.hide()
        self.begin_edit()
        ok = it.apply_crop()
        self.commit_edit()
        if ok:
            self.statusBar().showMessage("已裁剪")
        else:
            self.statusBar().showMessage("裁剪范围无效，已取消")

    def cancel_crop(self):
        it = self._cropping_item
        z = getattr(self, "_crop_z", None)
        if it is not None:
            it.end_crop()
            if z is not None:
                self.begin_edit()
                it.setZValue(z)
                self.commit_edit()
        self._cropping_item = None
        self._crop_z = None
        self.b_crop.setChecked(False)
        self.b_crop_ok.hide()
        self.b_crop_cancel.hide()
        self.statusBar().showMessage("已取消裁剪")

    def _on_sel_changed(self):
        it = self._cropping_item
        if it is not None and not it.isSelected():
            self.cancel_crop()

    def apply_canvas(self):
        self.canvas_w = self.w_spin.value()
        self.canvas_h = self.h_spin.value()
        self.scene.setSceneRect(0, 0, self.canvas_w, self.canvas_h)
        for it in self._items():
            it.clamp_to_canvas()

    def pick_bg(self):
        c = QColorDialog.getColor(self.scene.backgroundBrush().color(), self, "画布背景色")
        if c.isValid():
            self.scene.setBackgroundBrush(c)

    def add_pixmap(self, pm, center=True):
        if pm.isNull():
            return None
        self.begin_edit()
        it = CanvasItem(pm)
        it.win = self
        cw = float(self.canvas_w)
        ch = float(self.canvas_h)
        k = 1.0
        if pm.width() > 0 and pm.height() > 0:
            k = min(1.0, cw / float(pm.width()), ch / float(pm.height()))
        if k < 1.0:
            it._set_sxy(k, k)
        w = pm.width() * k
        h = pm.height() * k
        if center:
            it.setPos((cw - w) / 2.0, (ch - h) / 2.0)
        mx = max([i.zValue() for i in self._items()] or [0])
        it.setZValue(mx + 1)
        self.scene.addItem(it)
        it.clamp_to_canvas()
        self.scene.clearSelection()
        it.setSelected(True)
        self.commit_edit()
        return it

    def add_files(self):
        d = CFG.get("save_dir") or str(Path.home())
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择图片", d,
            "图片 (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.tif *.tiff)"
        )
        if paths:
            self.load_paths(paths)

    def load_paths(self, paths):
        n = 0
        for p in paths:
            img = QImage(p)
            if img.isNull():
                continue
            self.add_pixmap(QPixmap.fromImage(img), center=True)
            n += 1
        if n:
            self.statusBar().showMessage("已添加 %d 张图片" % n)

    def paste_image(self):
        cb = QApplication.clipboard()
        if cb.mimeData().hasUrls():
            paths = [u.toLocalFile() for u in cb.mimeData().urls() if u.isLocalFile()]
            if paths:
                self.load_paths(paths)
                return
        img = cb.image()
        if img.isNull():
            cb2 = cb.text()
            if cb2 and Path(cb2).exists():
                self.load_paths([cb2])
            return
        self.add_pixmap(QPixmap.fromImage(img), center=True)

    def delete_selected(self):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, CanvasItem)]
        if not sel:
            return
        self.begin_edit()
        for it in sel:
            self.scene.removeItem(it)
        self.commit_edit()

    def rotate_sel(self):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, CanvasItem)]
        if not sel:
            return
        self.begin_edit()
        for it in sel:
            it.rotate_by(90)
        self.commit_edit()

    def _z(self, direction):
        sel = [i for i in self.scene.selectedItems() if isinstance(i, CanvasItem)]
        if not sel:
            return
        self.begin_edit()
        all_z = [i.zValue() for i in self._items()]
        if direction > 0:
            base = max(all_z) + 1
            for i, it in enumerate(sel):
                it.setZValue(base + i)
        else:
            base = min(all_z) - 1
            for i, it in enumerate(sel):
                it.setZValue(base - i)
        self.commit_edit()

    def copy_to_clipboard(self):
        img = self.render_canvas()
        QApplication.clipboard().setImage(img)

    def render_canvas(self, scale=1.0):
        self.scene.clearSelection()
        w = int(self.canvas_w * scale)
        h = int(self.canvas_h * scale)
        img = QImage(w, h, QImage.Format_RGBA8888)
        bg = self.scene.backgroundBrush().color()
        img.fill(bg if bg.alpha() > 0 else QColor(255, 255, 255))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        src = QRectF(0, 0, self.canvas_w, self.canvas_h)
        self.scene.render(p, QRectF(0, 0, w, h), src)
        p.end()
        return img

    def export_image(self):
        img = self.render_canvas()
        d = Path(CFG.get("save_dir") or str(Path.home()))
        d.mkdir(parents=True, exist_ok=True)
        path, ext = QFileDialog.getSaveFileName(
            self, "导出拼图", str(d / "拼图.png"), "PNG (*.png);;JPEG (*.jpg)"
        )
        if not path:
            return
        if img.save(path):
            self.statusBar().showMessage("已导出：%s" % path)
        else:
            QMessageBox.warning(self, "导出失败", "无法写入文件")

    def fit_window(self):
        r = self.scene.sceneRect()
        if not r.isEmpty():
            m = 46.0
            self.view.fitInView(r.adjusted(-m, -m, m, m), Qt.KeepAspectRatio)
            self.view.centerOn(r.center())

    def showEvent(self, e):
        super().showEvent(e)
        self.fit_window()
