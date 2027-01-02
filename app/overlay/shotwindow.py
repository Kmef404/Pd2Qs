import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
    QBrush,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..capture import win32util
from ..capture.screen import capture_all, crop_logical, virtual_rect
from ..capture.stitch import append_frame, frame_feature
from ..config import CFG
from ..retype import engine as retype_engine
from ..ui.toolbar import ShotBar
from .items import (
    add_cut,
    circle_poly,
    item_bounds,
    leaf_of,
    new_item,
    offset_item,
    paint_items,
    scale_item,
    text_boxes_in_image,
)
from .retype import RetypePanel
from .textlayer import LangBar, ResultBox, SelBar, TextLayer, place_near

EDGE = 7


def _clean_text(text):
    out = []
    for ch in text or "":
        o = ord(ch)
        if o < 32 and ch not in "\n\t":
            continue
        if 0xD800 <= o <= 0xDFFF or o in (0xFEFF, 0xFFFE, 0xFFFF):
            continue
        out.append(ch)
    return "".join(out)
HANDLE_CURSORS = {
    "l": Qt.SizeHorCursor,
    "r": Qt.SizeHorCursor,
    "t": Qt.SizeVerCursor,
    "b": Qt.SizeVerCursor,
    "tl": Qt.SizeFDiagCursor,
    "br": Qt.SizeFDiagCursor,
    "tr": Qt.SizeBDiagCursor,
    "bl": Qt.SizeBDiagCursor,
}


NOTE_QSS = """
QFrame#NoteBar {
    background: rgba(26,26,31,248);
    border: 1px solid rgba(255,255,255,34);
    border-radius: 9px;
}
QFrame#NoteBar QLabel {
    color: rgba(212,212,220,225);
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
}
QLineEdit#NoteEdit {
    background: rgba(14,14,18,242);
    border: 1px solid rgba(45,108,255,190);
    border-radius: 5px;
    color: #f2f2f7;
    padding: 3px 7px;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    selection-background-color: rgba(45,108,255,185);
}
QToolButton#NoteMini {
    background: rgba(255,255,255,20);
    border: none;
    border-radius: 9px;
    color: #e8e8ee;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QToolButton#NoteMini:hover { background: rgba(255,255,255,46); }
"""

NOTE_PALETTE = [
    "#FF3B30",
    "#FF9500",
    "#FFCC00",
    "#34C759",
    "#00C7BE",
    "#2D6CFF",
    "#AF52DE",
    "#FFFFFF",
    "#1C1C1E",
]


def _has_word(text):
    for ch in text or "":
        if ch.isalnum() or ("\u4e00" <= ch <= "\u9fff"):
            return True
    return False


def _is_latin(text):
    for ch in text or "":
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9"):
            return True
    return False


def _luma_of(color):
    r, g, b = [float(v) / 255.0 for v in list(color)[:3]]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast_ratio(a, b):
    la = _luma_of(a)
    lb = _luma_of(b)
    hi = max(la, lb)
    lo = min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


_RECYCLED = {}
_HOLDER = {"w": None}


class _KeepAlive(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_DontShowOnScreen, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.resize(1, 1)
        self.hide()


def _keepalive():
    w = _HOLDER.get("w")
    try:
        if w is None or not w.isVisible():
            if w is None:
                w = _KeepAlive()
                _HOLDER["w"] = w
    except RuntimeError:
        w = _KeepAlive()
        _HOLDER["w"] = w
    return _HOLDER["w"]


def _reuse(name, cls, parent):
    w = _RECYCLED.pop(name, None)
    if w is not None:
        try:
            w.hide()
            w.disconnect()
        except Exception:
            pass
        try:
            w.setParent(parent)
        except Exception:
            w = None
    if w is None:
        w = cls(parent)
    return w


def _park(name, w):
    if w is None:
        return
    try:
        w.hide()
        try:
            w.set_text("")
        except Exception:
            pass
        w.setParent(_keepalive())
        _RECYCLED[name] = w
    except Exception:
        pass


class _Swatch(QToolButton):
    def __init__(self, color, parent=None):
        super().__init__(parent)
        self.color = color
        self.setFixedSize(QSize(18, 18))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self._sel = False
        self._apply()

    def _apply(self):
        edge = "2px solid #ffffff" if self._sel else "1px solid rgba(255,255,255,70)"
        self.setStyleSheet(
            "QToolButton{background:%s;border:%s;border-radius:9px;}" % (self.color, edge)
        )

    def set_selected(self, on):
        self._sel = bool(on)
        self._apply()


class NoteBar(QFrame):
    commitRequested = Signal()
    cancelRequested = Signal()
    noteColorPicked = Signal(str)
    numberColorPicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("NoteBar")
        self.setStyleSheet(NOTE_QSS)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(9, 8, 9, 8)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.edit = QLineEdit(self)
        self.edit.setObjectName("NoteEdit")
        self.edit.setPlaceholderText("序号备注，回车确认")
        self.edit.setMaxLength(40)
        top.addWidget(self.edit, 1)
        self.btn_x = QToolButton(self)
        self.btn_x.setObjectName("NoteMini")
        self.btn_x.setText("×")
        self.btn_x.setFixedSize(QSize(20, 20))
        self.btn_x.setCursor(Qt.PointingHandCursor)
        self.btn_x.setFocusPolicy(Qt.NoFocus)
        top.addWidget(self.btn_x)
        lay.addLayout(top)

        self.note_sw, self.note_more = self._row(lay, "文字")
        self.num_sw, self.num_more = self._row(lay, "序号")

        self.edit.returnPressed.connect(self._on_return)
        self.edit.installEventFilter(self)
        self.btn_x.clicked.connect(self.cancelRequested)
        for s in self.note_sw:
            s.clicked.connect(lambda _=False, c=s.color: self._pick_note(c))
        for s in self.num_sw:
            s.clicked.connect(lambda _=False, c=s.color: self._pick_num(c))
        self.note_more.clicked.connect(self._more_note)
        self.num_more.clicked.connect(self._more_num)

    def _row(self, lay, title):
        row = QHBoxLayout()
        row.setSpacing(4)
        lb = QLabel(title, self)
        lb.setFixedWidth(26)
        row.addWidget(lb)
        out = []
        for c in NOTE_PALETTE:
            s = _Swatch(c, self)
            out.append(s)
            row.addWidget(s)
        row.addStretch(1)
        more = QToolButton(self)
        more.setObjectName("NoteMini")
        more.setText("＋")
        more.setFixedSize(QSize(20, 20))
        more.setCursor(Qt.PointingHandCursor)
        more.setFocusPolicy(Qt.NoFocus)
        more.setToolTip("自定义颜色")
        row.addWidget(more)
        lay.addLayout(row)
        return out, more

    def _pick_note(self, color):
        self.set_note_color(color, emit=True)

    def _pick_num(self, color):
        self.set_number_color(color, emit=True)

    def _more_note(self):
        self._open_color_for(self.note_more, self._note_color, self._note_pick)

    def _more_num(self):
        self._open_color_for(self.num_more, self._num_color, self._num_pick)

    def _note_pick(self, color):
        self.set_note_color(color, emit=True)

    def _num_pick(self, color):
        self.set_number_color(color, emit=True)

    def _open_color_for(self, anchor, current, on_pick):
        from ..ui.colorpopup import ColorPopup

        par = self.window()
        pop = getattr(self, "_popup", None)
        if pop is None or pop.parentWidget() is not par:
            pop = ColorPopup(current, par)
            self._popup = pop
        else:
            pop.hex.setText(current if current.startswith("#") else "#" + current)
            try:
                pop.picked.disconnect()
            except Exception:
                pass
        pop.picked.connect(on_pick)
        pop.show_at(anchor.mapTo(par, anchor.rect().topLeft()))

    def set_note_color(self, color, emit=False):
        self._note_color = (color or "#FF3B30").upper()
        for s in self.note_sw:
            s.set_selected(s.color.upper() == self._note_color)
        if emit:
            self.noteColorPicked.emit(self._note_color)

    def set_number_color(self, color, emit=False):
        self._num_color = (color or "#FF3B30").upper()
        for s in self.num_sw:
            s.set_selected(s.color.upper() == self._num_color)
        if emit:
            self.numberColorPicked.emit(self._num_color)

    def set_note(self, text):
        self.edit.setText(text or "")

    def note(self):
        return self.edit.text()

    def _on_return(self):
        self.commitRequested.emit()

    def eventFilter(self, obj, ev):
        if obj is self.edit and ev.type() == QEvent.KeyPress:
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
                self._on_return()
                return True
        return super().eventFilter(obj, ev)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._on_return()
            e.accept()
            return
        if e.key() == Qt.Key_Escape:
            self.cancelRequested.emit()
            return
        super().keyPressEvent(e)


class ShotOverlay(QWidget):
    copied = Signal(QImage)
    saved = Signal(QImage)
    pinned = Signal(QImage)
    translated = Signal(QImage, QPoint, str)
    collageRequested = Signal(QImage)
    regionSelected = Signal(QRect, str)
    notify = Signal(str)
    cancelled = Signal()

    def __init__(self, mode="shot", parent=None):
        flags = (
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.NoDropShadowWindowHint
        )
        super().__init__(parent, flags)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        from ..logbook import trace

        trace("overlay open mode=%s" % mode)
        self.mode = mode
        self.shots = capture_all()
        if not self.shots:
            raise RuntimeError("无法获取屏幕画面")
        self.vrect = virtual_rect(self.shots)
        self.setGeometry(self.vrect)

        self.sel = QRect()
        self.items = []
        self.undo = []
        self.redo = []
        self.tool = "move"
        self.number_counter = 0
        self.base_img = None
        self.sel_dpr = 1.0
        self.bar = None
        self.editor = None
        self.hover_rect = None
        self.hover_title = ""
        self.start_pt = None
        self.mode_drag = None
        self.draw_item = None
        self.number_btn_under = None
        self.note_edit = None
        self.note_item = None
        self.wm_edit = None
        self._note_orig = None
        self._undo_snapshot = None
        self.sel_item = None
        self._wheel_idx = None
        self._wheel_from = None
        self._wheel_k = 1.0
        self._wheel_at = 0.0
        self._wheel_show = False
        self.color = CFG.get("color") or "#FF3B30"
        self.stroke = int(CFG.get("line_width") or 3)
        self.erase_size = int(CFG.get("eraser_size") or 28)
        self._leaf = None
        self._erase_pt = None
        self._erase_dirty = False
        self.font_size = int(CFG.get("font_size") or 18)
        self._hwnd = 0

        self.long_active = False
        self.long_img = None
        self.long_added = 0
        self.long_miss = 0
        self.long_end = False
        self.long_dirty = False
        self.long_prev = None
        self.longbar = None
        self.text_blocks = []
        self.text_hover = -1
        self.text_panel = None
        self.text_layer = None
        self.sel_bar = None
        self.lang_bar = None
        self.result_box = None
        self.text_src = ""
        self._trans_payload = ""
        self._trans_inplace = False
        self.sel_locked = False
        self.retype_on = False
        self.retype_blocks = []
        self.retype_hover = -1
        self.retype_sel = -1
        self.retype_panel = None
        self.retype_drag = None
        self.retype_start = None
        self.retype_lasso = []
        self.retype_brush = 11
        self.retype_preview = None
        self.retype_region = None
        self.retype_ink = None
        self.retype_src = None
        self.retype_picking = False
        self._ocr_job = 0
        self._ocr_ready = False
        self._ocr_tip = None
        self.long_timer = QTimer(self)
        self.long_timer.setSingleShot(False)
        self.long_timer.timeout.connect(self._long_tick)
        if mode == "longshot":
            self.setAttribute(Qt.WA_TranslucentBackground, True)

    def start(self):
        self.show()
        self._hwnd = int(self.winId())
        self.raise_()
        self.activateWindow()
        self.setFocus(Qt.MouseFocusReason)

    def keyPressEvent(self, e):
        key = e.key()
        mods = e.modifiers()
        if self.long_active:
            if key == Qt.Key_Escape:
                self.cancel()
            elif key in (Qt.Key_Return, Qt.Key_Enter):
                self._long_finish()
            return
        if key == Qt.Key_Escape:
            if self.wm_edit is not None and self.wm_edit.isVisible():
                self._close_watermark_input()
                return
            if self.note_edit is not None and self.note_edit.isVisible():
                self._close_number_note()
                return
            if self.retype_on:
                self._exit_retype_mode()
                return
            if self.text_layer is not None and self.text_layer.isVisible():
                self._exit_text_mode()
                return
            if self.sel_item is not None:
                self.sel_item = None
                self.update()
                return
            self.cancel()
            return
        if key in (Qt.Key_Delete, Qt.Key_Backspace):
            if self.note_edit is not None and self.note_edit.isVisible():
                return
            if self._delete_sel_item():
                return
        if key == Qt.Key_Return or key == Qt.Key_Enter:
            if getattr(self, "_enter_guard", False):
                self._enter_guard = False
                return
            if self.wm_edit is not None and self.wm_edit.isVisible():
                self._commit_watermark()
                return
            if self.note_edit is not None and self.note_edit.isVisible():
                self._commit_number_note()
                return
            self.do_copy()
            return
        if mods & Qt.ControlModifier:
            if key == Qt.Key_C:
                self.do_copy()
                return
            if key == Qt.Key_S:
                self.do_save()
                return
            if key == Qt.Key_T:
                self.do_pin()
                return
            if key == Qt.Key_A:
                self.sel = QRect(0, 0, self.width(), self.height())
                self._snapshot_sel()
                self._ensure_bar()
                self.update()
                return
            if key == Qt.Key_Z and not mods & Qt.ShiftModifier:
                self.do_undo()
                return
            if key == Qt.Key_Y or (key == Qt.Key_Z and mods & Qt.ShiftModifier):
                self.do_redo()
                return
        super().keyPressEvent(e)

    def event(self, e):
        n = getattr(self, "_ev_left", 0)
        if n > 0:
            t = e.type()
            if t not in (
                QEvent.MouseMove,
                QEvent.Paint,
                QEvent.UpdateRequest,
                QEvent.HoverMove,
                QEvent.WindowActivate,
            ):
                from ..logbook import trace

                trace("ev %s" % t.name)
                self._ev_left = n - 1
        return super().event(e)

    def wheelEvent(self, e):
        if self.long_active:
            e.accept()
            return
        if self.retype_on or (
            self.text_layer is not None and self.text_layer.isVisible()
        ):
            e.accept()
            return
        pos = e.position().toPoint()
        if self.sel.isNull() or self.sel.width() < 2 or not self.sel.contains(pos):
            e.ignore()
            return
        idx = self._item_at(pos)
        if idx is None:
            e.ignore()
            return
        step = e.angleDelta().y()
        if step == 0:
            e.accept()
            return
        self._wheel_zoom(idx, pos, 1.085 ** (step / 120.0))
        e.accept()

    def _wheel_zoom(self, idx, pos, factor):
        import time as _t

        now = _t.monotonic()
        same = (
            self._wheel_idx == idx and now - self._wheel_at < 0.9
        )
        if not same:
            self._push_undo()
            self._wheel_from = self.items[idx]
            self._wheel_k = 1.0
        k = self._wheel_k * factor
        if k < 0.12 or k > 14.0:
            return
        anchor = (pos.x() - self.sel.left(), pos.y() - self.sel.top())
        newit = scale_item(self._wheel_from, k, anchor)
        b = item_bounds(newit)
        if b.width() < 6 or b.height() < 6:
            return
        self._wheel_k = k
        self._wheel_idx = idx
        self._wheel_at = now
        self.sel_item = idx
        self._wheel_show = True
        QTimer.singleShot(1200, self._wheel_hide)
        self.items[idx] = newit
        self.update()

    def _wheel_hide(self):
        self._wheel_show = False
        self.update()

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        if self.long_active:
            return

        if self.note_edit is not None and self.note_edit.isVisible():
            if not self.note_edit.geometry().contains(pos):
                self._commit_number_note()
                return

        if self.wm_edit is not None and self.wm_edit.isVisible():
            if not self.wm_edit.geometry().contains(pos):
                self._commit_watermark()
                return

        if self.retype_on:
            self._retype_press(e)
            return

        if self.text_layer is not None and self.text_layer.isVisible():
            self._mouse = pos
            if e.button() == Qt.RightButton:
                self._exit_text_mode()
                from ..logbook import trace

                trace("right click back: returned")
                return
            return

        if e.button() == Qt.RightButton:
            if not self.sel.isNull() and self.sel.width() > 2:
                self.sel = QRect()
                self.items = []
                self.undo = []
                self.redo = []
                self.base_img = None
                self.hover_rect = None
                self.sel_locked = False
                self._hide_bar()
                self.update()
            else:
                self.cancel()
            return
        if e.button() != Qt.LeftButton:
            return

        if self.sel.isNull() or self.sel.width() < 2:
            self.start_pt = pos
            snap = self._window_snap(pos)
            self._press_snap = snap
            self.mode_drag = "select"
            self.sel = QRect(pos, QSize(1, 1))
            self.hover_rect = None
            self.update()
            return

        if self.sel_locked:
            if self._open_note_at(pos):
                return
            if not self.sel.contains(pos):
                return
            if self.tool == "move":
                idx = self._select_item_at(pos)
                if idx is not None:
                    self._begin_item_move(idx, pos)
                    return
                return
            self._begin_draw(pos)
            return

        edge = self._hit_edge(pos)
        if self._open_note_at(pos):
            return
        if self.tool == "move":
            idx = self._select_item_at(pos)
            if idx is not None and idx >= 0:
                self._begin_item_move(idx, pos)
                return
            if edge:
                self.mode_drag = "resize"
                self.edge = edge
                self.start_pt = pos
                self._orig_sel = QRect(self.sel)
            elif self.sel.contains(pos):
                self.mode_drag = "move"
                self.start_pt = pos
                self._orig_sel = QRect(self.sel)
            else:
                self.start_pt = pos
                self.mode_drag = "select"
                self.sel = QRect(pos, QSize(1, 1))
                self.hover_rect = None
            self.update()
            return

        if not self.sel.contains(pos):
            self.start_pt = pos
            self.mode_drag = "select"
            self.sel = QRect(pos, QSize(1, 1))
            self.update()
            return

        self._begin_draw(pos)

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        if self.long_active:
            self.setCursor(Qt.ArrowCursor)
            return
        if self.retype_on:
            self._retype_move(e)
            return
        if self.text_layer is not None and self.text_layer.isVisible():
            self._mouse = pos
            return
        if self.mode_drag is None:
            if self.sel.isNull() or self.sel.width() < 2:
                self._update_hover(pos)
            else:
                self.setCursor(Qt.CrossCursor)
            self._mouse = pos
            if self.sel.isNull() or self.sel.width() < 2:
                self.update()
            return

        if self.mode_drag == "select":
            if self.sel.width() < 4 and self.sel.height() < 4:
                r = QRect(self.start_pt, pos).normalized()
            else:
                r = QRect(self.start_pt, pos).normalized()
            if self._press_snap is not None and self.sel.width() < 5 and self.sel.height() < 5:
                pass
            if (
                self._press_snap is not None
                and (abs(pos.x() - self.start_pt.x()) < 5)
                and (abs(pos.y() - self.start_pt.y()) < 5)
            ):
                self.sel = QRect(self._press_snap)
            else:
                self._press_snap = None
                self.sel = r
            self._mouse = pos
            self.update()
            return

        if self.mode_drag == "itemmove":
            idx = getattr(self, "_item_idx", None)
            if idx is None or idx < 0 or idx >= len(self.items):
                return
            delta = pos - self.start_pt
            if abs(delta.x()) < 1 and abs(delta.y()) < 1:
                return
            if getattr(self, "_item_undo_pending", False):
                self._item_from = self.items[idx]
                self._push_undo()
                self._item_undo_pending = False
            self.items[idx] = offset_item(
                getattr(self, "_item_from", self.items[idx]), delta.x(), delta.y())
            self.update()
            return

        if self.mode_drag == "move":
            delta = pos - self.start_pt
            r = QRect(self._orig_sel).translated(delta)
            self.sel = r
            self._snapshot_sel(qimage=False)
            self._update_bar_pos()
            self.update()
            return

        if self.mode_drag == "resize":
            self.sel = self._resized(self._orig_sel, self.edge, pos - self.start_pt)
            self._snapshot_sel(qimage=False)
            self._update_bar_pos()
            self.update()
            return

        if self.mode_drag == "erase":
            local = QPointF(pos.x() - self.sel.left(), pos.y() - self.sel.top())
            self._erase_to(local)
            self._mouse = pos
            self.update()
            return

        if self.mode_drag == "draw":
            self._draw_to(pos)
            self.update()
            return

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.retype_on:
            self._retype_release(e)
            return
        pos = e.position().toPoint()
        if self.mode_drag == "select":
            if self._press_snap is not None:
                self.sel = QRect(self._press_snap)
                self._press_snap = None
            if self.sel.width() < 5 or self.sel.height() < 5:
                self.sel = QRect()
                self.mode_drag = None
                if self.mode in ("region", "gif"):
                    self.cancel()
                self.update()
                return
            self._finish_select()
            self.mode_drag = None
            return
        if self.mode_drag == "itemmove":
            self.mode_drag = None
            self._item_idx = None
            self._item_from = None
            if self.bar:
                self._update_bar_state()
            self.update()
            return
        if self.mode_drag in ("move", "resize"):
            self._snapshot_sel()
            self.mode_drag = None
            self.update()
            return
        if self.mode_drag == "erase":
            self.mode_drag = None
            self._erase_pt = None
            if self.bar:
                self._update_bar_state()
            self.update()
            return
        if self.mode_drag == "draw":
            self._end_draw(pos)
            self.mode_drag = None
            self.update()
            return
        self.mode_drag = None

    def _finish_select(self):
        self.sel = self.sel.normalized()
        if self.mode in ("region", "gif"):
            g = self.sel.translated(self.vrect.topLeft())
            self.regionSelected.emit(g, self.mode)
            self.close()
            return
        if self.mode == "longshot":
            self._long_begin()
            return
        self._snapshot_sel()
        self.sel_locked = True
        self._ensure_bar()
        self.update()
        if self.mode == "ocr":
            QTimer.singleShot(160, self.do_ocr)
        elif self.mode == "translate":
            QTimer.singleShot(160, self.do_translate)

    def _long_begin(self):
        from ..capture.longbar import LongBar

        self._snapshot_sel()
        self.long_img = self.base_img.copy() if self.base_img else None
        self.long_active = True
        self.long_added = 0
        self.long_miss = 0
        self.long_end = False
        self.long_dirty = False
        self.long_prev = None
        self.mode_drag = None
        self.hover_rect = None
        self.hover_title = ""
        self._hide_bar()
        self.bar = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        win32util.set_click_through(self._hwnd, True)
        self.setCursor(Qt.ArrowCursor)
        self.longbar = LongBar()
        self.longbar.doneClicked.connect(self._long_finish)
        self.longbar.cancelClicked.connect(self.cancel)
        self.longbar.place(self.sel.translated(self.vrect.topLeft()))
        self.longbar.show()
        self.longbar.raise_()
        self.long_timer.start(220)
        self.update()
        self.setFocus()

    def _long_grab(self):
        shots = capture_all()
        if not shots:
            return None
        g = self.sel.translated(self.vrect.topLeft())
        return crop_logical(shots, g, self.sel_dpr)

    def _long_tick(self):
        if not self.long_active:
            return
        img = self._long_grab()
        if img is None or img.isNull():
            return
        prev = self.long_prev
        same = False
        if prev is not None and prev.size() == img.size():
            fa = frame_feature(prev)
            fb = frame_feature(img)
            if fa is not None and fb is not None and fa.shape == fb.shape:
                same = float(np.abs(fa - fb).mean()) < 0.9
        if same:
            if self.long_dirty:
                self._long_stitch(img)
                self.long_dirty = False
        else:
            self.long_dirty = True
            self.long_end = False
        self.long_prev = img

    def _long_stitch(self, img):
        new_img, added = append_frame(self.long_img, img)
        self.long_img = new_img
        dpr = max(1.0, self.sel_dpr)
        if added > 0:
            self.long_added += added
            self.long_miss = 0
            if self.longbar:
                self.longbar.set_state(
                    "滚动截取中",
                    "已拼接 %d px，继续向下滚动" % int(round(self.long_added / dpr)),
                )
        else:
            self.long_miss += 1
            if self.long_miss >= 2:
                self.long_end = True
                if self.longbar:
                    self.longbar.set_state("到底了", "点完成保存长图", end=True)
        self.update()

    def _long_finish(self):
        img = self.long_img
        self.long_active = False
        self.long_timer.stop()
        bar = getattr(self, "longbar", None)
        self.longbar = None
        if bar is not None:
            bar.hide()
            bar.deleteLater()
        if img is None or img.isNull():
            self.cancel()
            return
        self.hide()
        self.saved.emit(img)
        self.pinned.emit(img)
        QTimer.singleShot(10, self.close)

    def _paint_long(self, p):
        sel = self.sel
        mask = QColor(0, 0, 0, 108)
        p.fillRect(QRect(0, 0, self.width(), max(0, sel.top())), mask)
        p.fillRect(
            QRect(0, sel.bottom() + 1, self.width(), self.height() - sel.bottom() - 1), mask
        )
        p.fillRect(QRect(0, sel.top(), max(0, sel.left()), sel.height()), mask)
        p.fillRect(
            QRect(sel.right() + 1, sel.top(), self.width() - sel.right() - 1, sel.height()),
            mask,
        )
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(45, 108, 255, 200), 2))
        p.drawRect(sel.adjusted(-3, -3, 3, 3))



    def _snapshot_sel(self, qimage=True):
        if self.sel.isNull() or self.sel.width() < 2:
            return
        self.sel_item = None
        g = self.sel.translated(self.vrect.topLeft())
        best = None
        best_area = -1
        for s in self.shots:
            inter = g.intersected(s.rect)
            if inter.isEmpty():
                continue
            a = inter.width() * inter.height()
            if a > best_area:
                best_area = a
                best = s
        dpr = best.dpr if best else 1.0
        self.sel_dpr = dpr
        if qimage:
            self.base_img = crop_logical(self.shots, g, dpr)
        else:
            self.base_img = crop_logical(self.shots, g, dpr)

    def _resized(self, orig, edge, delta):
        r = QRect(orig)
        if "l" in edge:
            r.setLeft(min(orig.left() + delta.x(), r.right() - 8))
        if "r" in edge:
            r.setRight(max(orig.right() + delta.x(), r.left() + 8))
        if "t" in edge:
            r.setTop(min(orig.top() + delta.y(), r.bottom() - 8))
        if "b" in edge:
            r.setBottom(max(orig.bottom() + delta.y(), r.top() + 8))
        return r

    def _hit_edge(self, pos):
        if self.sel.isNull():
            return None
        s = self.sel
        inl = s.left() - EDGE <= pos.x() <= s.left() + EDGE
        inr = s.right() - EDGE <= pos.x() <= s.right() + EDGE
        int_ = s.top() - EDGE <= pos.y() <= s.top() + EDGE
        inb = s.bottom() - EDGE <= pos.y() <= s.bottom() + EDGE
        inside_y = s.top() - EDGE <= pos.y() <= s.bottom() + EDGE
        inside_x = s.left() - EDGE <= pos.x() <= s.right() + EDGE
        if inl and int_:
            return "tl"
        if inr and int_:
            return "tr"
        if inl and inb:
            return "bl"
        if inr and inb:
            return "br"
        if inl and inside_y:
            return "l"
        if inr and inside_y:
            return "r"
        if int_ and inside_x:
            return "t"
        if inb and inside_x:
            return "b"
        return None

    def _dpr_for_global(self, g):
        for s in self.shots:
            if s.rect.contains(g):
                return s.dpr
        return 1.0

    def _window_snap(self, pos):
        if not CFG.get("auto_window_detect", True):
            return None
        g = pos + self.vrect.topLeft()
        dpr = self._dpr_for_global(g)
        x = int(round(g.x() * dpr))
        y = int(round(g.y() * dpr))
        try:
            info = win32util.window_at(x, y, exclude=(self._hwnd,))
        except Exception:
            return None
        if not info:
            return None
        l, t, w, h = info["rect"]
        r = QRect(
            int(round(l / dpr)) - self.vrect.left(),
            int(round(t / dpr)) - self.vrect.top(),
            int(round(w / dpr)),
            int(round(h / dpr)),
        )
        return r.intersected(self.rect())

    def _update_hover(self, pos):
        snap = self._window_snap(pos)
        if snap and snap.width() > 8:
            self.hover_rect = snap
            g = pos + self.vrect.topLeft()
            dpr = self._dpr_for_global(g)
            info = win32util.window_at(
                int(round(g.x() * dpr)), int(round(g.y() * dpr)), exclude=(self._hwnd,)
            )
            self.hover_title = (info or {}).get("title", "")
            if len(self.hover_title) > 40:
                self.hover_title = self.hover_title[:38] + "…"
        else:
            self.hover_rect = None
            self.hover_title = ""
        self._mouse = pos

    def _ensure_bar(self):
        if self.bar is None:
            self.bar = ShotBar(self)
            self.bar.set_color(self.color)
            self.bar.set_width(getattr(self, "stroke", 3))
            self.bar.set_eraser(getattr(self, "erase_size", 28))
            self.bar.toolChanged.connect(self._on_tool)
            self.bar.actionRequested.connect(self._on_action)
            self.bar.colorChanged.connect(self._on_color)
            self.bar.widthChanged.connect(self._on_width)
            self.bar.eraserChanged.connect(self._on_erase_size)
        self.bar.show()
        self._update_bar_pos()
        self._update_bar_state()

    def _hide_bar(self):
        if self.bar:
            self.bar.hide()

    def _update_bar_state(self):
        if not self.bar:
            return
        self.bar.set_undo_state(bool(self.undo), bool(self.redo))
        self.bar.set_size_text("%d × %d" % (self.sel.width(), self.sel.height()))
        self.bar.set_tool(self.tool, emit=False)

    def _update_bar_pos(self):
        if not self.bar or self.sel.isNull():
            return
        avail = max(300, self.width() - 8)
        for sc in (1.0, 0.92, 0.84, 0.76, 0.7):
            self.bar.set_scale(sc)
            self.bar.adjustSize()
            if self.bar.sizeHint().width() <= avail:
                break
        self.bar.adjustSize()
        hint = self.bar.sizeHint()
        bw = max(1, self.bar.width(), hint.width())
        bh = max(1, self.bar.height(), hint.height())
        if bh > self.height() - 8:
            bh = self.height() - 8
        self.bar.resize(int(bw), int(bh))
        x = self.sel.left()
        y = self.sel.bottom() + 10
        if y + bh > self.height() - 4:
            y = self.sel.top() - bh - 10
        if y < 4:
            y = min(self.sel.top() + 10, self.height() - bh - 4)
        x = max(4, min(x, self.width() - bw - 4))
        self.bar.move(int(x), int(y))
        self.bar.raise_()
        if self.retype_panel is not None and self.retype_panel.isVisible():
            self._layout_retype_panel()

    def _on_tool(self, tool):
        if self.retype_on:
            self._exit_retype_mode()
        self.tool = tool
        if tool != "move":
            self.sel_item = None
            self._wheel_show = False
        self.setCursor(Qt.ArrowCursor if tool == "move" else Qt.CrossCursor)
        self.update()

    def _on_color(self, c):
        self.color = c
        CFG["color"] = c

    def _on_width(self, w):
        self.stroke = w
        CFG["line_width"] = w

    def _on_erase_size(self, w):
        self.erase_size = max(6, int(w))
        CFG["eraser_size"] = self.erase_size
        self.update()

    def _on_action(self, action):
        if action == "undo":
            self.do_undo()
        elif action == "redo":
            self.do_redo()
        elif action == "save":
            self.do_save()
        elif action == "copy":
            self.do_copy()
        elif action == "pin":
            self.do_pin()
        elif action == "collage":
            self.do_collage()
        elif action == "ocr":
            self.do_ocr()
        elif action == "retype":
            self.do_retype()
        elif action == "translate":
            self.do_translate()
        elif action == "watermark":
            self.do_watermark()
        elif action == "cancel":
            self.cancel()

    def do_watermark(self):
        text = (CFG.get("watermark") or "").strip()
        if not text:
            self._start_watermark_input()
            return
        self._apply_watermark(text)

    def _apply_watermark(self, text):
        from PySide6.QtCore import QRectF as _QRectF

        text = (text or "").strip()
        if not text:
            return
        it = new_item("watermark", self.color, self.stroke)
        it["text"] = text
        it["size"] = max(16, self.font_size)
        it["extra"]["rect"] = _QRectF(0, 0, self.sel.width(), self.sel.height())
        self._push_undo()
        self.items.append(it)
        self.update()

    def _start_watermark_input(self):
        if self.wm_edit is not None:
            self.wm_edit.show()
            self.wm_edit.raise_()
            self.wm_edit.setFocus()
            return
        ed = QLineEdit(self)
        ed.setStyleSheet(
            "QLineEdit{background:rgba(20,20,24,240);color:#f2f2f7;border:1px solid #2d6cff;"
            "border-radius:7px;padding:6px 10px;font-family:'Microsoft YaHei UI';font-size:13px;}"
        )
        ed.setPlaceholderText("输入水印文字，回车添加，Esc 取消")
        ed.setMaxLength(40)
        ed.setText(CFG.get("watermark") or "")
        w = 320
        h = 36
        x = self.sel.left() + max(0, (self.sel.width() - w) // 2)
        y = self.sel.top() + 26
        x = max(8, min(x, self.width() - w - 8))
        y = max(8, min(y, self.height() - h - 8))
        ed.setGeometry(int(x), int(y), int(w), int(h))
        ed.show()
        ed.raise_()
        ed.setFocus()
        ed.selectAll()
        ed.returnPressed.connect(self._commit_watermark)
        self.wm_edit = ed

    def _guard_enter(self):
        self._enter_guard = True
        QTimer.singleShot(180, self._clear_enter_guard)

    def _clear_enter_guard(self):
        self._enter_guard = False

    def _commit_watermark(self):
        ed = self.wm_edit
        if ed is None:
            return
        self._guard_enter()
        text = ed.text().strip()
        self._close_watermark_input()
        if text:
            CFG["watermark"] = text
            self._apply_watermark(text)

    def _close_watermark_input(self):
        if self.wm_edit is not None:
            self.wm_edit.hide()
            self.wm_edit.deleteLater()
            self.wm_edit = None
        self.setFocus()

    def _grab_for_ocr(self):
        img = self.render()
        if img.isNull():
            return None
        return img

    def do_ocr(self):
        self._enter_text_mode()

    def do_translate(self):
        from ..logbook import trace

        trace("translate: open %dx%d" % (self.sel.width(), self.sel.height()))
        if self.sel.isNull() or self.sel.width() < 2:
            return
        if self.text_layer is not None and self.text_layer.isVisible():
            return
        self._open_lang_bar("", inplace=True)

    def _rows_from_blocks(self, blocks):
        dpr = self.sel_dpr or 1.0
        rows = []
        for item in blocks:
            if len(item) == 3:
                box, text, score = item
            else:
                box, text = item[0], item[1]
            bx, by, bw, bh = box
            r = QRect(
                int(round(bx / dpr)) + self.sel.left(),
                int(round(by / dpr)) + self.sel.top(),
                max(4, int(round(bw / dpr))),
                max(4, int(round(bh / dpr))),
            )
            rows.append((r, text))
        rows.sort(key=lambda x: (int(x[0].top() / 10), x[0].left()))
        return rows

    def _leftover_rows(self, src_img, rows, dst, src):
        from ..ocr.engine import OcrEngine, qimage_to_rgb_array
        from ..ocr.translate import translate

        if src_img is None:
            return []
        arr = src_img if isinstance(src_img, np.ndarray) else qimage_to_rgb_array(src_img)
        if arr is None:
            return []
        dpr = self.sel_dpr or 1.0
        covered = []
        for r, _t in rows:
            q = self._retype_to_phys(r)
            covered.append((q[0], q[1], q[2], q[3]))
        h, w = arr.shape[:2]
        gray = arr.astype(np.int16).mean(axis=2)
        bg = float(np.median(gray))
        if bg > 110:
            ink = gray < bg - 38
        else:
            ink = gray > bg + 38
        row_sum = ink.sum(axis=1)
        row_thr = max(2, int(w * 0.004))
        bands = []
        start = None
        for y in range(h):
            on = row_sum[y] > row_thr
            if on and start is None:
                start = y
            elif not on and start is not None:
                if y - start >= 6:
                    bands.append((start, y))
                start = None
        if start is not None and h - start >= 6:
            bands.append((start, h))
        out = []
        for bs, be in bands:
            seg = ink[bs:be]
            nz = np.nonzero(seg.sum(axis=0) > 0)[0]
            if nz.size == 0:
                continue
            bx0, bx1 = int(nz[0]), int(nz[-1]) + 1
            ink_all = int(seg[:, bx0:bx1].sum())
            if ink_all <= 0:
                continue
            cov = 0
            for cx0, cy0, cx1, cy1 in covered:
                ix0 = max(cx0, bx0)
                ix1 = min(cx1, bx1)
                iy0 = max(cy0, bs)
                iy1 = min(cy1, be)
                if ix1 <= ix0 or iy1 <= iy0:
                    continue
                cov += int(seg[iy0 - bs : iy1 - bs, ix0 - bx0 : ix1 - bx0].sum())
            if cov > ink_all * 0.22:
                continue
            m = 4
            cx0 = max(0, bx0 - m)
            cy0 = max(0, bs - m)
            cx1 = min(w, bx1 + m)
            cy1 = min(h, be + m)
            crop = np.ascontiguousarray(arr[cy0:cy1, cx0:cx1])
            ch, cw = crop.shape[:2]
            if cw < 4 or ch < 4:
                continue
            buf = crop.tobytes()
            img = QImage(buf, cw, ch, cw * 3, QImage.Format_RGB888).copy()
            img = img.scaled(cw * 2, ch * 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            try:
                got = OcrEngine.recognize_blocks(img)
            except Exception:
                got = []
            text = "".join(str(b[1]) for b in got if str(b[1]).strip()).strip()
            if not text or len(text) < 2 or not _has_word(text):
                continue
            out.append(
                (
                    QRect(
                        int(round(cx0 / dpr)) + self.sel.left(),
                        int(round(cy0 / dpr)) + self.sel.top(),
                        max(4, int(round((cx1 - cx0) / dpr))),
                        max(4, int(round((cy1 - cy0) / dpr))),
                    ),
                    text,
                )
            )
        return out

    def _enter_text_mode(self):
        from ..ocr.engine import OcrEngine
        from ..ocr.worker import OcrRunner

        if self.long_active:
            return
        if self.sel.isNull() or self.sel.width() < 2:
            return
        if self._ocr_ready:
            return
        img = self.render()
        if img is None or img.isNull():
            return
        if not OcrEngine.available():
            QMessageBox.warning(
                None,
                "文字识别不可用",
                "缺少本地 OCR 组件：%s" % OcrEngine.error_text(),
            )
            return
        from ..logbook import trace

        trace("text mode: submit %dx%d" % (img.width(), img.height()))
        runner = OcrRunner.instance()
        for sig, slot in (
            (runner.finished, self._on_text_blocks),
            (runner.progressed, self._on_text_progress),
        ):
            try:
                sig.disconnect(slot)
            except Exception:
                pass
            sig.connect(slot)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self._ocr_ready = True
        self.text_blocks = []
        self.text_src = ""
        self._ensure_text_layer()
        self.text_layer.set_loading()
        trace("text mode: layer loading")
        self._ocr_ready = False
        self._show_ocr_tip("正在识别文字…")
        self._ocr_job = runner.submit(img, "tiled")

    def _show_ocr_tip(self, text):
        if self._ocr_tip is None:
            tip = QLabel(self)
            tip.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            tip.setStyleSheet(
                "QLabel{background:rgba(20,22,28,238);color:#e8ecf6;"
                "border:1px solid rgba(255,255,255,46);border-radius:6px;"
                "padding:6px 14px;}"
            )
            tip.setFont(QFont("Microsoft YaHei UI", 10))
            self._ocr_tip = tip
        self._ocr_tip.setText(text)
        self._ocr_tip.adjustSize()
        g = self.sel if not self.sel.isNull() else self.rect()
        x = g.center().x() - self._ocr_tip.width() // 2
        y = g.center().y() - self._ocr_tip.height() // 2
        self._ocr_tip.move(max(8, x), max(8, y))
        self._ocr_tip.show()
        self._ocr_tip.raise_()

    def _hide_ocr_tip(self):
        if self._ocr_tip is not None:
            self._ocr_tip.hide()

    def _on_text_progress(self, job, done, total):
        if not job or job != self._ocr_job:
            return
        self._show_ocr_tip("正在识别文字 %d/%d" % (done, max(1, total)))

    def _on_text_blocks(self, job, blocks, err):
        from ..logbook import trace

        from ..ocr.worker import _mem_mb

        trace("text mode: done job=%s blocks=%d err=%s mem=%s"
              % (job, len(blocks or []), err, _mem_mb()))
        if not job or job != self._ocr_job:
            return
        self._ocr_job = 0
        self._hide_ocr_tip()
        QApplication.restoreOverrideCursor()
        if err:
            QMessageBox.warning(None, "识别失败", err)
            return
        if not blocks:
            self.notify.emit("这一块没有识别到文字")
            return
        try:
            rows = self._rows_from_blocks(blocks)
            text = _clean_text("\n".join(t for _, t in rows if (t or "").strip()))
            self.text_blocks = rows
            self.text_src = text
            self._ocr_ready = True
            trace("text mode: rows=%d" % len(rows))
            self._ensure_text_layer()
            trace("text mode: layer ready")
            self.text_layer.set_text(text)
            trace("text mode: text set %d chars" % len(text))
            self.setCursor(Qt.IBeamCursor)
            self._update_bar_pos()
            self._paint_n = 0
            self.update()
            trace("text mode: painted request")
        except Exception as e:
            trace("text mode: fail %s: %s" % (type(e).__name__, e))

    def _ensure_text_layer(self):
        if self.text_layer is None:
            self.text_layer = _reuse("text_layer", TextLayer, self)
            self.text_layer.selectionChanged.connect(self._on_text_sel)
            self.text_layer.copyRequested.connect(self._on_text_copy)
            self.text_layer.translateRequested.connect(
                lambda t: self._open_lang_bar(t, inplace=False)
            )
            self.text_layer.closeRequested.connect(self._exit_text_mode)
        self.text_layer.show()
        self.text_layer.raise_()
        self._layout_text_layer()

    def _layout_text_layer(self):
        p = self.text_layer
        if p is None:
            return
        w = max(320, min(self.sel.width() - 12, 760))
        h = max(190, min(self.sel.height() - 12, 540))
        x = self.sel.left() + max(4, (self.sel.width() - w) // 2)
        y = self.sel.top() + max(4, (self.sel.height() - h) // 2)
        x = int(max(6, min(x, self.width() - w - 6)))
        y = int(max(6, min(y, self.height() - h - 6)))
        p.setGeometry(x, y, int(w), int(h))

    def _on_text_sel(self, has):
        if not has:
            if self.sel_bar is not None:
                self.sel_bar.hide()
            return
        text = self.text_layer.selected() if self.text_layer else ""
        if not (text or "").strip():
            if self.sel_bar is not None:
                self.sel_bar.hide()
            return
        if self.sel_bar is None:
            self.sel_bar = _reuse("sel_bar", SelBar, self)
            self.sel_bar.copyClicked.connect(
                lambda t: self.notify.emit("已复制 %d 个字符" % len(t or ""))
            )
            self.sel_bar.translateClicked.connect(
                lambda t: self._open_lang_bar(t, inplace=False)
            )
        self.sel_bar.set_payload(text)
        self.sel_bar.adjustSize()
        anchor = self.text_layer.selection_rect()
        place_near(self.sel_bar, anchor, self, self.sel_bar.sizeHint(), prefer="below")
        self.sel_bar.show()
        self.sel_bar.raise_()

    def _on_text_copy(self, text):
        self.notify.emit("已复制 %d 个字符" % len(text or ""))

    def _open_lang_bar(self, payload, inplace=False):
        if self.lang_bar is None:
            self.lang_bar = _reuse("lang_bar", LangBar, self)
            self.lang_bar.go.connect(self._run_translate)
            self.lang_bar.closed.connect(self._close_lang_bar)
        self._trans_payload = payload or ""
        self._trans_inplace = bool(inplace)
        self.lang_bar.set_src("")
        self.lang_bar.set_dst(CFG.get("translate_to") or "zh")
        self.lang_bar.set_busy(False)
        self.lang_bar.show()
        self.lang_bar.raise_()
        self._layout_lang_bar()

    def _close_lang_bar(self):
        if self.lang_bar is not None:
            self.lang_bar.hide()

    def _layout_lang_bar(self):
        p = self.lang_bar
        if p is None:
            return
        w = 424
        h = 44
        x = self.sel.left()
        y = self.sel.bottom() + 14
        if self.sel_bar is not None and self.sel_bar.isVisible():
            g = self.sel_bar.geometry()
            x = g.left()
            y = g.bottom() + 8
        elif self.bar is not None and self.bar.isVisible():
            g = self.bar.geometry()
            x = g.left()
            y = g.top() - h - 8
        x = int(max(6, min(x, self.width() - w - 6)))
        y = int(max(6, min(y, self.height() - h - 6)))
        p.setGeometry(x, y, w, h)

    def _run_translate(self, src, dst):
        from ..ocr.translate import has_model, translate

        if not has_model(dst):
            self._close_lang_bar()
            QMessageBox.warning(
                None,
                "无法翻译",
                "没找到离线翻译模型。\n把 models 文件夹放到软件同目录（与 exe 同级）后重试。",
            )
            return
        if self._trans_inplace:
            self._translate_card(src, dst)
            return
        text = (self._trans_payload or "").strip()
        if not text:
            self._close_lang_bar()
            return
        if self.lang_bar is not None:
            self.lang_bar.set_busy(True)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        out = ""
        try:
            out = translate(text, dst, src=src or None)
        except Exception as e:
            out = "翻译失败：%s" % e
        finally:
            QApplication.restoreOverrideCursor()
        if self.lang_bar is not None:
            self.lang_bar.set_busy(False)
        self._show_result(out)
        self.update()

    def _show_result(self, text):
        if self.result_box is None:
            self.result_box = _reuse("result_box", ResultBox, self)
            self.result_box.closeRequested.connect(lambda: self.result_box.hide())
        self.result_box.set_text(text, "译文")
        self._layout_result_box()
        self.result_box.show()
        self.result_box.raise_()

    def _layout_result_box(self):
        p = self.result_box
        if p is None:
            return
        w = 424
        h = 300
        x = self.sel.left()
        y = self.sel.bottom() + 14
        if self.lang_bar is not None and self.lang_bar.isVisible():
            g = self.lang_bar.geometry()
            x = g.left()
            y = g.bottom() + 8
        x = int(max(6, min(x, self.width() - w - 6)))
        y = int(max(6, min(y, self.height() - h - 6)))
        p.setGeometry(x, y, w, h)

    def _translate_card(self, src, dst):
        try:
            self._translate_card_run(src, dst)
        except Exception as e:
            if self.lang_bar is not None:
                self.lang_bar.set_busy(False)
            self._close_lang_bar()
            self.notify.emit("翻译失败：%s" % e)

    def _translate_card_run(self, src, dst):
        orig_sel = QRect(self.sel)
        try:
            self._translate_card_body(src, dst)
        finally:
            self.sel = orig_sel

    def _translate_card_body(self, src, dst):
        from ..ocr.engine import OcrEngine
        from ..ocr.translate import translate

        dpr = self.sel_dpr or 1.0
        m = int(round(10 * dpr))
        orig_sel = QRect(self.sel)
        exp = QRect(self.sel).adjusted(-m, -m, m, m).intersected(self.vrect)
        if exp.width() >= self.sel.width() + 2 and exp.height() >= self.sel.height() + 2:
            self.sel = exp
        img = self.render()
        if img is None or img.isNull():
            self._close_lang_bar()
            return
        if self.lang_bar is not None:
            self.lang_bar.set_busy(True)
            self.lang_bar.repaint()
        QApplication.processEvents()
        blocks = []
        err = ""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            blocks = OcrEngine.recognize_best(img)
        except Exception as e:
            err = str(e)
        finally:
            QApplication.restoreOverrideCursor()
        if not blocks:
            if self.lang_bar is not None:
                self.lang_bar.set_busy(False)
            self._close_lang_bar()
            self.notify.emit("识别失败：%s" % err if err else "这一块没有识别到文字")
            return
        rows = self._merge_line_rows(self._rows_from_blocks(blocks))
        src_img = self._retype_source()
        try:
            rows = self._refine_rows(src_img, rows)
        except Exception:
            pass
        if src_img is not None:
            try:
                rows = rows + self._leftover_rows(src_img, rows, dst, src)
            except Exception:
                pass
        rows.sort(key=lambda x: (x[0].top(), x[0].left()))
        paras = []
        styles = []
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        try:
            for r, text in self._group_paragraphs(rows):
                t = (text or "").strip()
                if not t:
                    continue
                try:
                    new = translate(t, dst, src=src or None)
                except Exception:
                    continue
                new = (new or "").strip()
                if not new or new == t or not _has_word(new):
                    continue
                paras.append(new)
                if src_img is not None:
                    try:
                        st = retype_engine.analyze_region(src_img, self._retype_to_phys(r)) or {}
                    except Exception:
                        st = {}
                    if st:
                        styles.append((int(st.get("size_px") or 0), st))
        finally:
            QApplication.restoreOverrideCursor()
        if self.lang_bar is not None:
            self.lang_bar.set_busy(False)
        self._close_lang_bar()
        if not paras:
            self.notify.emit("没有可翻译的文字")
            return
        card = self._translate_card_image(paras, styles)
        if card is None or card.isNull():
            self.notify.emit("译文生成失败")
            return
        pos = self.sel.topLeft() + self.vrect.topLeft()
        self.translated.emit(card, pos, "\n\n".join(paras))
        self.finish()

    def _refine_rows(self, src_img, rows):
        from ..ocr.engine import OcrEngine, qimage_to_rgb_array

        if src_img is None:
            return rows
        arr = src_img if isinstance(src_img, np.ndarray) else qimage_to_rgb_array(src_img)
        if arr is None:
            return rows
        sh, sw = arr.shape[:2]
        out = []
        for r, text in rows:
            q = self._retype_to_phys(r)
            m = 6
            x0 = max(0, int(q[0]) - m)
            y0 = max(0, int(q[1]) - m)
            x1 = min(sw, int(q[2]) + m)
            y1 = min(sh, int(q[3]) + m)
            best = text
            if x1 - x0 > 8 and y1 - y0 > 6:
                crop = np.ascontiguousarray(arr[y0:y1, x0:x1])
                ch, cw = crop.shape[:2]
                buf = crop.tobytes()
                img = QImage(buf, cw, ch, cw * 3, QImage.Format_RGB888).copy()
                try:
                    got = OcrEngine.recognize_blocks_big(img, 2.5)
                except Exception:
                    got = []
                cand = "".join(str(b[1]) for b in got if str(b[1]).strip()).strip()
                score = max([float(b[2] or 0) for b in got], default=0.0)
                cur = (text or "").strip()
                if cand and cand != cur and score >= 0.5:
                    if not cur or cand.endswith(cur) or cand.startswith(cur):
                        best = cand
            out.append((r, best))
        return out

    def _merge_line_rows(self, rows):
        items = [(QRect(r), (t or "").strip()) for r, t in rows if (t or "").strip()]
        if not items:
            return []
        items.sort(key=lambda x: (x[0].top(), x[0].left()))
        bands = []
        for r, t in items:
            placed = False
            for band in bands:
                last = band[-1][0]
                ov = min(last.bottom(), r.bottom()) - max(last.top(), r.top())
                hh = max(4, min(last.height(), r.height()))
                if ov >= hh * 0.45:
                    band.append((r, t))
                    placed = True
                    break
            if not placed:
                bands.append([(r, t)])
        out = []
        for band in bands:
            band.sort(key=lambda x: x[0].left())
            run = [band[0]]
            for r, t in band[1:]:
                gap = r.left() - run[-1][0].right()
                hh = max(4, min(r.height(), run[-1][0].height()))
                if gap <= max(14, int(hh * 1.6)):
                    run.append((r, t))
                else:
                    out.append(run)
                    run = [(r, t)]
            out.append(run)
        lines = []
        for run in out:
            box = QRect(run[0][0])
            text = run[0][1]
            for r, t in run[1:]:
                if _is_latin(text[-1:]) and _is_latin(t[:1]):
                    text = text + " " + t
                else:
                    text = text + t
                box = box.united(r)
            lines.append((box, text))
        return lines
    def _group_paragraphs(self, rows):
        items = [(QRect(r), (t or "").strip()) for r, t in rows if (t or "").strip()]
        if not items:
            return []
        items.sort(key=lambda x: (x[0].top(), x[0].left()))
        groups = []
        for r, t in items:
            if groups:
                last = groups[-1][-1][0]
                hh = max(6, min(last.height(), r.height()))
                gap = r.top() - last.bottom()
                limit = max(10, int(hh * 0.85))
                head = groups[-1][-1][1].rstrip()
                if len(head) >= 12 and head[-1:] not in "。！？!?.:：；;…）)":
                    limit = max(10, int(hh * 1.65))
                if gap > -int(hh * 0.35) and gap <= limit:
                    groups[-1].append((r, t))
                    continue
            groups.append([(r, t)])
        out = []
        for grp in groups:
            box = QRect(grp[0][0])
            text = grp[0][1]
            for r, t in grp[1:]:
                if _is_latin(text[-1:]) and _is_latin(t[:1]):
                    text = text + " " + t
                else:
                    text = text + t
                box = box.united(r)
            out.append((box, text))
        return out

    def _translate_card_image(self, paras, styles):
        dpr = self.sel_dpr or 1.0
        size = 0.0
        if styles:
            styles.sort(key=lambda x: -x[0])
            size = float(styles[0][0] or 0)
        if size <= 0:
            size = 22.0 * dpr
        size = max(16.0 * dpr, min(29.0 * dpr, size * 1.02))
        w_card = int(max(380 * dpr, self.sel.width() * dpr))
        w_card = int(min(w_card, 900 * dpr))
        margin = int(round(20 * dpr))
        cap_h = int(max(300 * dpr, (self.height() - 80) * dpr))
        head_h = int(round(size * 1.5))
        bg = (247, 248, 250)
        fg = (26, 27, 31)
        muted = (128, 132, 140)
        edge = (219, 222, 228)
        cur = size
        body = None
        tw = w_card - 2 * margin
        for _ in range(10):
            text = self._wrap_paragraphs(paras, "msyh", cur, False, tw)
            body = retype_engine.render_text_layer(text, "msyh", cur, fg, False, 0.0, "left")
            if body is None:
                return None
            if body.width + 2 * margin <= w_card and body.height + head_h + 2 * margin <= cap_h:
                break
            if cur <= 14.0 * dpr:
                break
            cur = max(14.0 * dpr, cur * 0.92)
        cw = int(min(w_card, max(int(380 * dpr), body.width + 2 * margin)))
        chh = int(body.height + head_h + 2 * margin)
        card = Image.new("RGB", (cw, chh), bg)
        d = ImageDraw.Draw(card)
        try:
            lf = ImageFont.truetype(
                os.path.join(retype_engine.FONT_DIR, "msyh.ttc"), max(10, int(round(size * 0.6)))
            )
            d.text((margin, margin + int(round(size * 0.12))), "译文", font=lf, fill=muted)
        except Exception:
            pass
        card.paste(body, (margin, margin + head_h), body)
        d.rectangle([0, 0, cw - 1, chh - 1], outline=edge)
        return retype_engine.rgb_qimg(np.asarray(card))

    def _wrap_paragraphs(self, paras, font_key, size, bold, max_w):
        out = []
        for i, p in enumerate(paras):
            if i:
                out.append("")
            try:
                out.extend(retype_engine.layout_text(p, font_key, size, bold, 0.0, max_w))
            except Exception:
                out.append(p)
        return "\n".join(out)

    def _on_lang_changed(self, to):
        CFG["translate_to"] = to
        try:
            CFG.save()
        except Exception:
            pass

    def _exit_text_mode(self):
        from ..logbook import trace

        trace("exit text: begin")
        self._ocr_ready = False
        self.text_blocks = []
        self.text_hover = -1
        self.text_src = ""
        try:
            fw = QApplication.focusWidget()
        except Exception:
            fw = None
        if fw is not None:
            try:
                self.setFocus(Qt.OtherFocusReason)
                fw.clearFocus()
            except Exception:
                pass
            try:
                QApplication.inputMethod().reset()
            except Exception:
                pass
        trace("exit text: focus moved")
        for w in (self.text_layer, self.sel_bar, self.lang_bar, self.result_box):
            if w is None:
                continue
            try:
                w.hide()
            except Exception:
                pass
        trace("exit text: widgets hidden")
        self.setCursor(Qt.CrossCursor)
        self._ev_left = 40
        QTimer.singleShot(0, self.update)
        trace("exit text: done")

    def _block_at(self, pos):
        for i, b in enumerate(self.text_blocks):
            if b[0].contains(pos):
                return i
        return -1

    def _selected_text(self):
        return self.text_src

    def _on_lang_changed(self, to):
        CFG["translate_to"] = to
        try:
            CFG.save()
        except Exception:
            pass

    def do_retype(self):
        if self.sel.isNull() or self.sel.width() < 4 or self.sel.height() < 4:
            self._toast("请先框选要改字的区域", QPoint(self.width() // 2, 60))
            return
        self._enter_retype_mode()

    def _retype_source(self):
        if self.retype_src is None:
            g = self.sel.translated(self.vrect.topLeft())
            img = crop_logical(self.shots, g, self.sel_dpr)
            if img.isNull():
                return None
            patches = [it for it in self.items if it.get("kind") == "retype"]
            if patches:
                dpr = self.sel_dpr or 1.0
                canvas = img.convertToFormat(QImage.Format_RGB888)
                p = QPainter(canvas)
                p.setRenderHint(QPainter.SmoothPixmapTransform, True)
                for it in patches:
                    r = it.get("extra", {}).get("rect")
                    n = it.get("extra", {}).get("patch")
                    if r is None or n is None:
                        continue
                    p.drawImage(
                        QRectF(r.x() * dpr, r.y() * dpr, r.width() * dpr, r.height() * dpr), n
                    )
                p.end()
                img = canvas
            self.retype_src = retype_engine.qimg_rgb(img)
        return self.retype_src

    def _enter_retype_mode(self):
        if self.long_active:
            return
        if self.sel.isNull() or self.sel.width() < 4 or self.sel.height() < 4:
            return
        if self.text_layer is not None and self.text_layer.isVisible():
            self._exit_text_mode()
        self.retype_on = True
        self.retype_drag = None
        self.retype_start = None
        self.retype_lasso = []
        self.retype_preview = None
        self.retype_region = None
        self.retype_ink = None
        self.retype_sel = -1
        self.retype_hover = -1
        self.retype_blocks = []
        self.retype_src = None
        self._ensure_retype_panel()
        self.retype_panel.set_idle()
        self.setCursor(Qt.CrossCursor)
        self._update_bar_pos()
        self.update()

    def _merge_retype_blocks(self, items):
        if not items:
            return []
        rows = []
        for b in sorted(items, key=lambda x: (x["rect"].top(), x["rect"].left())):
            placed = False
            for row in rows:
                ref = row[-1]["rect"]
                ov = min(ref.bottom(), b["rect"].bottom()) - max(ref.top(), b["rect"].top())
                h = max(4, min(ref.height(), b["rect"].height()))
                gap = b["rect"].left() - ref.right()
                if ov >= h * 0.5 and gap < max(10, h * 1.6):
                    row.append(b)
                    placed = True
                    break
            if not placed:
                rows.append([b])
        out = []
        for row in rows:
            row.sort(key=lambda x: x["rect"].left())
            rect = QRect(row[0]["rect"])
            text = row[0]["text"]
            phys = list(row[0]["phys"])
            score = row[0].get("score") or 0.0
            for b in row[1:]:
                gap = b["rect"].left() - rect.right()
                sep = " " if gap > max(3, int(rect.height() * 0.16)) else ""
                text = text + sep + b["text"]
                rect = rect.united(b["rect"])
                phys[0] = min(phys[0], b["phys"][0])
                phys[1] = min(phys[1], b["phys"][1])
                phys[2] = max(phys[2], b["phys"][2])
                phys[3] = max(phys[3], b["phys"][3])
                score = max(score, b.get("score") or 0.0)
            out.append(
                {
                    "rect": rect,
                    "phys": (int(phys[0]), int(phys[1]), int(phys[2]), int(phys[3])),
                    "text": text,
                    "score": score,
                }
            )
        return out

    def _merged_box(self, merged, pr):
        boxes = [m.get("phys") for m in merged if m.get("phys")]
        if not boxes:
            return None
        x0 = min(int(b[0]) for b in boxes) - 3
        y0 = min(int(b[1]) for b in boxes) - 3
        x1 = max(int(b[2]) for b in boxes) + 3
        y1 = max(int(b[3]) for b in boxes) + 3
        x0 = max(int(pr[0]), x0)
        y0 = max(int(pr[1]), y0)
        x1 = min(int(pr[2]), x1)
        y1 = min(int(pr[3]), y1)
        if x1 - x0 < 6 or y1 - y0 < 6:
            return None
        return (x0, y0, x1, y1)

    def _ensure_retype_panel(self):
        if self.retype_panel is None:
            self.retype_panel = _reuse("retype_panel", RetypePanel, self)
            self.retype_panel.changed.connect(self._retype_preview)
            self.retype_panel.applyRequested.connect(self._retype_apply)
            self.retype_panel.closeRequested.connect(self._exit_retype_mode)
            self.retype_panel.shapeChanged.connect(self._retype_shape_changed)
            self.retype_panel.set_shape("rect")
        self.retype_panel.show()
        self.retype_panel.raise_()
        self._layout_retype_panel()

    def _retype_shape_changed(self, key):
        if self.retype_region is not None:
            self._retype_preview()

    def _layout_retype_panel(self):
        p = self.retype_panel
        if p is None:
            return
        w = 336
        h = min(p.pref_height(w), max(240, self.height() - 24))
        bar = self.bar.geometry() if (self.bar and self.bar.isVisible()) else None
        pad = 12
        ys = [self.sel.top()]
        if bar is not None:
            ys.append(bar.top() - h - 8)
            ys.append(bar.bottom() + 8)
        ys.append(self.height() - h - 10)
        cands = []
        for cx in (self.sel.right() + pad, self.sel.left() - w - pad):
            if cx >= 6 and cx + w <= self.width() - 6:
                for cy in ys:
                    cands.append((cx, cy))
        cands.append((self.sel.left(), self.sel.top() - h - pad))
        if bar is not None:
            cands.append((self.sel.left(), bar.bottom() + 8))
        cands.append((self.sel.left() + pad, self.sel.bottom() + pad + (bar.height() + 18 if bar else 0)))
        cands.append((self.width() - w - 10, self.height() - h - 10))
        chosen = None
        for cx, cy in cands:
            cx = int(max(6, min(cx, self.width() - w - 6)))
            cy = int(max(6, min(cy, self.height() - h - 6)))
            r = QRect(cx, cy, w, h)
            if bar is not None and r.intersects(bar.adjusted(-4, -4, 4, 4)):
                continue
            chosen = r
            break
        if chosen is None:
            cy = int(max(6, self.height() - h - 10))
            chosen = QRect(int(max(6, self.width() - w - 10)), cy, w, h)
        p.setGeometry(chosen)

    def _retype_block_at(self, pos):
        for i, b in enumerate(self.retype_blocks):
            if b["rect"].adjusted(-2, -2, 2, 2).contains(pos):
                return i
        return -1

    def _retype_to_phys(self, rect):
        dpr = self.sel_dpr or 1.0
        x0 = int(round((rect.left() - self.sel.left()) * dpr))
        y0 = int(round((rect.top() - self.sel.top()) * dpr))
        x1 = int(round((rect.right() + 1 - self.sel.left()) * dpr))
        y1 = int(round((rect.bottom() + 1 - self.sel.top()) * dpr))
        return x0, y0, max(x0 + 1, x1), max(y0 + 1, y1)

    def _retype_pick(self, idx):
        if idx < 0 or idx >= len(self.retype_blocks):
            return
        b = self.retype_blocks[idx]
        style = {}
        src = self._retype_source()
        if src is not None:
            style = retype_engine.analyze_region(src, b["phys"]) or {}
        style.setdefault("align", "left")
        self.retype_sel = idx
        self.retype_region = QRect(b["rect"])
        self.retype_lasso = []
        self.retype_ink = style.get("ink_box")
        self.retype_panel.load_style(style, b["text"])
        self.retype_panel.set_source(b["text"], len(self.retype_blocks))
        self._retype_preview()

    def _retype_press(self, e):
        pos = e.position().toPoint()
        self._mouse = pos
        if e.button() == Qt.RightButton:
            self._exit_retype_mode()
            return
        if e.button() != Qt.LeftButton:
            return
        if not self.sel.contains(pos):
            return
        shape = self.retype_panel.shape() if self.retype_panel else "rect"
        self.retype_start = pos
        self.retype_drag = QRect(pos, QSize(1, 1))
        self.retype_lasso = [QPoint(pos)] if shape == "lasso" else []
        self.retype_preview = None
        self.update()

    def _retype_move(self, e):
        pos = e.position().toPoint()
        self._mouse = pos
        if self.retype_drag is not None:
            self.retype_drag = QRect(self.retype_start, pos).normalized()
            shape = self.retype_panel.shape() if self.retype_panel else "rect"
            if shape == "lasso":
                last = self.retype_lasso[-1] if self.retype_lasso else None
                if last is None or abs(last.x() - pos.x()) + abs(last.y() - pos.y()) >= 2:
                    self.retype_lasso.append(QPoint(pos))
            self.update()
            return

    def _retype_release(self, e):
        if self.retype_drag is None:
            return
        pos = e.position().toPoint()
        rect = QRect(self.retype_start, pos).normalized()
        shape = self.retype_panel.shape() if self.retype_panel else "rect"
        lasso = list(self.retype_lasso) if shape == "lasso" else []
        self.retype_drag = None
        self.retype_start = None
        if shape == "lasso":
            self.retype_lasso = []
            pts = [p for p in lasso]
            if len(pts) >= 2:
                last = pts[-1]
                if abs(last.x() - pos.x()) + abs(last.y() - pos.y()) >= 2:
                    pts.append(QPoint(pos))
            box = self._lasso_box(pts)
            if len(pts) < 4 or box is None or box.width() < 8 or box.height() < 8:
                self.update()
                return
            if self._lasso_perimeter(pts) < 26:
                self.update()
                return
            self._retype_free_done(box, pts)
            return
        if rect.width() < 5 or rect.height() < 5:
            self.update()
            return
        self._retype_free_done(rect, [])

    def _lasso_box(self, pts):
        if not pts:
            return None
        xs = [p.x() for p in pts]
        ys = [p.y() for p in pts]
        r = QRect(QPoint(min(xs), min(ys)), QPoint(max(xs), max(ys))).normalized()
        r = QRect(r.left(), r.top(), max(1, r.width()), max(1, r.height()))
        r = r.intersected(self.sel)
        if r.isNull() or r.width() < 4 or r.height() < 4:
            return None
        return r

    def _lasso_perimeter(self, pts):
        total = 0.0
        for i in range(1, len(pts)):
            total += abs(pts[i].x() - pts[i - 1].x()) + abs(pts[i].y() - pts[i - 1].y())
        return total

    def _retype_free_done(self, rect, lasso=None):
        from ..ocr.engine import OcrEngine

        rect = QRect(rect).intersected(self.sel)
        if rect.width() < 5 or rect.height() < 5:
            self.retype_lasso = []
            self.update()
            return
        src = self._retype_source()
        if src is None:
            return
        pr = self._retype_to_phys(rect)
        style = retype_engine.analyze_region(src, pr) or {}
        style.setdefault("align", "left")
        text = ""
        if OcrEngine.available():
            QApplication.setOverrideCursor(Qt.WaitCursor)
            if self.retype_panel is not None:
                self.retype_panel.set_busy(True)
            QApplication.processEvents()
            try:
                sub = src[max(0, pr[1]):pr[3], max(0, pr[0]):pr[2]]
                if sub.size:
                    dpr = self.sel_dpr or 1.0
                    probe = sub
                    if lasso and len(lasso) >= 3:
                        probe = self._lasso_mask_sub(sub, pr, lasso)
                        masked = src.copy()
                        masked[max(0, pr[1]):pr[3], max(0, pr[0]):pr[2]] = probe
                        inner = retype_engine.analyze_region(masked, pr) or {}
                        if inner.get("ink_box"):
                            style = inner
                            style.setdefault("align", "left")
                    got = OcrEngine.recognize_blocks_big(retype_engine.rgb_qimg(probe))
                    rows = []
                    for box, t, score in got:
                        bx, by, bw, bh = box
                        rows.append(
                            {
                                "rect": QRect(
                                    int(round(bx / dpr)) + rect.left(),
                                    int(round(by / dpr)) + rect.top(),
                                    max(4, int(round(bw / dpr))),
                                    max(4, int(round(bh / dpr))),
                                ),
                                "phys": (int(bx), int(by), int(bx + bw), int(by + bh)),
                                "text": t,
                                "score": score,
                            }
                        )
                    merged = self._merge_retype_blocks(rows)
                    text = "\n".join(m["text"] for m in merged if (m["text"] or "").strip())
                    box = self._merged_box(merged, pr)
                    if box is not None:
                        style["ink_box"] = box
                        if not lasso:
                            detail = retype_engine.analyze_region(src, box) or {}
                            for k in ("size_px", "color", "bold", "bg", "density", "ink_w", "lines"):
                                if detail.get(k) is not None:
                                    style[k] = detail[k]
                    hit = retype_engine.match_font(src if not lasso else masked, box or pr, text)
                    if hit:
                        style["font"] = hit["font"]
                        style["bold"] = hit["bold"]
                        style["font_score"] = round(float(hit["score"]), 3)
            except Exception as ex:
                text = ""
                self.notify.emit("文字识别失败：%s" % ex)
            finally:
                QApplication.restoreOverrideCursor()
                if self.retype_panel is not None:
                    self.retype_panel.set_busy(False)
        self.retype_sel = -1
        self.retype_region = QRect(rect)
        self.retype_lasso = list(lasso or [])
        self.retype_ink = style.get("ink_box")
        self.retype_panel.load_style(style, text)
        self.retype_panel.set_source(text)
        self._retype_preview()
        self.retype_panel.focus_text()

    def _lasso_mask_sub(self, sub, pr, lasso):
        dpr = self.sel_dpr or 1.0
        pts = [
            (
                (float(p.x()) - self.sel.left()) * dpr - pr[0],
                (float(p.y()) - self.sel.top()) * dpr - pr[1],
            )
            for p in lasso
        ]
        h, w = sub.shape[:2]
        try:
            from PIL import Image, ImageDraw, ImageFilter

            m = Image.new("L", (w, h), 0)
            ImageDraw.Draw(m).polygon(pts, fill=255)
            brush = int(round(max(3, self.retype_brush * dpr * 0.5)))
            m = m.filter(ImageFilter.MaxFilter(brush * 2 + 1))
            mask = np.array(m, dtype=np.uint8) > 0
        except Exception:
            return sub
        if not mask.any():
            return sub
        out = sub.copy()
        border = np.concatenate([out[0, :, :], out[-1, :, :], out[:, 0, :], out[:, -1, :]])
        bg = np.median(border, axis=0)
        out[~mask] = bg
        return out

    def _retype_preview(self):
        if not self.retype_on or self.retype_region is None or self.retype_panel is None:
            return
        src = self._retype_source()
        if src is None:
            return
        pr = self._retype_to_phys(self.retype_region)
        dpr = self.sel_dpr or 1.0
        lasso = None
        if self.retype_lasso:
            lasso = [
                ((p.x() - self.sel.left()) * dpr, (p.y() - self.sel.top()) * dpr)
                for p in self.retype_lasso
            ]
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            brush = 1 if lasso else 0
            patch, win = retype_engine.make_patch(
                src,
                pr,
                self.retype_panel.shape(),
                lasso,
                self.retype_panel.text(),
                self.retype_panel.params(),
                self.retype_ink,
                True,
                brush,
            )
        except Exception as e:
            patch, win = None, None
            self.notify.emit("改字预览失败：%s" % e)
        finally:
            QApplication.restoreOverrideCursor()
        if patch is None:
            self.retype_preview = None
            self.update()
            return
        q = retype_engine.rgb_qimg(patch)
        lr = QRect(
            int(round(win[0] / dpr)),
            int(round(win[1] / dpr)),
            max(1, int(round((win[2] - win[0]) / dpr))),
            max(1, int(round((win[3] - win[1]) / dpr))),
        )
        self.retype_preview = (q, lr)
        self.update()

    def _retype_apply(self):
        if self.retype_preview is None or self.retype_region is None:
            return
        q, lr = self.retype_preview
        it = new_item("retype", self.color, self.stroke)
        it["extra"]["rect"] = QRectF(lr)
        it["extra"]["patch"] = q.copy()
        it["extra"]["text"] = self.retype_panel.text() if self.retype_panel else ""
        self._push_undo()
        self.items.insert(0, it)
        self.retype_src = None
        self.retype_preview = None
        self.retype_region = None
        self.retype_lasso = []
        self.retype_sel = -1
        self.retype_ink = None
        if self.retype_panel is not None:
            self.retype_panel.set_idle()
        tip = lr.translated(self.sel.topLeft())
        self._toast("已应用改字", QPoint(tip.center().x(), tip.top()))
        self.update()

    def _paint_retype(self, p):
        from PySide6.QtGui import QPainterPath

        p.save()
        if self.retype_preview is not None:
            q, lr = self.retype_preview
            p.setRenderHint(QPainter.SmoothPixmapTransform, True)
            p.drawImage(lr.translated(self.sel.topLeft()), q)
        if self.retype_region is not None and self.retype_preview is None:
            if len(self.retype_lasso) >= 3:
                from PySide6.QtGui import QPainterPath

                path = QPainterPath(self.retype_lasso[0])
                for pt in self.retype_lasso[1:]:
                    path.lineTo(pt)
                path.closeSubpath()
                p.setPen(QPen(QColor(45, 108, 255, 240), 1.4, Qt.DashLine))
                p.setBrush(QColor(45, 108, 255, 30))
                p.drawPath(path)
            else:
                p.setPen(QPen(QColor(45, 108, 255, 220), 1, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(self.retype_region)
        if self.retype_drag is not None:
            shape = self.retype_panel.shape() if self.retype_panel else "rect"
            r = self.retype_drag.normalized()
            if shape == "lasso" and len(self.retype_lasso) >= 2:
                self._paint_brush(p)
            elif shape == "lasso":
                p.setPen(QPen(QColor(45, 108, 255, 240), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(r)
            elif shape == "ellipse":
                p.setPen(QPen(QColor(45, 108, 255, 240), 1, Qt.DashLine))
                p.setBrush(QColor(45, 108, 255, 36))
                p.drawEllipse(r)
            elif shape == "round":
                p.setPen(QPen(QColor(45, 108, 255, 240), 1, Qt.DashLine))
                p.setBrush(QColor(45, 108, 255, 36))
                p.drawRoundedRect(r, 6, 6)
            else:
                p.setPen(QPen(QColor(45, 108, 255, 240), 1, Qt.DashLine))
                p.setBrush(QColor(45, 108, 255, 36))
                p.drawRect(r)
        p.restore()

    def _paint_brush(self, p):
        from PySide6.QtGui import QPainterPath

        pts = self.retype_lasso
        stroke = QPainterPath(pts[0])
        for pt in pts[1:]:
            stroke.lineTo(pt)
        w = max(2.2, self.retype_brush * 0.30)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(45, 108, 255, 46), w * 1.9,
                     Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(stroke)
        p.setPen(QPen(QColor(58, 122, 255, 245), w,
                     Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(stroke)
        if len(pts) >= 4:
            closed = QPainterPath(pts[0])
            for pt in pts[1:]:
                closed.lineTo(pt)
            closed.closeSubpath()
            p.setBrush(QColor(45, 108, 255, 16))
            p.setPen(QPen(QColor(96, 152, 255, 170), 1.2, Qt.DashLine))
            p.drawPath(closed)

    def _exit_retype_mode(self):
        self.retype_on = False
        self.retype_blocks = []
        self.retype_hover = -1
        self.retype_sel = -1
        self.retype_drag = None
        self.retype_start = None
        self.retype_lasso = []
        self.retype_preview = None
        self.retype_region = None
        self.retype_ink = None
        self.retype_src = None
        if self.retype_panel is not None:
            self.retype_panel.hide()
        self.setCursor(Qt.CrossCursor)
        self.update()

    def _begin_draw(self, pos):
        tool = self.tool
        local = QPoint(pos.x() - self.sel.left(), pos.y() - self.sel.top())
        if tool in ("text",):
            self._start_text(local)
            return
        if tool in ("number",):
            self.number_counter += 1
            it = new_item("number", self.color, self.stroke)
            it["pts"] = [QPointF(local)]
            it["text"] = str(self.number_counter)
            it["size"] = max(22, self.font_size + 4)
            self._push_undo()
            self.items.append(it)
            self.update()
            QTimer.singleShot(30, lambda item=it: self._open_number_note(item))
            return
        if tool == "picker":
            g = pos + self.vrect.topLeft()
            dpr = self._dpr_for_global(g)
            for s in self.shots:
                if s.rect.contains(g):
                    px = int((g.x() - s.rect.x()) * s.dpr)
                    py = int((g.y() - s.rect.y()) * s.dpr)
                    c = s.image.pixelColor(px, py)
                    hexc = c.name().upper()
                    QApplication.clipboard().setText(hexc)
                    self.color = hexc
                    CFG["color"] = hexc
                    if self.bar is not None:
                        try:
                            self.bar.set_color(hexc)
                        except Exception:
                            pass
                    self._toast("已取色 %s，已设为当前颜色" % hexc, pos)
                    return
        if tool == "eraser":
            self.draw_item = None
            self.mode_drag = "erase"
            self._erase_pt = QPointF(local)
            self._erase_dirty = False
            self._erase_at(local)
            return
        it = new_item(tool, self.color, self.stroke)
        if tool == "leaf":
            it["pts"] = [QPointF(local)]
            extra = dict(it.get("extra") or {})
            extra["leaf"] = {"c": QPointF(local), "samples": [], "cursor": None}
            it["extra"] = extra
            self._leaf = {"last_a": 0.0, "p": 0.0, "dir": 0}
            self._push_undo()
            self._leaf_pre = True
        else:
            it["pts"] = [QPointF(local), QPointF(local)]
        if tool == "marker":
            it["alpha"] = 255
        if tool == "highlight":
            it["alpha"] = 255
        self.draw_item = it
        self.mode_drag = "draw"
        self._undo_snapshot = len(self.items)

    def _draw_to(self, pos):
        if not self.draw_item:
            return
        local = QPointF(pos.x() - self.sel.left(), pos.y() - self.sel.top())
        tool = self.tool
        if tool in ("pen", "marker", "poly"):
            self.draw_item["pts"].append(local)
        elif tool == "leaf":
            self._leaf_to(local)
        else:
            self.draw_item["pts"] = [self.draw_item["pts"][0], local]

    def _leaf_to(self, local):
        it = self.draw_item
        st = leaf_of(it)
        lf = getattr(self, "_leaf", None)
        if st is None or lf is None:
            return
        c = st["c"]
        dx = local.x() - c.x()
        dy = local.y() - c.y()
        r = math.hypot(dx, dy)
        ang = math.atan2(dy, dx)
        samples = st.setdefault("samples", [])
        if not samples:
            if r < 8.0:
                return
            samples.append([0.0, ang, r])
            lf["last_a"] = ang
            lf["p"] = 0.0
            lf["dir"] = 0
            st["cursor"] = [ang, r]
            return
        delta = ang - lf["last_a"]
        while delta > math.pi:
            delta -= 2 * math.pi
        while delta < -math.pi:
            delta += 2 * math.pi
        lf["last_a"] = ang
        if abs(delta) < 0.0012:
            samples[-1][2] = r
            st["cursor"] = [ang, r]
            return
        sgn = 1.0 if delta > 0 else -1.0
        if lf["dir"] == 0:
            lf["dir"] = sgn
        lf["p"] += delta
        lim = 2 * math.pi
        if lf["p"] * lf["dir"] < 0:
            lf["p"] = 0.0
        elif abs(lf["p"]) > lim:
            lf["p"] = lim * lf["dir"]
        popped = []
        while len(samples) > 1 and (samples[-1][0] - lf["p"]) * lf["dir"] > 0:
            popped.append(samples.pop())
        if popped:
            self._leaf_cut_others(c, popped)
        prev_s = samples[-1]
        gap = lf["p"] - prev_s[0]
        if abs(gap) > 0.05:
            n = int(min(24, max(1, abs(gap) / 0.05)))
            for k in range(1, n):
                t = k / float(n)
                samples.append([prev_s[0] + gap * t, ang, prev_s[2] + (r - prev_s[2]) * t])
        samples.append([lf["p"], ang, r])
        if len(samples) > 1200:
            st["samples"] = [samples[0]] + samples[-1198:]
        st["cursor"] = [ang, r]

    def _leaf_cut_others(self, c, popped):
        if not popped:
            return
        poly = [QPointF(c)]
        for s in popped:
            try:
                a = float(s[1])
                rr = float(s[2])
            except Exception:
                continue
            poly.append(QPointF(c.x() + rr * math.cos(a), c.y() + rr * math.sin(a)))
        if len(poly) < 3:
            return
        xs = [q.x() for q in poly]
        ys = [q.y() for q in poly]
        box = QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        if box.width() < 1 or box.height() < 1:
            return
        touched = False
        for i in range(len(self.items) - 1, -1, -1):
            it = self.items[i]
            if it.get("kind") != "leaf" or it is self.draw_item:
                continue
            try:
                if not item_bounds(it).intersects(box):
                    continue
            except Exception:
                continue
            self.items[i] = add_cut(it, poly)
            touched = True
        if touched:
            self.update()

    def _end_draw(self, pos):
        it = self.draw_item
        self.draw_item = None
        if not it:
            return
        pts = it["pts"]
        local = QPointF(pos.x() - self.sel.left(), pos.y() - self.sel.top())
        if it["kind"] == "leaf":
            self._leaf_end(it, local)
            return
        if len(pts) >= 2:
            pts[-1] = local
        if it["kind"] == "mosaic":
            a = pts[0]
            b = pts[-1]
            r = QRectF(a, b).normalized()
            if r.width() < 3 or r.height() < 3:
                return
            it["pts"] = [r.topLeft(), r.bottomRight()]
            self._push_undo()
            self.items.append(it)
            return
        if it["kind"] == "automosaic":
            self._auto_mosaic(it)
            return
        if len(pts) < 2:
            return
        if it["kind"] in ("rect", "ellipse", "arrow", "line", "fill", "highlight"):
            a = pts[0]
            b = pts[-1]
            if abs(a.x() - b.x()) < 2 and abs(a.y() - b.y()) < 2:
                return
        if it["kind"] in ("pen", "poly") and len(pts) < 2:
            return
        if it["kind"] == "leaf":
            self._leaf_end(it, local)
            return
        self._push_undo()
        self.items.append(it)

    def _leaf_end(self, it, local):
        st = leaf_of(it) or {}
        samples = st.get("samples") or []
        rmax = max([float(s[2]) for s in samples] or [0.0])
        if len(samples) < 2 or rmax < 8.0:
            return
        c = st["c"]
        it["pts"] = [QPointF(c), QPointF(c.x() + rmax, c.y())]
        if not getattr(self, "_leaf_pre", False):
            self._push_undo()
        self._leaf_pre = False
        self.items.append(it)
        self.sel_item = None

    def _erase_at(self, local):
        rad = max(4.0, float(getattr(self, "erase_size", 28)) / 2.0)
        poly = circle_poly(local, rad, 30)
        box = QRectF(local.x() - rad, local.y() - rad, rad * 2, rad * 2)
        touched = False
        for i in range(len(self.items) - 1, -1, -1):
            it = self.items[i]
            try:
                if not item_bounds(it).intersects(box):
                    continue
            except Exception:
                continue
            cuts = (it.get("extra") or {}).get("cuts") or []
            if len(cuts) >= 600:
                continue
            if not getattr(self, "_erase_dirty", False):
                self._push_undo()
                self._erase_dirty = True
            self.items[i] = add_cut(it, poly)
            touched = True
        if touched:
            self.sel_item = None
            self.update()
        return touched

    def _erase_to(self, local):
        prev = getattr(self, "_erase_pt", None)
        rad = max(4.0, float(getattr(self, "erase_size", 28)) / 3.0)
        if prev is None:
            self._erase_pt = QPointF(local)
            self._erase_at(local)
            return
        dist = math.hypot(local.x() - prev.x(), local.y() - prev.y())
        steps = max(1, int(dist / rad))
        for i in range(1, steps + 1):
            t = i / float(steps)
            self._erase_at(QPointF(prev.x() + (local.x() - prev.x()) * t,
                                   prev.y() + (local.y() - prev.y()) * t))
        self._erase_pt = QPointF(local)

    def _auto_mosaic(self, it):
        if self.base_img is None:
            return
        a = it["pts"][0]
        b = it["pts"][-1]
        r = QRectF(a, b).normalized()
        if r.width() < 6 or r.height() < 6:
            return
        dpr = self.sel_dpr
        src = self.base_img.copy(
            int(r.x() * dpr), int(r.y() * dpr),
            max(1, int(r.width() * dpr)), max(1, int(r.height() * dpr)),
        )
        boxes = text_boxes_in_image(src)
        if not boxes:
            it2 = new_item("mosaic", self.color, self.stroke)
            it2["pts"] = [r.topLeft(), r.bottomRight()]
            self._push_undo()
            self.items.append(it2)
            return
        logical = []
        for bx in boxes:
            logical.append(
                QRectF(
                    r.x() + bx.x() / dpr,
                    r.y() + bx.y() / dpr,
                    bx.width() / dpr,
                    bx.height() / dpr,
                )
            )
        it["extra"]["boxes"] = logical
        self._push_undo()
        self.items.append(it)

    def _number_rect(self, it):
        try:
            p = it["pts"][0]
        except Exception:
            return QRect()
        r = float(it.get("size") or 22)
        cx = self.sel.left() + p.x()
        cy = self.sel.top() + p.y()
        return QRect(int(cx - r) - 2, int(cy - r) - 2, int(r * 2) + 4, int(r * 2) + 4)

    def _number_at(self, pos):
        for it in reversed(self.items):
            if it.get("kind") != "number":
                continue
            if self._number_rect(it).contains(pos):
                return it
        return None

    def _open_note_at(self, pos):
        if self.tool != "number":
            return False
        it = self._number_at(pos)
        if it is None:
            return False
        self._open_number_note(it)
        return True

    def _item_at(self, pos):
        if self.sel.isNull():
            return None
        local = QPointF(pos - self.sel.topLeft())
        for i in range(len(self.items) - 1, -1, -1):
            try:
                r = item_bounds(self.items[i]).adjusted(-2, -2, 2, 2)
            except Exception:
                continue
            if r.contains(local):
                return i
        return None

    def _begin_item_move(self, idx, pos):
        self.mode_drag = "itemmove"
        self.start_pt = pos
        self._item_idx = idx
        self._item_from = self.items[idx]
        self._item_undo_pending = True
        self.setCursor(Qt.SizeAllCursor)
        self.update()

    def _select_item_at(self, pos):
        idx = self._item_at(pos)
        if idx != self.sel_item:
            self.sel_item = idx
            self.update()
        return idx

    def _delete_sel_item(self):
        idx = self.sel_item
        if idx is None or idx < 0 or idx >= len(self.items):
            return False
        if self.note_item is not None:
            self._close_number_note()
        self._push_undo()
        self.items.pop(idx)
        self.sel_item = None
        self.update()
        return True

    def _open_number_note(self, it):
        if it is None:
            return
        bar = self.note_edit
        if bar is None or not isinstance(bar, NoteBar):
            bar = NoteBar(self)
            bar.commitRequested.connect(self._commit_number_note)
            bar.cancelRequested.connect(self._close_number_note)
            bar.noteColorPicked.connect(self._note_text_color)
            bar.numberColorPicked.connect(self._note_number_color)
            self.note_edit = bar
        self.note_item = it
        self._note_orig = dict(it, extra=dict(it.get("extra", {})))
        extra = it.get("extra", {})
        bar.set_note(extra.get("note") or "")
        bar.set_note_color(extra.get("note_color") or it.get("color") or "#FF3B30")
        bar.set_number_color(it.get("color") or "#FF3B30")
        w = bar.sizeHint().width()
        h = bar.sizeHint().height()
        w = max(290, min(w, 360))
        h = max(78, h)
        r = self._number_rect(it)
        x = r.right() + 12
        if x + w > self.width() - 8:
            x = r.left() - w - 12
        x = max(8, min(x, self.width() - w - 8))
        y = r.center().y() - h // 2
        y = max(8, min(y, self.height() - h - 8))
        bar.setGeometry(int(x), int(y), int(w), int(h))
        bar.show()
        bar.raise_()
        bar.edit.setFocus(Qt.OtherFocusReason)
        bar.edit.selectAll()

    def _note_text_color(self, color):
        it = self.note_item
        if it is None:
            return
        it.setdefault("extra", {})["note_color"] = color
        self.update()

    def _note_number_color(self, color):
        it = self.note_item
        if it is None:
            return
        it["color"] = color
        self.update()

    def _commit_number_note(self):
        it = self.note_item
        bar = self.note_edit
        if bar is None or not isinstance(bar, NoteBar):
            return
        self._guard_enter()
        note = bar.note().strip()
        changed = False
        if it is not None:
            orig = self._note_orig or {}
            oe = orig.get("extra", {})
            old_note = oe.get("note") or ""
            old_nc = oe.get("note_color") or ""
            extra = it.setdefault("extra", {})
            if note != old_note or (extra.get("note_color") or "") != old_nc:
                changed = True
            if it.get("color") != orig.get("color"):
                changed = True
            if note:
                extra["note"] = note
                if not extra.get("note_color"):
                    extra["note_color"] = it.get("color") or "#FF3B30"
            else:
                extra.pop("note", None)
                extra.pop("note_color", None)
            if changed:
                snap = [self._note_orig if s is it else s for s in self.items]
                self.undo.append(snap)
                self.redo = []
                if self.bar:
                    self._update_bar_state()
        self._close_number_note()
        self.update()

    def _close_number_note(self):
        if self.note_edit is not None:
            self.note_edit.hide()
        self.note_item = None
        self._note_orig = None

    def _push_undo(self):
        self.undo.append(list(self.items))
        self.redo = []
        if self.bar:
            self._update_bar_state()

    def do_undo(self):
        if not self.undo:
            return
        self._close_number_note()
        self.redo.append(list(self.items))
        self.items = self.undo.pop()
        self.retype_src = None
        self.sel_item = None
        if self.bar:
            self._update_bar_state()
        self.update()

    def do_redo(self):
        if not self.redo:
            return
        self._close_number_note()
        self.undo.append(list(self.items))
        self.items = self.redo.pop()
        self.retype_src = None
        self.sel_item = None
        if self.bar:
            self._update_bar_state()
        self.update()

    def _start_text(self, local):
        if self.editor is not None:
            self._commit_text()
        ed = QLineEdit(self)
        ed.setStyleSheet(
            "QLineEdit{background:rgba(20,20,24,220);color:%s;border:1px solid %s;"
            "border-radius:4px;padding:2px 4px;font-family:'Microsoft YaHei UI';font-size:%dpx;}"
            % (self.color, self.color, self.font_size)
        )
        gp = self.sel.topLeft() + local
        ed.move(gp.x() + 2, gp.y())
        ed.resize(max(120, min(360, self.sel.width() - local.x() - 6)), self.font_size + 14)
        ed.show()
        ed.setFocus()
        ed.returnPressed.connect(self._commit_text)
        self.editor = ed
        self.editor_pos = local
        self.editor.commit = False

    def _commit_text(self):
        ed = self.editor
        if ed is None:
            return
        if getattr(ed, "commit", False):
            return
        ed.commit = True
        self._guard_enter()
        text = ed.text()
        self.editor = None
        try:
            ed.deleteLater()
        except Exception:
            pass
        if text.strip():
            it = new_item("text", self.color, self.stroke)
            it["pts"] = [QPointF(self.editor_pos)]
            it["text"] = text
            it["size"] = self.font_size
            self._push_undo()
            self.items.append(it)
        self.update()
        self.setFocus()

    def paintEvent(self, e):
        from ..logbook import trace

        n = getattr(self, "_paint_n", 0)
        self._paint_n = n + 1
        if self._ocr_ready and n < 60:
            trace("paint begin #%d %dx%d" % (n, self.width(), self.height()))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        if self.long_active:
            self._paint_long(p)
            p.end()
            return
        for s in self.shots:
            target = s.rect.translated(-self.vrect.topLeft())
            p.drawImage(target, s.image, QRect(0, 0, s.image.width(), s.image.height()))

        mask = QColor(0, 0, 0, 118)
        if self.sel.isNull() or self.sel.width() < 2:
            p.fillRect(self.rect(), mask)
        else:
            s = self.sel
            p.fillRect(QRect(0, 0, self.width(), max(0, s.top())), mask)
            p.fillRect(
                QRect(0, s.bottom() + 1, self.width(), self.height() - s.bottom() - 1), mask
            )
            p.fillRect(QRect(0, s.top(), max(0, s.left()), s.height()), mask)
            p.fillRect(
                QRect(s.right() + 1, s.top(), self.width() - s.right() - 1, s.height()), mask
            )

        if self.hover_rect is not None and self.sel.width() < 2:
            p.setPen(QPen(QColor(45, 108, 255), 2))
            p.setBrush(QColor(45, 108, 255, 30))
            p.drawRect(self.hover_rect.adjusted(1, 1, -1, -1))
            if self.hover_title:
                f = QFont("Microsoft YaHei UI")
                f.setPixelSize(12)
                p.setFont(f)
                tw = p.fontMetrics().horizontalAdvance(self.hover_title) + 14
                tr = QRect(self.hover_rect.left(), self.hover_rect.top() - 24, tw, 20)
                if tr.top() < 2:
                    tr.moveTop(self.hover_rect.top() + 3)
                if tr.left() + tw > self.width():
                    tr.moveLeft(self.width() - tw - 2)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(45, 108, 255, 220))
                p.drawRoundedRect(tr, 3, 3)
                p.setPen(QColor(255, 255, 255))
                p.drawText(tr, Qt.AlignCenter, self.hover_title)

        if not self.sel.isNull() and self.sel.width() > 2:
            p.save()
            p.translate(self.sel.topLeft())
            paint_items(p, self.items, self.base_img, self.sel_dpr)
            if self.draw_item is not None:
                paint_items(p, [self.draw_item], self.base_img, self.sel_dpr)
                if self.draw_item["kind"] == "leaf":
                    self._paint_leaf_guide(p)
            if self.tool == "eraser":
                m = getattr(self, "_mouse", None)
                if m is not None and self.sel.contains(m):
                    self._paint_eraser(
                        p, QPointF(m.x() - self.sel.left(), m.y() - self.sel.top())
                    )
            show_box = getattr(self, "_wheel_show", False) or self.tool == "move"
            if (
                show_box
                and self.sel_item is not None
                and 0 <= self.sel_item < len(self.items)
            ):
                try:
                    rb = item_bounds(self.items[self.sel_item]).adjusted(-3, -3, 3, 3)
                    pen = QPen(QColor(255, 170, 0), 1.4, Qt.DashLine)
                    p.setPen(pen)
                    p.setBrush(Qt.NoBrush)
                    p.drawRect(rb)
                except Exception:
                    pass
            p.restore()

            p.setPen(QPen(QColor(255, 255, 255, 235), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.sel.adjusted(0, 0, -1, -1))

            if self.mode_drag == "select":
                self._draw_size_tip(p)

            if self.retype_on:
                self._paint_retype(p)

        if self.mode == "shot" and (self.sel.isNull() or self.sel.width() < 2):
            self._draw_magnifier(p, getattr(self, "_mouse", None))

        if self._ocr_ready and n < 60:
            trace("paint end #%d" % n)

        txt = getattr(self, "_toast_text", None)
        if txt:
            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(12)
            p.setFont(f)
            w = p.fontMetrics().horizontalAdvance(txt) + 20
            tp = getattr(self, "_toast_pos", QPoint(self.width() // 2, 40))
            r = QRect(0, 0, w, 24)
            r.moveTopLeft(QPoint(tp.x() + 16, tp.y() + 40))
            if r.right() > self.width() - 6:
                r.moveRight(self.width() - 6)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(30, 30, 34, 235))
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor(240, 240, 246))
            p.drawText(r, Qt.AlignCenter, txt)

    def _paint_leaf_guide(self, p):
        st = leaf_of(self.draw_item) or {}
        c = st.get("c")
        cur = st.get("cursor")
        if c is None or not cur:
            if c is not None:
                p.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
                p.drawLine(QPointF(c.x() - 7, c.y()), QPointF(c.x() + 7, c.y()))
                p.drawLine(QPointF(c.x(), c.y() - 7), QPointF(c.x(), c.y() + 7))
            return
        r = float(cur[1])
        a = float(cur[0])
        pen = QPen(QColor(255, 255, 255, 220), 1.1, Qt.DashLine)
        pen.setDashPattern([5, 4])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        if r > 1.0:
            p.drawEllipse(QRectF(c.x() - r, c.y() - r, r * 2, r * 2))
            p.drawLine(c, QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a)))
            p.setPen(QPen(QColor(255, 255, 255, 150), 1.0))
            for s in (st.get("samples") or [])[:1]:
                try:
                    p.drawLine(c, QPointF(c.x() + float(s[2]) * math.cos(float(s[1])),
                                          c.y() + float(s[2]) * math.sin(float(s[1]))))
                except Exception:
                    pass
        p.setPen(QPen(QColor(255, 255, 255, 200), 1.2))
        p.drawLine(QPointF(c.x() - 7, c.y()), QPointF(c.x() + 7, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - 7), QPointF(c.x(), c.y() + 7))

    def _paint_eraser(self, p, lp):
        rad = max(4.0, float(getattr(self, "erase_size", 28)) / 2.0)
        p.setPen(QPen(QColor(255, 255, 255, 225), 1.2))
        p.setBrush(QColor(255, 255, 255, 26))
        p.drawEllipse(QRectF(lp.x() - rad, lp.y() - rad, rad * 2, rad * 2))

    def _mouse_in_sel(self):
        m = getattr(self, "_mouse", None)
        return bool(m) and not self.sel.isNull() and self.sel.contains(m)

    def _handle_points(self):
        s = self.sel
        return [
            s.topLeft(), QPoint(s.center().x(), s.top()), s.topRight(),
            QPoint(s.left(), s.center().y()), QPoint(s.right(), s.center().y()),
            s.bottomLeft(), QPoint(s.center().x(), s.bottom()), s.bottomRight(),
        ]

    def _draw_size_tip(self, p):
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(12)
        p.setFont(f)
        txt = "%d × %d" % (self.sel.width(), self.sel.height())
        w = p.fontMetrics().horizontalAdvance(txt) + 16
        r = QRect(0, 0, w, 22)
        x = self.sel.left()
        y = self.sel.top() - 28
        if y < 2:
            y = self.sel.top() + 4
        r.moveTopLeft(QPoint(x, y))
        if r.right() > self.width():
            r.moveRight(self.width() - 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 20, 24, 210))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QColor(230, 230, 236))
        p.drawText(r, Qt.AlignCenter, txt)

    def _draw_magnifier(self, p, pos):
        if pos is None or not CFG.get("magnifier", True):
            return
        zoom = int(CFG.get("magnifier_zoom", 8) or 8)
        box_w, box_h = 130, 96
        src_w = box_w // zoom
        src_h = box_h // zoom
        g = pos + self.vrect.topLeft()
        target_shot = None
        for s in self.shots:
            if s.rect.contains(g):
                target_shot = s
                break
        if target_shot is None:
            return
        s = target_shot
        px = int((g.x() - s.rect.x()) * s.dpr)
        py = int((g.y() - s.rect.y()) * s.dpr)
        src = s.image.copy(px - src_w // 2, py - src_h // 2, src_w, src_h)
        if src.isNull():
            return
        big = src.scaled(box_w, box_h, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        r = QRect(0, 0, box_w, box_h)
        r.moveTopLeft(QPoint(pos.x() + 18, pos.y() + 18))
        if r.right() > self.width() - 4:
            r.moveLeft(pos.x() - box_w - 18)
        if r.bottom() > self.height() - 4:
            r.moveTop(pos.y() - box_h - 18)
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        p.drawImage(r, big)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.setPen(QPen(QColor(45, 108, 255), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(r)

        c = s.image.pixelColor(px, py)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 20, 24, 215))
        info = QRect(r.left(), r.bottom() + 4, 130, 36)
        p.drawRoundedRect(info, 4, 4)
        p.setBrush(c)
        p.drawRect(QRect(info.left() + 5, info.top() + 6, 16, 16))
        p.setPen(QColor(230, 230, 236))
        f = QFont("Consolas")
        f.setPixelSize(11)
        p.setFont(f)
        p.drawText(QRect(info.left() + 26, info.top() + 4, 100, 14), Qt.AlignLeft | Qt.AlignVCenter,
                   c.name().upper())
        p.drawText(QRect(info.left() + 5, info.top() + 20, 120, 14), Qt.AlignLeft | Qt.AlignVCenter,
                   "%d, %d" % (g.x(), g.y()))
        p.setPen(QPen(QColor(45, 108, 255, 200), 1))
        p.drawLine(r.left(), r.center().y(), r.right(), r.center().y())
        p.drawLine(r.center().x(), r.top(), r.center().x(), r.bottom())

    def _toast(self, text, pos):
        self._toast_text = text
        self._toast_pos = pos
        self.update()
        QTimer.singleShot(1100, self._clear_toast)

    def _clear_toast(self):
        self._toast_text = None
        try:
            self.update()
        except Exception:
            pass

    def render(self):
        if self.long_active and self.long_img is not None and not self.long_img.isNull():
            return self.long_img.copy()
        if self.sel.isNull() or self.sel.width() < 2:
            return QImage()
        g = self.sel.translated(self.vrect.topLeft())
        img = crop_logical(self.shots, g, self.sel_dpr)
        if img.isNull():
            return img
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.scale(self.sel_dpr, self.sel_dpr)
        stack = list(self.items)
        if self.retype_preview is not None:
            q, lr = self.retype_preview
            it = new_item("retype", self.color, self.stroke)
            it["extra"]["rect"] = QRectF(lr)
            it["extra"]["patch"] = q
            stack.append(it)
        if self.draw_item is not None:
            stack.append(self.draw_item)
        paint_items(p, stack, img, self.sel_dpr)
        p.end()
        return img

    def do_copy(self):
        img = self.render()
        if img.isNull():
            return
        self.copied.emit(img)
        self.finish()

    def do_save(self):
        img = self.render()
        if img.isNull():
            return
        self.saved.emit(img)
        self.finish()

    def do_pin(self):
        img = self.render()
        if img.isNull():
            return
        self.pinned.emit(img)
        self.finish()

    def do_collage(self):
        img = self.render()
        if img.isNull():
            return
        self.collageRequested.emit(img)
        self.finish()

    def finish(self):
        from ..logbook import trace

        trace("overlay finish")
        self.hide()
        self.close()

    def cancel(self):
        self.long_active = False
        try:
            self.long_timer.stop()
        except Exception:
            pass
        bar = getattr(self, "longbar", None)
        self.longbar = None
        if bar is not None:
            try:
                bar.hide()
                bar.deleteLater()
            except Exception:
                pass
        self.cancelled.emit()
        self.hide()
        self.close()

    def closeEvent(self, e):
        if self._ocr_job:
            self._ocr_job = 0
            self._hide_ocr_tip()
            try:
                QApplication.restoreOverrideCursor()
            except Exception:
                pass
        try:
            self.long_timer.stop()
        except Exception:
            pass
        bar = getattr(self, "longbar", None)
        self.longbar = None
        for name in ("text_layer", "sel_bar", "lang_bar", "result_box",
                     "retype_panel"):
            w = getattr(self, name, None)
            setattr(self, name, None)
            if w is not None:
                _park(name, w)
        for w in (self.bar, self.editor, bar, self.text_panel, self.note_edit):
            try:
                if w:
                    w.hide()
            except Exception:
                pass
        super().closeEvent(e)


TEXT_PANEL_QSS = """
QFrame#TextPanel{background:#1c1c23;border:1px solid #34343f;border-radius:10px;}
QFrame#TextPanel QLabel{color:#cfcfda;font-family:"Microsoft YaHei UI";font-size:12px;}
QFrame#TextPanel QTextEdit{background:#141419;border:1px solid #2a2a34;border-radius:6px;
color:#e8e8ef;font-family:"Microsoft YaHei UI";font-size:12px;padding:4px;
selection-background-color:#2d6cff;selection-color:#ffffff;}
QFrame#TextPanel QPushButton{background:#2a2a33;color:#e8e8ef;border:1px solid #3a3a46;
border-radius:6px;padding:4px 12px;font-family:"Microsoft YaHei UI";font-size:12px;}
QFrame#TextPanel QPushButton:hover{background:#34343f;}
QFrame#TextPanel QPushButton:pressed{background:#3d3d49;}
QFrame#TextPanel QPushButton#Mini{background:transparent;border:1px solid #33333f;
color:#9a9aa6;padding:2px 8px;}
QFrame#TextPanel QPushButton#Mini:hover{background:#26262f;color:#dcdce6;}
QFrame#TextPanel QPushButton#Lang{background:transparent;border:1px solid #3a3a46;
color:#b6b6c2;padding:3px 12px;}
QFrame#TextPanel QPushButton#Lang:hover{border-color:#4a4a58;color:#e8e8ef;}
QFrame#TextPanel QPushButton#Lang:checked{background:#2d6cff;border-color:#2d6cff;color:#ffffff;}
QFrame#TextPanel QPushButton#Go{background:#2d6cff;border-color:#2d6cff;color:#ffffff;
padding:4px 18px;}
QFrame#TextPanel QPushButton#Go:hover{background:#3d78ff;}
QFrame#TextPanel QPushButton#Go:disabled{background:#2a2a33;border-color:#3a3a46;color:#7a7a86;}
QFrame#TextPanel QScrollBar:vertical{background:transparent;width:8px;margin:0;}
QFrame#TextPanel QScrollBar::handle:vertical{background:#3a3a46;border-radius:4px;min-height:24px;}
QFrame#TextPanel QScrollBar::handle:vertical:hover{background:#4a4a58;}
QFrame#TextPanel QScrollBar::add-line:vertical,QFrame#TextPanel QScrollBar::sub-line:vertical{height:0;}
QFrame#TextPanel QScrollBar::add-page:vertical,QFrame#TextPanel QScrollBar::sub-page:vertical{background:transparent;}
"""


class TextPanel(QFrame):
    translateRequested = Signal()
    closeRequested = Signal()
    selectAllRequested = Signal()
    clearRequested = Signal()
    langChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("TextPanel")
        self.setStyleSheet(TEXT_PANEL_QSS)
        self.setCursor(Qt.ArrowCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 12)
        lay.setSpacing(8)

        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = QLabel("识别到的文字")
        head.addWidget(self.title)
        head.addStretch(1)
        self.btn_all = QPushButton("全选")
        self.btn_none = QPushButton("清空")
        self.btn_x = QPushButton("×")
        for b in (self.btn_all, self.btn_none, self.btn_x):
            b.setObjectName("Mini")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            head.addWidget(b)
        self.btn_x.setFixedWidth(26)
        lay.addLayout(head)

        self.src = QTextEdit()
        self.src.setReadOnly(True)
        self.src.setMinimumHeight(92)
        lay.addWidget(self.src, 1)

        row = QHBoxLayout()
        row.setSpacing(6)
        row.addWidget(QLabel("译为"))
        self.b_zh = QPushButton("中文")
        self.b_en = QPushButton("英语")
        self.grp = QButtonGroup(self)
        for b in (self.b_zh, self.b_en):
            b.setCheckable(True)
            b.setObjectName("Lang")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            self.grp.addButton(b)
            row.addWidget(b)
        row.addStretch(1)
        self.btn_go = QPushButton("翻译")
        self.btn_go.setObjectName("Go")
        self.btn_go.setCursor(Qt.PointingHandCursor)
        self.btn_go.setFocusPolicy(Qt.NoFocus)
        row.addWidget(self.btn_go)
        lay.addLayout(row)

        self.dst = QTextEdit()
        self.dst.setReadOnly(True)
        self.dst.setMinimumHeight(112)
        lay.addWidget(self.dst, 1)

        self.btn_all.clicked.connect(self.selectAllRequested)
        self.btn_none.clicked.connect(self.clearRequested)
        self.btn_x.clicked.connect(self.closeRequested)
        self.btn_go.clicked.connect(self.translateRequested)
        self.b_zh.toggled.connect(lambda on: on and self.langChanged.emit("zh"))
        self.b_en.toggled.connect(lambda on: on and self.langChanged.emit("en"))
        self.b_zh.setChecked(True)

    def lang(self):
        return "en" if self.b_en.isChecked() else "zh"

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.closeRequested.emit()
            return
        super().keyPressEvent(e)

    def set_lang(self, code):
        b = self.b_en if code == "en" else self.b_zh
        if not b.isChecked():
            b.setChecked(True)

    def set_source(self, text):
        self.src.setPlainText(text)

    def set_result(self, text):
        self.dst.setPlainText(text)

    def set_count(self, picked, total):
        self.title.setText("识别 %d 段 · 已选 %d 段" % (total, picked))

    def set_busy(self, busy):
        self.btn_go.setEnabled(not busy)
        if busy:
            self.dst.setPlainText("翻译中…")

    def pref_height(self, w):
        self.setFixedWidth(int(w))
        self.adjustSize()
        h = self.sizeHint().height()
        return max(300, min(470, int(h)))

