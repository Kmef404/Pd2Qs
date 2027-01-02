import math

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QWidget

from ..config import CFG


class PinWindow(QWidget):
    closed = Signal(object)
    clearAllRequested = Signal()

    def __init__(self, image, dpr=1.0, pos=None, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.img = image
        self.dpr = dpr or 1.0
        self.scale = 1.0 / self.dpr
        self.angle = 0.0
        self.flip_h = False
        self.flip_v = False
        self.alpha = 1.0
        self.click_through = False
        self.text = ""
        self._dragging = False
        self._drag_off = QPoint()
        self._resizing = False
        self._resize_edge = None
        self._moved = False
        self._cache = None
        self._cache_size = QSize()
        self._cache_timer = QTimer(self)
        self._cache_timer.setSingleShot(True)
        self._cache_timer.timeout.connect(self._rebuild_cache)
        self._zoom_pending = 0.0
        self._zoom_fx = 0.5
        self._zoom_fy = 0.5
        self._zoom_gp = QPoint()
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.timeout.connect(self._apply_zoom)
        self.setWindowOpacity(1.0)
        self.setMouseTracking(True)
        avail = QGuiApplication.primaryScreen().availableGeometry()
        if (
            image.width() * self.scale > avail.width() * 0.86
            or image.height() * self.scale > avail.height() * 0.86
        ):
            self.scale = min(
                avail.width() * 0.86 / max(1, image.width()),
                avail.height() * 0.86 / max(1, image.height()),
            )
        self._apply_size()
        if pos is None:
            g = QGuiApplication.primaryScreen().availableGeometry()
            pos = QPoint(
                g.center().x() - self.width() // 2, g.center().y() - self.height() // 2
            )
        self.move(pos)
        self.setWindowTitle("贴图")

    def set_text(self, text):
        self.text = str(text or "")

    def copy_text(self):
        if not self.text:
            return False
        QApplication.clipboard().setText(self.text)
        return True

    def _base_size(self):
        return QSize(
            max(1, int(self.img.width() * self.scale)),
            max(1, int(self.img.height() * self.scale)),
        )

    def _rotated_size(self):
        b = self._base_size()
        if abs(self.angle % 360) < 0.01:
            return b
        rad = math.radians(self.angle)
        w = abs(b.width() * math.cos(rad)) + abs(b.height() * math.sin(rad))
        h = abs(b.width() * math.sin(rad)) + abs(b.height() * math.cos(rad))
        return QSize(max(1, int(w)), max(1, int(h)))

    def _apply_size(self):
        self.resize(self._rotated_size())

    def _min_scale(self):
        w = max(1, self.img.width())
        h = max(1, self.img.height())
        return max(0.02, 46.0 / w, 34.0 / h)

    def _max_scale(self):
        scr = self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return 1.0 / self.dpr
        av = scr.availableGeometry()
        s = min(
            av.width() * 0.98 / max(1, self.img.width()),
            av.height() * 0.98 / max(1, self.img.height()),
        )
        return max(0.05, s)

    def _rebuild_cache(self):
        if self.img.isNull():
            return
        b = self._base_size()
        if b.width() > 16000 or b.height() > 16000:
            return
        d = self.devicePixelRatioF() or 1.0
        w = max(1, int(b.width() * d))
        h = max(1, int(b.height() * d))
        pm = QPixmap.fromImage(self.img.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        pm.setDevicePixelRatio(d)
        self._cache = pm
        self._cache_size = b
        self.update()

    def _anchor_frac(self, pos):
        b = self._base_size()
        v = QPointF(pos) - QPointF(self.width() / 2.0, self.height() / 2.0)
        t = QTransform()
        t.rotate(-self.angle)
        v = t.map(v)
        if self.flip_h:
            v.setX(-v.x())
        if self.flip_v:
            v.setY(-v.y())
        fx = (v.x() + b.width() / 2.0) / max(1.0, b.width())
        fy = (v.y() + b.height() / 2.0) / max(1.0, b.height())
        return fx, fy

    def _window_pt(self, fx, fy):
        b = self._base_size()
        u = QPointF(fx * b.width() - b.width() / 2.0, fy * b.height() - b.height() / 2.0)
        if self.flip_h:
            u.setX(-u.x())
        if self.flip_v:
            u.setY(-u.y())
        t = QTransform()
        t.rotate(self.angle)
        v = t.map(u)
        return QPointF(self.width() / 2.0 + v.x(), self.height() / 2.0 + v.y())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.translate(self.rect().center())
        p.rotate(self.angle)
        b = self._base_size()
        p.scale(-1 if self.flip_h else 1, -1 if self.flip_v else 1)
        target = QRectF(-b.width() / 2, -b.height() / 2, b.width(), b.height())
        draw_cache = False
        if self._cache is not None:
            r = b.width() / max(1.0, float(self._cache_size.width()))
            if 0.5 <= r <= 1.6:
                draw_cache = True
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                p.drawPixmap(target, self._cache, QRectF(self._cache.rect()))
                if abs(r - 1.0) > 0.06 and not self._cache_timer.isActive():
                    self._cache_timer.start(110)
        if not draw_cache:
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(target, self.img)
            if not self._cache_timer.isActive():
                self._cache_timer.start(110)
        p.resetTransform()
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            edge = self._hit_edge(e.position().toPoint())
            if edge and not e.modifiers():
                self._resizing = True
                self._resize_edge = edge
                self._start_geo = QRect(self.geometry())
                self._start_pos = e.globalPosition().toPoint()
                return
            self._dragging = True
            self._moved = False
            self._drag_off = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            e.accept()
        elif e.button() == Qt.RightButton:
            self._menu(e.globalPosition().toPoint())

    def _hit_edge(self, pos):
        r = self.rect()
        e = 6
        near_r = pos.x() >= r.width() - e
        near_b = pos.y() >= r.height() - e
        if near_r and near_b:
            return "br"
        if near_r:
            return "r"
        if near_b:
            return "b"
        return None

    def mouseMoveEvent(self, e):
        if self._dragging:
            self.move(e.globalPosition().toPoint() - self._drag_off)
            self._moved = True
            return
        if self._resizing:
            d = e.globalPosition().toPoint() - self._start_pos
            g = QRect(self._start_geo)
            if "r" in self._resize_edge:
                g.setRight(max(g.left() + 20, g.right() + d.x()))
            if "b" in self._resize_edge:
                g.setBottom(max(g.top() + 20, g.bottom() + d.y()))
            if g.width() < 46 or g.height() < 34:
                return
            self.setGeometry(g)
            base = self.img.size()
            self.scale = g.width() / max(1, base.width())
            self.angle_cache_scale = self.scale
            self.update()
            return
        edge = self._hit_edge(e.position().toPoint())
        if edge == "br":
            self.setCursor(Qt.SizeFDiagCursor)
        elif edge in ("r", "b"):
            self.setCursor(Qt.SizeHorCursor if edge == "r" else Qt.SizeVerCursor)
        else:
            self.setCursor(Qt.OpenHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._dragging = False
            self._resizing = False
            if self._moved:
                self._keep_on_screen()
                self.update()

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.close()

    def _keep_on_screen(self):
        scr = self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return
        g = scr.availableGeometry()
        r = self.geometry()
        x = min(max(r.x(), g.left() - r.width() + 56), g.right() - 56)
        y = min(max(r.y(), g.top()), g.bottom() - 40)
        if x != r.x() or y != r.y():
            self.move(x, y)

    def wheelEvent(self, e):
        delta = e.angleDelta().y()
        if delta == 0:
            delta = e.pixelDelta().y() * 8
        if delta == 0:
            return
        steps = max(-3.0, min(3.0, delta / 120.0))
        if e.modifiers() & Qt.ControlModifier:
            center = self.frameGeometry().center()
            self.angle += 3.0 * steps
            self.angle = self.angle % 360
            self._apply_size()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
            self.update()
            return
        if e.modifiers() & Qt.ShiftModifier:
            self.alpha = max(0.15, min(1.0, self.alpha + 0.05 * steps))
            self.setWindowOpacity(self.alpha)
            return
        gp = self.mapToGlobal(e.position().toPoint())
        if self._zoom_pending <= 0.0:
            self._zoom_fx, self._zoom_fy = self._anchor_frac(e.position())
            self._zoom_gp = gp
        self._zoom_pending += steps
        if not self._zoom_timer.isActive():
            self._zoom_timer.start(8)

    def _apply_zoom(self):
        steps = self._zoom_pending
        self._zoom_pending = 0.0
        if abs(steps) < 1e-6:
            return
        old = self.scale
        self.scale = max(self._min_scale(), min(self._max_scale(), self.scale * (1.07 ** steps)))
        if abs(self.scale - old) < 1e-9:
            return
        self._apply_size()
        wp = self._window_pt(self._zoom_fx, self._zoom_fy)
        self.move(
            int(round(self._zoom_gp.x() - wp.x())),
            int(round(self._zoom_gp.y() - wp.y())),
        )
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        elif e.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.close()
        else:
            super().keyPressEvent(e)

    def _menu(self, gpos):
        m = QMenu(self)
        m.setStyleSheet(
            "QMenu{background:#232328;color:#e8e8ee;border:1px solid rgba(255,255,255,30);"
            "padding:4px;}QMenu::item{padding:5px 24px;}QMenu::item:selected{background:#2d6cff;}"
            "QMenu::separator{height:1px;background:rgba(255,255,255,25);margin:4px 6px;}"
        )
        a_copy = QAction("复制", m)
        a_copy.triggered.connect(self.copy_to_clipboard)
        m.addAction(a_copy)
        if self.text:
            a_txt = QAction("复制文字", m)
            a_txt.triggered.connect(self.copy_text)
            m.addAction(a_txt)
        a_save = QAction("另存为…", m)
        a_save.triggered.connect(self.save_as)
        m.addAction(a_save)
        m.addSeparator()
        a_rot_l = QAction("左转 90°", m)
        a_rot_l.triggered.connect(lambda: self.rotate_by(-90))
        a_rot_r = QAction("右转 90°", m)
        a_rot_r.triggered.connect(lambda: self.rotate_by(90))
        m.addAction(a_rot_l)
        m.addAction(a_rot_r)
        a_th = QAction("水平翻转", m)
        a_th.triggered.connect(self.flip_horizontal)
        m.addAction(a_th)
        a_tv = QAction("垂直翻转", m)
        a_tv.triggered.connect(self.flip_vertical)
        m.addAction(a_tv)
        a_fit = QAction("原始大小", m)
        a_fit.triggered.connect(self.reset_size)
        m.addAction(a_fit)
        m.addSeparator()
        sub = QMenu("透明度", m)
        for v in (25, 50, 75, 100):
            act = QAction("%d%%" % v, sub)
            act.triggered.connect(lambda _=False, x=v: self.set_alpha(x / 100.0))
            sub.addAction(act)
        m.addMenu(sub)
        a_ct = QAction("鼠标穿透", m)
        a_ct.setCheckable(True)
        a_ct.setChecked(self.click_through)
        a_ct.triggered.connect(self.toggle_click_through)
        m.addAction(a_ct)
        m.addSeparator()
        a_all = QAction("清空屏幕上的贴图", m)
        a_all.triggered.connect(self.clearAllRequested.emit)
        m.addAction(a_all)
        a_close = QAction("关闭", m)
        a_close.triggered.connect(self.close)
        m.addAction(a_close)
        m.exec(gpos)

    def rotate_by(self, deg):
        self.angle = (self.angle + deg) % 360
        c = self.frameGeometry().center()
        self._apply_size()
        self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)
        self.update()

    def flip_horizontal(self):
        self.flip_h = not self.flip_h
        self.update()

    def flip_vertical(self):
        self.flip_v = not self.flip_v
        self.update()

    def reset_size(self):
        self.scale = 1.0 / self.dpr
        self.angle = 0.0
        self.flip_h = False
        self.flip_v = False
        c = self.frameGeometry().center()
        self._apply_size()
        self.move(c.x() - self.width() // 2, c.y() - self.height() // 2)
        self.update()

    def set_alpha(self, a):
        self.alpha = a
        self.setWindowOpacity(a)

    def toggle_click_through(self, on):
        self.click_through = on
        self.setAttribute(Qt.WA_TransparentForMouseEvents, on)
        self.repaint()

    def copy_to_clipboard(self):
        QApplication.clipboard().setImage(self.img)

    def save_as(self):
        from pathlib import Path

        d = Path(CFG.get("save_dir") or str(Path.home()))
        d.mkdir(parents=True, exist_ok=True)
        path, _ = QFileDialog.getSaveFileName(
            self, "保存贴图", str(d / "pin.png"), "PNG (*.png);;JPEG (*.jpg)"
        )
        if path:
            self.img.save(path)

    def closeEvent(self, e):
        self.closed.emit(self)
        super().closeEvent(e)
