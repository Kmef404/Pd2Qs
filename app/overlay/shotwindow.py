import numpy as np

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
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
    QVBoxLayout,
    QWidget,
)

from ..capture import win32util
from ..capture.screen import capture_all, crop_logical, virtual_rect
from ..capture.stitch import append_frame, frame_feature
from ..config import CFG
from ..ui.toolbar import ShotBar
from .items import new_item, paint_items, text_boxes_in_image

EDGE = 7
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


class ShotOverlay(QWidget):
    copied = Signal(QImage)
    saved = Signal(QImage)
    pinned = Signal(QImage)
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
        self._undo_snapshot = None
        self.color = CFG.get("color") or "#FF3B30"
        self.stroke = int(CFG.get("line_width") or 3)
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
            if self.text_blocks:
                self._exit_text_mode()
                return
            self.cancel()
            return
        if key == Qt.Key_Return or key == Qt.Key_Enter:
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

    def wheelEvent(self, e):
        if self.long_active:
            e.accept()
            return

    def mousePressEvent(self, e):
        pos = e.position().toPoint()
        if self.long_active:
            return

        if self.text_blocks:
            self._mouse = pos
            if e.button() == Qt.RightButton:
                self._exit_text_mode()
                return
            if e.button() == Qt.LeftButton:
                i = self._block_at(pos)
                if i >= 0:
                    self.text_blocks[i]["sel"] = not self.text_blocks[i]["sel"]
                    self._fill_text_source()
                self.update()
            return

        if e.button() == Qt.RightButton:
            if not self.sel.isNull() and self.sel.width() > 2:
                self.sel = QRect()
                self.items = []
                self.undo = []
                self.redo = []
                self.base_img = None
                self.hover_rect = None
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

        edge = self._hit_edge(pos)
        if self.tool == "move":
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
        if self.text_blocks:
            self._mouse = pos
            i = self._block_at(pos)
            if i != self.text_hover:
                self.text_hover = i
                self.update()
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.IBeamCursor)
            return
        if self.mode_drag is None:
            if self.sel.isNull() or self.sel.width() < 2:
                self._update_hover(pos)
            else:
                edge = self._hit_edge(pos) if self.tool == "move" else None
                if edge:
                    self.setCursor(HANDLE_CURSORS.get(edge, Qt.ArrowCursor))
                elif self.tool == "move" and self.sel.contains(pos):
                    self.setCursor(Qt.SizeAllCursor)
                elif self.tool == "move":
                    self.setCursor(Qt.CrossCursor)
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

        if self.mode_drag == "draw":
            self._draw_to(pos)
            self.update()
            return

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position().toPoint()
        if self.mode_drag == "select":
            if self._press_snap is not None:
                self.sel = QRect(self._press_snap)
                self._press_snap = None
            if self.sel.width() < 5 or self.sel.height() < 5:
                self.sel = QRect()
                self.mode_drag = None
                if self.mode == "region":
                    self.cancel()
                self.update()
                return
            self._finish_select()
            self.mode_drag = None
            return
        if self.mode_drag in ("move", "resize"):
            self._snapshot_sel()
            self.mode_drag = None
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
        if self.mode == "region":
            g = self.sel.translated(self.vrect.topLeft())
            self.regionSelected.emit(g, self.mode)
            self.close()
            return
        if self.mode == "longshot":
            self._long_begin()
            return
        self._snapshot_sel()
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
            self.bar.toolChanged.connect(self._on_tool)
            self.bar.actionRequested.connect(self._on_action)
            self.bar.colorChanged.connect(self._on_color)
            self.bar.widthChanged.connect(self._on_width)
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
        self.bar.adjustSize()
        bw, bh = self.bar.width(), self.bar.height()
        x = self.sel.left()
        y = self.sel.bottom() + 10
        if y + bh > self.height() - 4:
            y = self.sel.top() - bh - 10
        if y < 4:
            y = min(self.sel.top() + 10, self.height() - bh - 4)
        x = max(4, min(x, self.width() - bw - 4))
        self.bar.move(x, y)
        self.bar.raise_()

    def _on_tool(self, tool):
        self.tool = tool
        self.setCursor(Qt.CrossCursor if tool != "move" else Qt.CrossCursor)
        self.update()

    def _on_color(self, c):
        self.color = c
        CFG["color"] = c

    def _on_width(self, w):
        self.stroke = w
        CFG["line_width"] = w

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
        elif action == "translate":
            self.do_translate()
        elif action == "watermark":
            self.do_watermark()
        elif action == "cancel":
            self.cancel()

    def do_watermark(self):
        from PySide6.QtCore import QRectF as _QRectF

        text = (CFG.get("watermark") or "").strip()
        if not text:
            text, ok = QInputDialog.getText(self, "水印文字", "输入水印文字：")
            if not ok or not text.strip():
                return
            CFG["watermark"] = text.strip()
            text = text.strip()
        it = new_item("watermark", self.color, self.stroke)
        it["text"] = text
        it["size"] = max(13, self.font_size - 4)
        it["extra"]["rect"] = _QRectF(0, 0, self.sel.width(), self.sel.height())
        self.items.append(it)
        self._push_undo()
        self.update()

    def _grab_for_ocr(self):
        img = self.render()
        if img.isNull():
            return None
        return img

    def do_ocr(self):
        self._enter_text_mode(False)

    def do_translate(self):
        if self.text_blocks:
            self._translate_selection()
            return
        self._enter_text_mode(True)

    def _enter_text_mode(self, run_translate=False):
        from ..ocr.engine import OcrEngine

        if self.long_active:
            return
        if self.sel.isNull() or self.sel.width() < 2:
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
        QApplication.setOverrideCursor(Qt.WaitCursor)
        blocks = []
        err = ""
        try:
            blocks = OcrEngine.recognize_blocks(img)
        except Exception as e:
            err = str(e)
        finally:
            QApplication.restoreOverrideCursor()
        if err:
            QMessageBox.warning(None, "识别失败", err)
            return
        if not blocks:
            self.notify.emit("这一块没有识别到文字")
            return
        dpr = self.sel_dpr or 1.0
        out = []
        for (bx, by, bw, bh), text, score in blocks:
            out.append(
                {
                    "rect": QRect(
                        int(round(bx / dpr)) + self.sel.left(),
                        int(round(by / dpr)) + self.sel.top(),
                        max(4, int(round(bw / dpr))),
                        max(4, int(round(bh / dpr))),
                    ),
                    "text": text,
                    "score": score,
                    "sel": False,
                }
            )
        self.text_blocks = out
        self.text_hover = -1
        self._ensure_text_panel()
        self._fill_text_source()
        self.setCursor(Qt.IBeamCursor)
        self._update_bar_pos()
        self.update()
        if run_translate:
            QTimer.singleShot(40, self._translate_selection)

    def _ensure_text_panel(self):
        if self.text_panel is None:
            self.text_panel = TextPanel(self)
            self.text_panel.translateRequested.connect(self._translate_selection)
            self.text_panel.closeRequested.connect(self._exit_text_mode)
            self.text_panel.selectAllRequested.connect(self._select_all_blocks)
            self.text_panel.clearRequested.connect(self._clear_block_sel)
            self.text_panel.langChanged.connect(self._on_lang_changed)
        self.text_panel.set_lang(CFG.get("translate_to") or "zh")
        self.text_panel.show()
        self.text_panel.raise_()
        self._layout_text_panel()

    def _layout_text_panel(self):
        p = self.text_panel
        if p is None:
            return
        w = 372
        h = p.pref_height(w)
        x = self.sel.right() + 14
        if x + w > self.width() - 10:
            x = self.sel.left() - w - 14
        if x < 10:
            x = min(self.width() - w - 10, self.sel.left() + 14)
        if x < 10:
            x = 10
        y = max(10, min(self.sel.top(), self.height() - h - 10))
        p.setGeometry(x, int(y), w, h)

    def _block_at(self, pos):
        for i, b in enumerate(self.text_blocks):
            if b["rect"].contains(pos):
                return i
        return -1

    def _selected_text(self):
        arr = [b for b in self.text_blocks if b["sel"]]
        if not arr:
            arr = list(self.text_blocks)
        elif len(arr) > 1:
            arr = sorted(arr, key=lambda b: (b["rect"].top() // 10, b["rect"].left()))
        return "\n".join(b["text"] for b in arr)

    def _fill_text_source(self):
        p = self.text_panel
        if p is None:
            return
        picked = [b for b in self.text_blocks if b["sel"]]
        src = "\n".join(b["text"] for b in picked) if picked else "\n".join(
            b["text"] for b in self.text_blocks
        )
        p.set_source(src)
        p.set_count(len(picked), len(self.text_blocks))

    def _select_all_blocks(self):
        for b in self.text_blocks:
            b["sel"] = True
        self._fill_text_source()
        self.update()

    def _clear_block_sel(self):
        for b in self.text_blocks:
            b["sel"] = False
        self._fill_text_source()
        self.update()

    def _on_lang_changed(self, to):
        CFG["translate_to"] = to
        try:
            CFG.save()
        except Exception:
            pass

    def _translate_selection(self):
        from ..ocr.translate import _detect, has_model, translate

        if self.text_panel is None or not self.text_blocks:
            return
        src = self._selected_text().strip()
        if not src:
            return
        to = self.text_panel.lang()
        if _detect(src) == to:
            other = "en" if to == "zh" else "zh"
            if has_model(other):
                to = other
                self.text_panel.set_lang(other)
        if not has_model(to):
            self.text_panel.set_result(
                "没找到离线翻译模型。\n把 models 文件夹放到软件同目录（与 exe 同级）后重试。"
            )
            return
        self.text_panel.set_busy(True)
        QApplication.processEvents()
        dst = ""
        try:
            dst = translate(src, to)
        except Exception as e:
            dst = "翻译失败：%s" % e
        self.text_panel.set_busy(False)
        self.text_panel.set_source(src)
        self.text_panel.set_result(dst)
        self._update_bar_pos()

    def _exit_text_mode(self):
        self.text_blocks = []
        self.text_hover = -1
        if self.text_panel is not None:
            self.text_panel.hide()
        self.setCursor(Qt.CrossCursor)
        self.update()

    def _paint_text_blocks(self, p):
        p.save()
        for i, b in enumerate(self.text_blocks):
            r = b["rect"].adjusted(-2, -1, 2, 1)
            if b["sel"]:
                p.setPen(QPen(QColor(45, 108, 255), 2))
                p.setBrush(QColor(45, 108, 255, 105))
            elif i == self.text_hover:
                p.setPen(QPen(QColor(255, 205, 80), 2))
                p.setBrush(QColor(255, 205, 80, 85))
            else:
                p.setPen(QPen(QColor(45, 108, 255, 195), 1, Qt.DashLine))
                p.setBrush(QColor(45, 108, 255, 52))
            p.drawRect(r)
        p.restore()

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
            self.items.append(it)
            self._push_undo()
            self.update()
            return
        if tool == "picker":
            g = pos + self.vrect.topLeft()
            dpr = self._dpr_for_global(g)
            for s in self.shots:
                if s.rect.contains(g):
                    px = int((g.x() - s.rect.x()) * s.dpr)
                    py = int((g.y() - s.rect.y()) * s.dpr)
                    c = s.image.pixelColor(px, py)
                    QApplication.clipboard().setText(c.name().upper())
                    self._toast("已复制颜色 %s" % c.name().upper(), pos)
                    return
        it = new_item(tool, self.color, self.stroke)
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
        else:
            self.draw_item["pts"] = [self.draw_item["pts"][0], local]

    def _end_draw(self, pos):
        it = self.draw_item
        self.draw_item = None
        if not it:
            return
        pts = it["pts"]
        local = QPointF(pos.x() - self.sel.left(), pos.y() - self.sel.top())
        if len(pts) >= 2:
            pts[-1] = local
        if it["kind"] == "mosaic":
            a = pts[0]
            b = pts[-1]
            r = QRectF(a, b).normalized()
            if r.width() < 3 or r.height() < 3:
                return
            it["pts"] = [r.topLeft(), r.bottomRight()]
            self.items.append(it)
            self._push_undo()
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
        self.items.append(it)
        self._push_undo()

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
            self.items.append(it2)
            self._push_undo()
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
        self.items.append(it)
        self._push_undo()

    def _push_undo(self):
        self.undo.append(list(self.items))
        self.redo = []
        if self.bar:
            self._update_bar_state()

    def do_undo(self):
        if not self.undo:
            return
        self.redo.append(list(self.items))
        self.items = self.undo.pop()
        if self.bar:
            self._update_bar_state()
        self.update()

    def do_redo(self):
        if not self.redo:
            return
        self.undo.append(list(self.items))
        self.items = self.redo.pop()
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
            self.items.append(it)
            self._push_undo()
        self.update()
        self.setFocus()

    def paintEvent(self, e):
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
            p.restore()

            p.setPen(QPen(QColor(255, 255, 255, 235), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(self.sel.adjusted(0, 0, -1, -1))

            p.setPen(Qt.NoPen)
            p.setBrush(QColor(45, 108, 255))
            for pt in self._handle_points():
                p.drawRect(QRect(pt.x() - 2, pt.y() - 2, 5, 5))

            if self.mode_drag in ("select", "move", "resize") or self._mouse_in_sel():
                self._draw_size_tip(p)

            if self.text_blocks:
                self._paint_text_blocks(p)

        if self.mode == "shot" and (self.sel.isNull() or self.sel.width() < 2):
            self._draw_magnifier(p, getattr(self, "_mouse", None))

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
        if self.draw_item is not None:
            paint_items(p, self.items + [self.draw_item], img, self.sel_dpr)
        else:
            paint_items(p, self.items, img, self.sel_dpr)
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
        try:
            self.long_timer.stop()
        except Exception:
            pass
        bar = getattr(self, "longbar", None)
        self.longbar = None
        for w in (self.bar, self.editor, bar, self.text_panel):
            try:
                if w:
                    w.hide()
                    w.deleteLater()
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

