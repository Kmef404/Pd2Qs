import math
import time

try:
    import ctypes

    def _left_down():
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000)

except Exception:

    def _left_down():
        return True

from PySide6.QtCore import (
    QElapsedTimer,
    QEvent,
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
    QBrush,
    QColor,
    QCursor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QMenu,
    QToolButton,
    QWidget,
)

from ..config import CFG
from .icons import make_icon

BALL = 56
THIN = 10
LONG = 86
IDLE = 16
HALO = 12
FREE = BALL + HALO * 2

MENU_BTN = 62
MENU_ICON = 38
RING_R = 124.0
ARC_R = 128.0
SPIN = 210.0

MENU_ITEMS = [
    ("settings", "gear", "设置", "#8b5cf6", "#5b2fd6"),
    ("record_region", "moviecam", "录屏框选", "#ff5f7e", "#d92752"),
    ("collage", "blocks", "拼图", "#ffa62b", "#e07b00"),
    ("gif", "gif", "GIF 框选", "#22c7b8", "#0a8f84"),
    ("translate", "trans", "翻译", "#3aa8ff", "#1267d8"),
    ("shot", "camera", "截图", "#4cd964", "#199a3c"),
    ("longshot", "vdouble", "截长图", "#d946ef", "#a21caf"),
]


class RadialMenu(QWidget):
    picked = Signal(str)
    gone = Signal()

    def __init__(self, center, base_deg=0.0, free=False, parent=None):
        super().__init__(
            parent,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.closing = False
        self.pending = None
        self.center = QPoint(center)
        self.base = float(base_deg)
        self.free = bool(free)
        self.btn = MENU_BTN
        self.radius = RING_R if self.free else ARC_R
        n = len(MENU_ITEMS)
        if self.free:
            self.angs = [-90.0 + i * (360.0 / n) for i in range(n)]
        else:
            spread = 180.0
            step = spread / max(1, n - 1)
            self.angs = [self.base - spread / 2.0 + i * step for i in range(n)]
        scr = QGuiApplication.screenAt(self.center) or QGuiApplication.primaryScreen()
        g = scr.availableGeometry() if scr is not None else QRect(0, 0, 1280, 720)
        b = self.btn / 2.0 + 8.0
        self.cx = float(self.center.x())
        self.cy = float(self.center.y())
        if self.free:
            R = RING_R
            if 2 * (R + b) > g.width():
                R = max(58.0, (g.width() - 2 * b) / 2.0)
            if 2 * (R + b) > g.height():
                R = max(58.0, min(R, (g.height() - 2 * b) / 2.0))
            self.radius = R
            self.cx = max(g.left() + R + b, min(g.right() - R - b, self.cx))
            self.cy = max(g.top() + R + b, min(g.bottom() - R - b, self.cy))
            self.start_ang = math.degrees(
                math.atan2(g.center().y() - self.cy, g.center().x() - self.cx)
            )
            self.delta = [(a - self.start_ang) % 360.0 for a in self.angs]
        else:
            R = ARC_R
            while R > 62.0 and 2 * (R + b) > g.height():
                R -= 4.0
            self.radius = R
            if abs(math.cos(math.radians(self.base))) > 0.5:
                lo = g.top() + R + b
                hi = g.bottom() - R - b
                if lo <= hi:
                    self.cy = max(lo, min(hi, self.cy))
            else:
                lo = g.left() + R + b
                hi = g.right() - R - b
                if lo <= hi:
                    self.cx = max(lo, min(hi, self.cx))
            self.delta = [((a - self.base + 180.0) % 360.0) - 180.0 for a in self.angs]
            self.start_ang = self.base
        pts = self._points(self.radius, 1.0)
        box = QRect(pts[0], pts[0])
        for q in pts[1:]:
            box = box.united(QRect(q, q))
        half = self.btn // 2 + 14
        box = box.adjusted(-half, -half, half, half)
        if box.width() > g.width():
            box.setWidth(g.width())
        if box.height() > g.height():
            box.setHeight(g.height())
        if box.left() < g.left():
            box.moveLeft(g.left())
        if box.right() > g.right():
            box.moveRight(g.right())
        if box.top() < g.top():
            box.moveTop(g.top())
        if box.bottom() > g.bottom():
            box.moveBottom(g.bottom())
        self.setGeometry(box)
        self.local = QPointF(self.cx - box.left(), self.cy - box.top())
        rad = self.btn // 2
        self.btns = []
        for key, icon, tip, c1, c2 in MENU_ITEMS:
            b = QToolButton(self)
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setIcon(make_icon(icon, "#ffffff", MENU_ICON + 6))
            b.setIconSize(QSize(MENU_ICON, MENU_ICON))
            hi1 = QColor(c1).lighter(112).name()
            hi2 = QColor(c2).lighter(112).name()
            b.setStyleSheet(
                "QToolButton{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 %s,stop:1 %s);"
                "border:2px solid rgba(255,255,255,190);border-radius:%dpx;}"
                "QToolButton:hover{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 %s,stop:1 %s);"
                "border:2px solid #ffffff;}"
                "QToolButton:pressed{border:2px solid rgba(255,255,255,120);}"
                % (c1, c2, rad, hi1, hi2)
            )
            eff = QGraphicsOpacityEffect(b)
            eff.setOpacity(0.0)
            b.setGraphicsEffect(eff)
            b.hide()
            b.clicked.connect(lambda _=False, k=key: self._choose(k))
            self.btns.append(b)
        self.timer = QTimer(self)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self._tick)
        self.watch = QTimer(self)
        self.watch.setInterval(28)
        self.watch.timeout.connect(self._check_clickaway)
        self._prev_down = False
        self.started = 0.0
        self.opening = True
        self.dur = 0.5
        self.t = 0.0

    def _points(self, radius, scale):
        pts = []
        for a in self.angs:
            r = math.radians(a)
            pts.append(
                QPoint(
                    int(round(self.cx + radius * scale * math.cos(r))),
                    int(round(self.cy + radius * scale * math.sin(r))),
                )
            )
        return pts

    def popup(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.opening = True
        self.closing = False
        self.started = time.monotonic()
        self.t = 0.0
        self.timer.start()
        self._prev_down = True
        self.watch.start()

    def _check_clickaway(self):
        if self.closing:
            if not _left_down():
                self.watch.stop()
            return
        down = _left_down()
        if down and not self._prev_down:
            if not self.geometry().contains(QCursor.pos()):
                self.retract()
        self._prev_down = down

    def retract(self):
        if self.closing:
            return
        self.closing = True
        self.opening = False
        self.started = time.monotonic()
        self.dur = 0.34
        self.t = 1.0
        self.timer.start()

    def _choose(self, key):
        if self.closing:
            return
        self.pending = None
        self.closing = True
        self.opening = False
        self.timer.stop()
        self.watch.stop()
        for b in self.btns:
            b.hide()
        self.hide()
        self.picked.emit(key)
        QTimer.singleShot(0, self.close)

    def _tick(self):
        el = time.monotonic() - self.started
        prog = min(1.0, el / self.dur)
        self.t = prog if self.opening else 1.0 - prog
        n = len(self.btns)
        gap = 0.02
        span = max(0.4, 1.0 - (n - 1) * gap)
        for i, b in enumerate(self.btns):
            delay = i * gap
            raw = (prog - delay) / span
            raw = max(0.0, min(1.0, raw))
            if not self.opening:
                raw = 1.0 - raw
            if raw <= 0.0:
                p = 0.0
            elif raw >= 1.0:
                p = 1.0
            else:
                p = raw
            out = min(1.0, p / 0.46)
            out = 1.0 - (1.0 - out) ** 2.0
            spin = max(0.0, min(1.0, (p - 0.34) / 0.66))
            spin = spin * spin * (3.0 - 2.0 * spin)
            ang = self.start_ang + self.delta[i] * spin
            r = self.radius * out * (1.0 - 0.075 * math.sin(math.pi * spin))
            a = math.radians(ang)
            x = self.local.x() + r * math.cos(a)
            y = self.local.y() + r * math.sin(a)
            size = int(round(self.btn * (0.42 + 0.58 * min(1.0, p / 0.86))))
            size = max(8, size)
            b.resize(size, size)
            b.move(int(round(x - size / 2.0)), int(round(y - size / 2.0)))
            b.setVisible(raw > 0.04)
            eff = b.graphicsEffect()
            if eff is not None:
                eff.setOpacity(min(1.0, raw * 2.2))
        self.update()
        if prog >= 1.0:
            self.timer.stop()
            if not self.opening:
                key = self.pending
                self.pending = None
                if key:
                    self.picked.emit(key)
                QTimer.singleShot(30, self.close)

    def mousePressEvent(self, e):
        self.retract()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.retract()
        else:
            super().keyPressEvent(e)

    def changeEvent(self, e):
        if e.type() == QEvent.WindowDeactivate and not self.closing:
            self.retract()
        super().changeEvent(e)

    def closeEvent(self, e):
        self.watch.stop()
        self.timer.stop()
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
        self.setAttribute(Qt.WA_NoSystemBackground, True)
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
        self._swallow = False
        self._target = 1.0
        self.anim = QVariantAnimation(self)
        self.anim.valueChanged.connect(self._on_anim)
        self.anim.finished.connect(self._on_anim_done)
        self.sway = QTimer(self)
        self.sway.setInterval(45)
        self.sway.setTimerType(Qt.PreciseTimer)
        self.sway.timeout.connect(self._sway_tick)
        self.clock = QElapsedTimer()
        self.out_timer = QTimer(self)
        self.out_timer.setSingleShot(True)
        self.out_timer.setInterval(170)
        self.out_timer.timeout.connect(self._check_hover)
        self.dragwatch = QTimer(self)
        self.dragwatch.setInterval(25)
        self.dragwatch.timeout.connect(self._watch_release)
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
            lo = (g.top() if side in ("l", "r") else g.left()) + 8
            hi = (g.bottom() - LONG) if side in ("l", "r") else (g.right() - LONG)
            if c <= 0:
                c = (g.top() + g.height() // 2) if side in ("l", "r") else (g.left() + g.width() // 2)
            self.center_pos = max(lo, min(hi - 8, c))
            self.dock(side, self.center_pos)
            return
        pos = CFG.get("ball_pos") or None
        try:
            x, y = int(pos[0]), int(pos[1])
        except Exception:
            x = g.right() - FREE - 28
            y = g.top() + 112
        x = max(g.left(), min(g.right() - FREE + 1, x))
        y = max(g.top(), min(g.bottom() - FREE + 1, y))
        self.side = None
        self.peek = 1.0
        self.setGeometry(QRect(x, y, FREE, FREE))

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

    def _idle_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            y = max(g.top() + 6, min(g.bottom() - LONG - 6, c - LONG // 2))
            return QRect(g.left(), y - 5, IDLE, LONG + 10)
        if self.side == "r":
            y = max(g.top() + 6, min(g.bottom() - LONG - 6, c - LONG // 2))
            return QRect(g.right() - IDLE + 1, y - 5, IDLE, LONG + 10)
        if self.side == "t":
            if self._top_mode() == "hang":
                return self._win_screen_rect()
            x = max(g.left() + 6, min(g.right() - LONG - 6, c - LONG // 2))
            return QRect(x - 5, g.top(), LONG + 10, IDLE)
        if self.side == "b":
            x = max(g.left() + 6, min(g.right() - LONG - 6, c - LONG // 2))
            return QRect(x - 5, g.bottom() - IDLE + 1, LONG + 10, IDLE)
        return QRect(self.x(), self.y(), BALL, BALL)

    def _win_screen_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            return QRect(g.left(), c - 52, 94, 104)
        if self.side == "r":
            return QRect(g.right() - 93, c - 52, 94, 104)
        if self.side == "t":
            return QRect(c - 62, g.top(), 124, 126)
        if self.side == "b":
            return QRect(c - 66, g.bottom() - 153, 132, 154)
        return QRect(self.x(), self.y(), BALL, BALL)

    def _ball_screen_rect(self):
        g = self._screen_geo()
        c = self.center_pos
        if self.side == "l":
            dx = int(-66 * (1.0 - self.peek))
            return QRect(g.left() + 13 + dx, c - 28, BALL, BALL)
        if self.side == "r":
            dx = int(66 * (1.0 - self.peek))
            return QRect(g.right() - 69 + dx, c - 28, BALL, BALL)
        if self.side == "t":
            dy = int(-64 * (1.0 - self.peek))
            if self._top_mode() == "hang":
                dx = 22.0 * math.sin(self.phase) * self.peek
                lng = 59.0
                ty = g.top() + 1.0 + math.sqrt(max(1.0, lng * lng - dx * dx)) - 10.0
                return QRect(c - 28 + int(round(dx)), int(round(ty)), BALL, BALL)
            sway = int(10.0 * math.sin(self.phase) * self.peek)
            return QRect(c - 28 + sway, g.top() + 60 + dy, BALL, BALL)
        if self.side == "b":
            dy = int(66 * (1.0 - self.peek))
            return QRect(c - 28, g.bottom() - 98 + dy, BALL, BALL)
        return QRect(self.x() + HALO, self.y() + HALO, BALL, BALL)

    def _top_mode(self):
        m = CFG.get("ball_top_style", "both") or "both"
        return m if m in ("strip", "hang", "both") else "both"

    def dock(self, side, center=None):
        self.side = side
        if center is not None:
            self.center_pos = int(center)
        self.sway.stop()
        self.phase = 0.0
        self.sway.setInterval(45)
        if side == "t" and self._top_mode() == "hang":
            self.peek = 1.0
            self.hover = True
            self.setGeometry(self._win_screen_rect())
            self.sway.setInterval(16)
            self.sway.start()
        else:
            self.peek = 0.0
            self.hover = False
            self.setGeometry(self._idle_rect())
        CFG.update({"ball_side": side, "ball_center": self.center_pos, "ball_pos": None})
        self.update()

    def refresh_top(self):
        if self.side == "t":
            self.dock("t", self.center_pos)

    def undock(self):
        r = self._ball_screen_rect()
        self.side = None
        self.peek = 1.0
        self.sway.stop()
        self.out_timer.stop()
        self.hover = False
        g = self._screen_geo()
        x = max(g.left(), min(g.right() - FREE + 1, r.x() - HALO))
        y = max(g.top(), min(g.bottom() - FREE + 1, r.y() - HALO))
        self.setGeometry(QRect(x, y, FREE, FREE))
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
            self.anim.setDuration(430)
            self.anim.setEasingCurve(QEasingCurve.OutQuart)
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
            self.sway.stop()
            self.setGeometry(self._idle_rect())
            self.update()
        elif self.side == "t":
            self.sway.start()

    def _sway_tick(self):
        if self.clock.isValid():
            ms = self.clock.restart()
        else:
            self.clock.start()
            ms = 16
        if ms > 60 or ms <= 0:
            ms = 16
        if self.side == "t" and self._top_mode() == "hang":
            self.phase += ms / 1000.0 * (2.0 * math.pi / 4.5)
        else:
            self.phase += 0.26
        if self.phase > 60.0:
            self.phase = 0.0
        self.update()

    def _peek_on(self):
        if not self.side or self.dragging or self.menu is not None:
            return
        if self.side == "t" and self._top_mode() == "hang":
            return
        self.out_timer.stop()
        if self.hover and self._target >= 1.0:
            return
        self.hover = True
        self.setGeometry(self._win_screen_rect())
        self._animate_to(1.0)
        self.raise_()

    def _peek_off(self):
        if not self.side or self.dragging or self.menu is not None:
            return
        if self.side == "t" and self._top_mode() == "hang":
            return
        self.out_timer.stop()
        if not self.hover:
            return
        self.hover = False
        self.sway.stop()
        self._animate_to(0.0)

    def _check_hover(self):
        if not self.side or self.dragging or self.menu is not None:
            return
        if self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            return
        self._peek_off()

    def enterEvent(self, e):
        self.out_timer.stop()
        self._peek_on()

    def leaveEvent(self, e):
        if self.anim.state() == QVariantAnimation.Running and self._target >= 1.0:
            self.out_timer.start()
            return
        self.out_timer.start()

    def mousePressEvent(self, e):
        if e.button() == Qt.RightButton:
            self._ball_menu(e.globalPosition().toPoint())
            return
        if e.button() != Qt.LeftButton:
            return
        self.dragging = True
        self.moved = False
        self.sway.stop()
        self.out_timer.stop()
        self._swallow = self.menu is not None
        self._close_menu()
        self._press_gp = e.globalPosition().toPoint()
        if self.side:
            self.peek = 1.0
            self.hover = True
            self.sway.stop()
            self.setGeometry(self._win_screen_rect())
        self._press_off = self._press_gp - self.frameGeometry().topLeft()
        self.dragwatch.start()
        self.update()

    def _ball_menu(self, gp):
        self._close_menu()
        m = QMenu(self)
        m.setStyleSheet(
            "QMenu{background:#232329;color:#e9e9f0;border:1px solid rgba(255,255,255,40);"
            "border-radius:8px;padding:5px;font-family:'Microsoft YaHei UI';font-size:12px;}"
            "QMenu::item{padding:6px 22px 6px 16px;border-radius:5px;}"
            "QMenu::item:selected{background:#2d6cff;color:#ffffff;}"
            "QMenu::separator{height:1px;background:rgba(255,255,255,35);margin:4px 8px;}"
        )
        a_main = m.addAction("打开主界面")
        a_close = m.addAction("关闭悬浮球")
        m.addSeparator()
        a_quit = m.addAction("退出")
        act = m.exec(gp)
        if act is None:
            return
        name = act.text()
        if name == a_main.text():
            self.action.emit("open_main")
        elif name == a_close.text():
            self.action.emit("close_ball")
        elif name == a_quit.text():
            self.action.emit("quit")

    def _pop_free(self):
        r = self._ball_screen_rect()
        self.side = None
        self.peek = 1.0
        self.hover = False
        g = self._screen_geo()
        x = max(g.left(), min(g.right() - FREE + 1, r.x() - HALO))
        y = max(g.top(), min(g.bottom() - FREE + 1, r.y() - HALO))
        self.setGeometry(QRect(x, y, FREE, FREE))
        self._press_off = self._press_gp - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if not self.dragging:
            return
        gp = e.globalPosition().toPoint()
        if (gp - self._press_gp).manhattanLength() > 4:
            if not self.moved and self.side:
                self._pop_free()
            self.moved = True
        self.move(gp - self._press_off)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self._finish_drag()

    def _finish_drag(self):
        if not self.dragging:
            return
        self.dragging = False
        self.dragwatch.stop()
        if self._swallow:
            self._swallow = False
            if not self.moved:
                return
        if self.moved:
            self._after_drag()
            return
        self._toggle_menu()

    def _watch_release(self):
        if not self.dragging:
            self.dragwatch.stop()
            return
        if _left_down():
            return
        self._finish_drag()

    def _after_drag(self):
        g = self._screen_geo()
        x = max(g.left(), min(g.right() - self.width() + 1, self.x()))
        y = max(g.top(), min(g.bottom() - self.height() + 1, self.y()))
        if x != self.x() or y != self.y():
            self.move(x, y)
        c = self._ball_screen_rect().center()
        cands = [
            (self.x() - g.left(), "l"),
            (g.right() - (self.x() + self.width()) + 1, "r"),
            (self.y() - g.top(), "t"),
            (g.bottom() - (self.y() + self.height()) + 1, "b"),
        ]
        cands.sort(key=lambda v: v[0])
        dist, side = cands[0]
        if dist <= 12:
            center = c.x() if side in ("t", "b") else c.y()
            self.peek = 1.0
            self.dock(side, center)
            return
        CFG["ball_side"] = ""
        CFG["ball_pos"] = [self.x(), self.y()]
        self.update()

    def _menu_base_deg(self):
        if self.side == "l":
            return 0.0
        if self.side == "r":
            return 180.0
        if self.side == "t":
            return 90.0
        if self.side == "b":
            return 270.0
        g = self._screen_geo()
        c = self._ball_screen_rect().center()
        dy = (g.center().y() - c.y()) or 1
        dx = (g.center().x() - c.x()) or 1
        return math.degrees(math.atan2(dy, dx))

    def _toggle_menu(self):
        if self.menu is not None:
            self._close_menu()
            return
        rect = self._ball_screen_rect()
        m = RadialMenu(rect.center(), self._menu_base_deg(), free=not self.side)
        m.picked.connect(self._on_pick)
        m.gone.connect(self._menu_gone)
        self.menu = m
        if self.side:
            self.sway.stop()
            self.setGeometry(self._win_screen_rect())
            self.hover = True
            self.peek = max(self.peek, 0.999)
            self.update()
        m.popup()

    def _on_pick(self, key):
        self.menu = None
        try:
            self.hide()
        except RuntimeError:
            pass
        self.action.emit(key)

    def _menu_gone(self):
        self.menu = None
        if self.side == "t" and self._top_mode() == "hang":
            self.sway.start()
            return
        if self.side:
            self._peek_off()

    def _close_menu(self):
        m = self.menu
        self.menu = None
        if m is None:
            return
        try:
            m.retract()
        except RuntimeError:
            pass

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        pos = self.pos()
        if self.side:
            strip = self._strip_rect().translated(-pos)
            ball = self._ball_screen_rect().translated(-pos)
            alpha = max(0.0, 1.0 - self.peek * 1.55)
            mode = self._top_mode() if self.side == "t" else ""
            if mode == "hang":
                dx, tip_y = self._hang_tip()
                ballf = QRectF(
                    self.width() / 2.0 - BALL / 2.0 + dx,
                    tip_y - 10.0,
                    float(BALL),
                    float(BALL),
                )
                if self.peek > 0.04:
                    self._paint_hang(p, strip, QPointF(ballf.center().x(), tip_y))
                self._paint_ball(p, ballf, 1.0)
                p.end()
                return
            if alpha > 0.02:
                self._paint_strip(p, strip, alpha)
            if self.peek > 0.04:
                if self.side == "t":
                    self._paint_hang(p, strip, QPointF(ball.center().x(), float(ball.top() + 10)))
                if self.side == "b":
                    self._paint_base(p, strip, ball)
            self._paint_ball(p, ball, min(1.0, self.peek * 1.2))
        else:
            self._paint_ball(p, QRect(HALO, HALO, BALL, BALL), 1.0)
        p.end()

    def _hang_tip(self):
        dx = 22.0 * math.sin(self.phase) * self.peek
        lng = 59.0
        ty = 1.0 + math.sqrt(max(1.0, lng * lng - dx * dx))
        return dx, ty

    def _paint_strip(self, p, r, alpha):
        p.setOpacity(alpha)
        horizontal = r.width() > r.height()
        if horizontal:
            grad = QLinearGradient(QPointF(r.left(), 0), QPointF(r.right(), 0))
        else:
            grad = QLinearGradient(QPointF(0, r.top()), QPointF(0, r.bottom()))
        a = 255
        grad.setColorAt(0.0, QColor(34, 211, 238, a))
        grad.setColorAt(0.28, QColor(77, 124, 255, a))
        grad.setColorAt(0.52, QColor(168, 85, 247, a))
        grad.setColorAt(0.76, QColor(255, 77, 157, a))
        grad.setColorAt(1.0, QColor(255, 209, 102, a))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(r).adjusted(-2, -2, 2, 2), 7.0, 7.0)
        p.setOpacity(alpha * 0.55)
        p.drawRoundedRect(QRectF(r).adjusted(-5, -5, 5, 5), 9.0, 9.0)
        p.setOpacity(alpha)
        p.setBrush(QColor(255, 255, 255, 225))
        p.drawRoundedRect(QRectF(r).adjusted(3, 3, -3, -3), 2.5, 2.5)
        p.setOpacity(1.0)

    def _paint_hang(self, p, strip, tip):
        a = max(0.0, min(1.0, self.peek))
        if a <= 0.03:
            return
        x0 = strip.center().x()
        y0 = float(strip.top()) + 1.0
        x1 = tip.x()
        y1 = tip.y()
        if y1 <= y0 + 2:
            return
        grad = QLinearGradient(QPointF(x0, y0), QPointF(x1, y1))
        grad.setColorAt(0.0, QColor(34, 211, 238))
        grad.setColorAt(0.3, QColor(77, 124, 255))
        grad.setColorAt(0.56, QColor(168, 85, 247))
        grad.setColorAt(0.8, QColor(255, 77, 157))
        grad.setColorAt(1.0, QColor(255, 209, 102))
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.NoBrush)
        for wd, op in ((12.0, 0.10), (8.0, 0.16), (5.0, 0.26)):
            p.setOpacity(a * op)
            p.setPen(QPen(QBrush(grad), wd, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setOpacity(a * 0.82)
        p.setPen(QPen(QBrush(grad), 2.0, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.setOpacity(1.0)

    def _paint_base(self, p, strip, ball):
        a = max(0.0, min(1.0, self.peek))
        if a <= 0.03:
            return
        cx = ball.center().x()
        topw = max(24.0, ball.width() * 0.66)
        botw = min(strip.width() + 26.0, 104.0)
        top_y = ball.bottom() - 5
        bot_y = strip.top() - 1
        mid_y = (top_y + bot_y) / 2.0
        p.setOpacity(a)
        for dx, col in ((-30, QColor(0, 229, 255)), (30, QColor(255, 77, 210)), (0, QColor(255, 209, 102))):
            glow = QRadialGradient(QPointF(cx + dx, mid_y), 48)
            glow.setColorAt(0.0, QColor(col.red(), col.green(), col.blue(), 120))
            glow.setColorAt(0.6, QColor(col.red(), col.green(), col.blue(), 60))
            glow.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(cx + dx, mid_y), 48, 36)
        body = QPainterPath()
        body.moveTo(cx - topw / 2.0, top_y)
        body.lineTo(cx + topw / 2.0, top_y)
        body.lineTo(cx + botw / 2.0, bot_y)
        body.lineTo(cx - botw / 2.0, bot_y)
        body.closeSubpath()
        grad = QLinearGradient(QPointF(0, top_y), QPointF(0, bot_y))
        grad.setColorAt(0.0, QColor(186, 214, 255))
        grad.setColorAt(0.28, QColor(96, 152, 255))
        grad.setColorAt(0.62, QColor(58, 82, 210))
        grad.setColorAt(1.0, QColor(18, 26, 78))
        p.setPen(Qt.NoPen)
        p.setBrush(grad)
        p.drawPath(body)
        left = QPainterPath()
        left.moveTo(cx - topw / 2.0, top_y)
        left.lineTo(cx - botw / 2.0, bot_y)
        left.lineTo(cx - botw / 2.0 + 8, bot_y)
        left.lineTo(cx - topw / 2.0 + 6, top_y)
        left.closeSubpath()
        lg = QLinearGradient(QPointF(0, top_y), QPointF(0, bot_y))
        lg.setColorAt(0.0, QColor(120, 170, 255, 210))
        lg.setColorAt(1.0, QColor(8, 12, 40, 235))
        p.setBrush(lg)
        p.drawPath(left)
        right = QPainterPath()
        right.moveTo(cx + topw / 2.0, top_y)
        right.lineTo(cx + botw / 2.0, bot_y)
        right.lineTo(cx + botw / 2.0 - 8, bot_y)
        right.lineTo(cx + topw / 2.0 - 6, top_y)
        right.closeSubpath()
        p.setBrush(lg)
        p.drawPath(right)
        top = QRectF(cx - topw / 2.0, top_y - 6.0, topw, 12.0)
        tg = QLinearGradient(QPointF(0, top.top()), QPointF(0, top.bottom()))
        tg.setColorAt(0.0, QColor(238, 248, 255))
        tg.setColorAt(1.0, QColor(126, 178, 255))
        p.setBrush(tg)
        p.drawEllipse(top)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 210), 1.3))
        p.drawEllipse(top)
        p.setPen(QPen(QColor(255, 255, 255, 80), 1.0))
        for k in (-0.3, 0.0, 0.3):
            p.drawLine(
                QPointF(cx + topw * k * 0.72, top_y + 5),
                QPointF(cx + botw * k * 0.92, bot_y - 2),
            )
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 60))
        p.drawRoundedRect(QRectF(cx - botw / 2.0 + 2, bot_y - 4, botw - 4, 5), 2.0, 2.0)
        p.setOpacity(1.0)

    def _paint_ball(self, p, r, alpha):
        if alpha <= 0.02:
            return
        p.setOpacity(alpha)
        rect = QRectF(r)
        c = rect.center()
        w = float(self.width())
        h = float(self.height())
        avail = max(6.0, min(c.x(), w - c.x(), c.y(), h - c.y()) - 1.0)
        if self.side == "t" and self._top_mode() == "hang":
            avail = 34.0
        for col, rr in (
            (QColor(0, 229, 255), 0.95),
            (QColor(168, 85, 247), 0.82),
        ):
            rad = min(rect.width() * rr, avail)
            glow = QRadialGradient(c, rad)
            glow.setColorAt(0.62, QColor(col.red(), col.green(), col.blue(), 70))
            glow.setColorAt(0.85, QColor(col.red(), col.green(), col.blue(), 26))
            glow.setColorAt(1.0, QColor(col.red(), col.green(), col.blue(), 0))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(c, rad, rad)
        sphere = QRadialGradient(
            QPointF(c.x() - rect.width() * 0.16, c.y() - rect.height() * 0.22),
            rect.width() * 0.98,
        )
        sphere.setColorAt(0.0, QColor(232, 248, 255))
        sphere.setColorAt(0.24, QColor(86, 200, 255))
        sphere.setColorAt(0.52, QColor(96, 108, 255))
        sphere.setColorAt(0.78, QColor(178, 76, 255))
        sphere.setColorAt(1.0, QColor(84, 26, 158))
        p.setPen(Qt.NoPen)
        p.setBrush(sphere)
        p.drawEllipse(rect)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 190), 1.8))
        p.drawEllipse(rect.adjusted(1.2, 1.2, -1.2, -1.2))
        p.setPen(QPen(QColor(255, 255, 255, 90), 1.0))
        p.drawEllipse(rect.adjusted(5.5, 5.5, -5.5, -5.5))
        f = QFont("Segoe UI")
        f.setPixelSize(24)
        f.setBold(True)
        tp = QPainterPath()
        tp.addText(0.0, 0.0, f, "Pd")
        tb = tp.boundingRect()
        ctr = QRectF(rect).center()
        tp.translate(ctr.x() - tb.center().x(), ctr.y() - tb.center().y())
        sh = QPainterPath(tp)
        sh.translate(1.2, 1.8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(12, 16, 52, 120))
        p.drawPath(sh)
        p.setBrush(QColor(255, 255, 255, 248))
        p.drawPath(tp)
        p.setOpacity(1.0)

    def closeEvent(self, e):
        self._close_menu()
        self.sway.stop()
        self.out_timer.stop()
        super().closeEvent(e)
