import math

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QToolButton, QWidget

from ..config import CFG
from .icons import make_icon

BALL = 56
THIN = 10
LONG = 86

MENU_ITEMS = [
    ("settings", "settings", "设置"),
    ("record_region", "record", "录屏框选"),
    ("collage", "collage", "拼图"),
    ("gif", "gif", "GIF 框选"),
    ("translate", "trans", "翻译"),
    ("shot", "rect", "截图"),
    ("longshot", "longshot", "截长图"),
]


class RadialMenu(QWidget):
    picked = Signal(str)
    gone = Signal()

    def __init__(self, center, side=None, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.side = side
        self.radius = 112.0
        self.t = 0.0
        self.setFixedSize(300, 300)
        self.move(center.x() - 150, center.y() - 150)
        self.btns = []
        for key, icon, tip in MENU_ITEMS:
            b = QToolButton(self)
            b.setFixedSize(48, 48)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(make_icon(icon, "#dfe7ff", 24))
            b.setIconSize(QSize(22, 22))
            b.setStyleSheet(
                "QToolButton{background:#1c1c24;border:1px solid rgba(116,156,255,110);"
                "border-radius:24px;}"
                "QToolButton:hover{background:#2d6cff;border:1px solid #6d9bff;}"
                "QToolButton:pressed{background:#1f55d6;}"
            )
            b.clicked.connect(lambda _=False, k=key: self._choose(k))
            b.hide()
            self.btns.append(b)
        n = len(MENU_ITEMS)
        base = {"l": 0.0, "r": 180.0, "t": 90.0, "b": 270.0}.get(side, 0.0)
        spread = 236.0 if side else 320.0
        step = spread / max(1, n - 1)
        self.angs = [base - spread / 2.0 + i * step for i in range(n)]
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(300)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._on_anim)
        self.anim.finished.connect(self._after)

    def popup(self):
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.anim.start()

    def _on_anim(self, v):
        self.t = float(v)
        self.setWindowOpacity(max(0.0, min(1.0, self.t)))
        c = QPointF(self.width() / 2.0, self.height() / 2.0)
        r = self.radius * max(0.0, min(1.35, self.t))
        for b, a in zip(self.btns, self.angs):
            rad = math.radians(a)
            x = c.x() + r * math.cos(rad) - b.width() / 2.0
            y = c.y() + r * math.sin(rad) - b.height() / 2.0
            b.move(int(x), int(y))
            b.setVisible(self.t > 0.2)
        self.update()

    def _after(self):
        if self.t < 0.5:
            self.close()

    def _choose(self, key):
        self.picked.emit(key)
        self.close()

    def mousePressEvent(self, e):
        self.close()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.gone.emit()
        super().closeEvent(e)


class FloatingBall(QWidget):
    action = Signal(str)

    def __init__(self, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setWindowTitle("悬浮球")
        self.setCursor(Qt.PointingHandCursor)
        self.side = None
        self.center_pos = 0
        self.peek = 1.0
        self.hover = False
        self.dragging = False
        self.moved = False
        self.phase = 0.0
        self.menu = None
        self._press_gp = QPoint()
        self._press_off = QPoint()
        self._target = 1.0
        self.icon = make_icon("rect", "#ffffff", 22).pixmap(22, 22)
        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self._on_anim)
        self.anim.finished.connect(self._on_anim_done)
        self.sway = QTimer(self)
        self.sway.setInterval(45)
        self.sway.timeout.connect(self._sway_tick)
        self._restore()

    def _screen_geo(self):
        scr = self.screen() or QGuiApplication.primaryScreen()
        if scr is None:
            return QRect(0, 0, 1280, 720)
        return scr.availableGeometry()

    def _restore(self):
        g = self._screen_geo()
        side = CFG.get("ball_side") or ""
        if side in ("l", "r", "t", "b"):
            c = int(CFG.get("ball_center") or 0)
            limit = (g.bottom() - LONG) if side in ("l", "r") else (g.right() - LONG)
            lo = (g.top() if side in ("l", "r") else g.left()) + 8
            if c <= 0:
                c = (g.top() + g.height() // 2) if side in ("l", "r") else (g.left() + g.width() // 2)
            self.center_pos = max(lo, min(limit - 8, c))
            self.dock(side, self.center_pos)
            return
        pos = CFG.get("ball_pos") or None
        try:
            x, y = int(pos[0]), int(pos[1])
        except Exception:
            x = g.right() - BALL - 40
            y = g.top() + 120
        x = max(g.left(), min(g.right() - BALL, x))
        y = max(g.top(), min(g.bottom() - BALL, y))
        self.side = None
        self.peek = 1.0
        self.setGeometry(QRect(x, y, BALL, BALL))

    def _strip_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            y = max(g.top() + 6, min(g.bottom() - LONG - 6, c - LONG // 2))
            return QRect(g.left(), y, THIN, LONG)
        if self.side == "r":
            y = max(g.top() + 6, min(g.bottom() - LONG - 6, c - LONG // 2))
            return QRect(g.right() - THIN + 1, y, THIN, LONG)
        if self.side == "t":
            x = max(g.left() + 6, min(g.right() - LONG - 6, c - LONG // 2))
            return QRect(x, g.top(), LONG, THIN)
        if self.side == "b":
            x = max(g.left() + 6, min(g.right() - LONG - 6, c - LONG // 2))
            return QRect(x, g.bottom() - THIN + 1, LONG, THIN)
        return QRect(self.x(), self.y(), BALL, BALL)

    def _win_screen_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            return QRect(g.left(), c - 47, 90, 94)
        if self.side == "r":
            return QRect(g.right() - 89, c - 47, 90, 94)
        if self.side == "t":
            return QRect(c - 60, g.top(), 120, 118)
        if self.side == "b":
            return QRect(c - 64, g.bottom() - 142, 128, 143)
        return QRect(self.x(), self.y(), BALL, BALL)

    def _ball_screen_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            dx = int(-62 * (1.0 - self.peek))
            return QRect(g.left() + 10 + dx, c - 28, BALL, BALL)
        if self.side == "r":
            dx = int(62 * (1.0 - self.peek))
            return QRect(g.right() - 66 + dx, c - 28, BALL, BALL)
        if self.side == "t":
            dy = int(-60 * (1.0 - self.peek))
            sway = int(9 * math.sin(self.phase) * self.peek)
            return QRect(c - 28 + sway, g.top() + 54 + dy, BALL, BALL)
        if self.side == "b":
            dy = int(64 * (1.0 - self.peek))
            return QRect(c - 28, g.bottom() - 91 + dy, BALL, BALL)
        return QRect(self.x(), self.y(), BALL, BALL)

    def dock(self, side, center=None):
        self.side = side
        if center is not None:
            self.center_pos = int(center)
        self.sway.stop()
        self.phase = 0.0
        self.peek = 0.0
        self.setGeometry(self._strip_rect())
        CFG.update({"ball_side": side, "ball_center": self.center_pos, "ball_pos": None})
        self.update()

    def undock(self):
        r = self._ball_screen_rect()
        self.side = None
        self.peek = 1.0
        self.sway.stop()
        self.setGeometry(QRect(r.x(), r.y(), BALL, BALL))
        CFG.update({"ball_side": "", "ball_pos": [self.x(), self.y()]})
        self.update()

    def _animate_to(self, target):
        self._target = target
        self.anim.stop()
        self.anim.setDuration(220 if target < 1.0 else 260)
        if self.side == "t" and target >= 1.0:
            self.anim.setDuration(520)
            self.anim.setEasingCurve(QEasingCurve.OutBounce)
        elif self.side == "b" and target >= 1.0:
            self.anim.setDuration(420)
            self.anim.setEasingCurve(QEasingCurve.OutBack)
        else:
            self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.setStartValue(float(self.peek))
        self.anim.setEndValue(float(target))
        self.anim.start()

    def _on_anim(self, v):
        self.peek = float(v)
        self.update()

    def _on_anim_done(self):
        if self._target <= 0.001:
            self.hover = False
            self.sway.stop()
            self.setGeometry(self._strip_rect())
            self.update()
        elif self.side == "t":
            self.sway.start()

    def _sway_tick(self):
        self.phase += 0.28
        if self.phase > 60.0:
            self.phase = 0.0
        self.update()

    def _peek_on(self):
        if not self.side or self.hover or self.dragging:
            return
        self.hover = True
        self.setGeometry(self._win_screen_rect())
        self._animate_to(1.0)
        self.raise_()

    def _peek_off(self):
        if not self.side or self.dragging:
            return
        self.hover = False
        self.sway.stop()
        self._animate_to(0.0)

    def enterEvent(self, e):
        self._peek_on()

    def leaveEvent(self, e):
        self._peek_off()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self.dragging = True
        self.moved = False
        self.sway.stop()
        self._press_gp = e.globalPosition().toPoint()
        self._press_off = self._press_gp - self.frameGeometry().topLeft()
        self._close_menu()

    def mouseMoveEvent(self, e):
        if not self.dragging:
            return
        gp = e.globalPosition().toPoint()
        if (gp - self._press_gp).manhattanLength() > 4:
            self.moved = True
        if self.moved:
            if self.side:
                self.peek = 1.0
            self.move(gp - self._press_off)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self.dragging = False
        if self.moved:
            self._after_drag()
            return
        self._toggle_menu()

    def _after_drag(self):
        g = self._screen_geo()
        c = self.frameGeometry().center()
        cands = [
            (c.x() - g.left(), "l"),
            (g.right() + 1 - c.x(), "r"),
            (c.y() - g.top(), "t"),
            (g.bottom() + 1 - c.y(), "b"),
        ]
        cands.sort(key=lambda x: x[0])
        dist, side = cands[0]
        if dist < 88:
            center = c.x() if side in ("t", "b") else c.y()
            self.peek = 1.0
            self.dock(side, center)
            return
        self.undock()

    def _toggle_menu(self):
        if self.menu is not None:
            self._close_menu()
            return
        rect = self._ball_screen_rect()
        m = RadialMenu(rect.center(), self.side)
        m.picked.connect(self._on_pick)
        m.gone.connect(self._menu_gone)
        self.menu = m
        m.popup()

    def _on_pick(self, key):
        self.action.emit(key)

    def _menu_gone(self):
        self.menu = None

    def _close_menu(self):
        m = self.menu
        self.menu = None
        if m is None:
            return
        try:
            m.close()
        except RuntimeError:
            pass

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        pos = self.pos()
        ball = self._ball_screen_rect().translated(-pos)
        if self.side:
            strip = self._strip_rect().translated(-pos)
            alpha = max(0.0, 1.0 - self.peek * 1.7)
            if alpha > 0.02:
                self._paint_strip(p, strip, alpha)
            if self.side == "t" and self.peek > 0.05:
                p.setPen(QPen(QColor(150, 190, 255, int(210 * self.peek)), 2))
                p.drawLine(
                    QPointF(strip.center().x(), strip.center().y()),
                    QPointF(ball.center().x(), ball.top() + 6),
                )
            if self.side == "b" and self.peek > 0.05:
                self._paint_base(p, strip, ball)
        self._paint_ball(p, ball, 1.0 if not self.side else max(0.0, min(1.0, self.peek * 1.15)))
        p.end()

    def _paint_strip(self, p, r, alpha):
        p.setOpacity(alpha)
        horizontal = r.width() > r.height()
        if horizontal:
            glow = QLinearGradient(QPointF(r.left(), r.top()), QPointF(r.right(), r.top()))
        else:
            glow = QLinearGradient(QPointF(r.left(), r.top()), QPointF(r.left(), r.bottom()))
        glow.setColorAt(0.0, QColor(120, 170, 255, 0))
        glow.setColorAt(0.45, QColor(140, 190, 255, 150))
        glow.setColorAt(0.5, QColor(236, 245, 255, 255))
        glow.setColorAt(0.55, QColor(140, 190, 255, 150))
        glow.setColorAt(1.0, QColor(120, 170, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawRoundedRect(QRectF(r), 5.0, 5.0)
        core = r.adjusted(3, 3, -3, -3) if horizontal else r.adjusted(3, 3, -3, -3)
        p.setBrush(QColor(245, 250, 255, 235))
        p.drawRoundedRect(QRectF(core), 2.0, 2.0)
        p.setOpacity(1.0)

    def _paint_base(self, p, strip, ball):
        a = max(0.0, min(1.0, self.peek))
        top = QRectF(
            ball.left() - 6,
            ball.bottom() - 10,
            ball.width() + 12,
            16,
        )
        bottom = QRectF(strip.left() + 6, strip.top() - 2, strip.width() - 12, 10)
        grad = QLinearGradient(QPointF(top.center()), QPointF(bottom.center()))
        grad.setColorAt(0.0, QColor(120, 175, 255, int(215 * a)))
        grad.setColorAt(0.55, QColor(52, 104, 220, int(210 * a)))
        grad.setColorAt(1.0, QColor(18, 34, 86, int(200 * a)))
        path = QPainterPath()
        path.moveTo(top.left(), top.center().y())
        path.lineTo(top.right(), top.center().y())
        path.lineTo(bottom.right(), bottom.center().y())
        path.lineTo(bottom.left(), bottom.center().y())
        path.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawPath(path)
        p.setPen(QPen(QColor(180, 212, 255, int(200 * a)), 1.4))
        p.drawLine(QPointF(top.left(), top.center().y()), QPointF(top.right(), top.center().y()))
        p.drawLine(QPointF(top.left(), top.center().y()), QPointF(bottom.left(), bottom.center().y()))
        p.drawLine(QPointF(top.right(), top.center().y()), QPointF(bottom.right(), bottom.center().y()))

    def _paint_ball(self, p, r, alpha):
        if alpha <= 0.02:
            return
        p.setOpacity(alpha)
        rect = QRectF(r)
        glow = QRadialGradient(rect.center(), rect.width() * 0.86)
        glow.setColorAt(0.66, QColor(94, 152, 255, 70))
        glow.setColorAt(0.86, QColor(94, 152, 255, 26))
        glow.setColorAt(1.0, QColor(94, 152, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(rect.adjusted(-9, -9, 9, 9))
        sphere = QRadialGradient(
            QPointF(rect.center().x() - rect.width() * 0.16, rect.center().y() - rect.height() * 0.22),
            rect.width() * 0.92,
        )
        sphere.setColorAt(0.0, QColor(112, 170, 255))
        sphere.setColorAt(0.45, QColor(48, 108, 248))
        sphere.setColorAt(1.0, QColor(16, 40, 118))
        p.setBrush(sphere)
        p.drawEllipse(rect)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 165), 1.6))
        p.drawEllipse(rect.adjusted(1.2, 1.2, -1.2, -1.2))
        p.setPen(QPen(QColor(255, 255, 255, 60), 1.0))
        p.drawEllipse(rect.adjusted(5, 5, -5, -5))
        pm = self.icon
        p.drawPixmap(
            int(rect.center().x() - pm.width() / 2),
            int(rect.center().y() - pm.height() / 2),
            pm,
        )
        p.setOpacity(1.0)
