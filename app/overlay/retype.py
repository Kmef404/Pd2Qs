from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
)

from ..retype.engine import font_choices

PANEL_QSS = """
QFrame#RetypePanel {
    background: rgba(32,32,38,247);
    border: 1px solid rgba(255,255,255,26);
    border-radius: 10px;
}
QLabel {
    color: rgba(232,232,238,235);
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QLabel#Title {
    font-size: 13px;
    font-weight: 600;
    color: rgba(248,248,252,245);
}
QLabel#Hint {
    color: rgba(198,198,208,190);
    font-size: 11px;
}
QPlainTextEdit {
    background: rgba(18,18,22,235);
    border: 1px solid rgba(255,255,255,26);
    border-radius: 6px;
    color: rgba(240,240,246,240);
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    padding: 5px 6px;
    selection-background-color: rgba(45,108,255,180);
}
QComboBox, QSpinBox, QDoubleSpinBox {
    background: rgba(22,22,26,240);
    border: 1px solid rgba(255,255,255,28);
    border-radius: 5px;
    color: rgba(238,238,244,235);
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
    padding: 2px 6px;
    min-height: 21px;
}
QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: rgba(45,108,255,190);
}
QComboBox::drop-down, QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 0px;
    border: none;
}
QComboBox QAbstractItemView {
    background: #232328;
    color: #e6e6ea;
    border: 1px solid rgba(255,255,255,30);
    selection-background-color: #2d6cff;
    outline: none;
}
QCheckBox {
    color: rgba(232,232,238,230);
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
    spacing: 5px;
}
QCheckBox::indicator {
    width: 13px;
    height: 13px;
    border-radius: 3px;
    border: 1px solid rgba(255,255,255,60);
    background: rgba(20,20,24,235);
}
QCheckBox::indicator:checked {
    background: #2d6cff;
    border-color: #2d6cff;
}
QPushButton#Go {
    background: #2d6cff;
    border: none;
    border-radius: 5px;
    color: #ffffff;
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
    font-weight: 600;
    padding: 5px 14px;
}
QPushButton#Go:hover { background: #3d7bff; }
QPushButton#Go:pressed { background: #245ade; }
QPushButton#Mini {
    background: rgba(255,255,255,18);
    border: none;
    border-radius: 5px;
    color: rgba(232,232,238,225);
    font-family: "Microsoft YaHei UI";
    font-size: 11px;
    padding: 4px 10px;
}
QPushButton#Mini:hover { background: rgba(255,255,255,34); }
QToolButton#Nudge {
    background: rgba(255,255,255,16);
    border: none;
    border-radius: 4px;
    color: rgba(235,235,240,225);
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
QToolButton#Nudge:hover { background: rgba(255,255,255,36); }
QToolButton#Nudge:pressed { background: rgba(45,108,255,190); }
"""

SHAPES = [("rect", "矩形"), ("round", "圆角矩形"), ("ellipse", "椭圆"), ("lasso", "画笔圈选")]


class _Combo(QComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, e):
        e.ignore()


class _Spin(QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setKeyboardTracking(False)

    def wheelEvent(self, e):
        e.ignore()


class _DSpin(QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setKeyboardTracking(False)

    def wheelEvent(self, e):
        e.ignore()


class RetypePanel(QFrame):
    changed = Signal()
    applyRequested = Signal()
    closeRequested = Signal()
    shapeChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("RetypePanel")
        self.setStyleSheet(PANEL_QSS)
        self.setCursor(Qt.ArrowCursor)
        self._dx = 0
        self._dy = 0
        self._color = "#333333"
        self._loading = False
        self._pop = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 11)
        lay.setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = QLabel("改字")
        self.title.setObjectName("Title")
        head.addWidget(self.title)
        head.addStretch(1)
        self.btn_x = QPushButton("×")
        self.btn_x.setObjectName("Mini")
        self.btn_x.setFixedWidth(26)
        self.btn_x.setCursor(Qt.PointingHandCursor)
        self.btn_x.setFocusPolicy(Qt.NoFocus)
        head.addWidget(self.btn_x)
        lay.addLayout(head)

        r1 = QHBoxLayout()
        r1.setSpacing(6)
        r1.addWidget(QLabel("框选"))
        self.shape_combo = _Combo(self)
        for key, label in SHAPES:
            self.shape_combo.addItem(label, key)
        self.shape_combo.setMinimumWidth(96)
        r1.addWidget(self.shape_combo)
        r1.addWidget(QLabel("原字"))
        self.info = QLabel("")
        self.info.setObjectName("Hint")
        r1.addWidget(self.info, 1)
        lay.addLayout(r1)

        self.src_label = QLabel("")
        self.src_label.setObjectName("Hint")
        self.src_label.setWordWrap(True)
        self.src_label.setMaximumHeight(30)
        lay.addWidget(self.src_label)

        self.text_edit = QPlainTextEdit(self)
        self.text_edit.setPlaceholderText("输入新文字，可多行")
        self.text_edit.setMinimumHeight(52)
        self.text_edit.setMaximumHeight(78)
        lay.addWidget(self.text_edit)

        r2 = QHBoxLayout()
        r2.setSpacing(6)
        self._font = "msyh"
        self.font_label = QLabel("字体 自动匹配")
        self.font_label.setObjectName("Hint")
        r2.addWidget(self.font_label, 1)
        self.bold_chk = QCheckBox("粗")
        r2.addWidget(self.bold_chk)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        r3.setSpacing(6)
        r3.addWidget(QLabel("字号"))
        self.size_spin = _Spin(self)
        self.size_spin.setRange(0, 400)
        self.size_spin.setSpecialValueText("自动")
        self.size_spin.setValue(0)
        self.size_spin.setFixedWidth(58)
        r3.addWidget(self.size_spin)
        r3.addWidget(QLabel("字距"))
        self.track_spin = _DSpin(self)
        self.track_spin.setRange(-0.12, 0.5)
        self.track_spin.setSingleStep(0.01)
        self.track_spin.setDecimals(2)
        self.track_spin.setValue(0.0)
        self.track_spin.setFixedWidth(58)
        r3.addWidget(self.track_spin)
        r3.addWidget(QLabel("对齐"))
        self.align_combo = _Combo(self)
        for key, label in (("left", "左"), ("center", "中"), ("right", "右")):
            self.align_combo.addItem(label, key)
        self.align_combo.setFixedWidth(52)
        r3.addWidget(self.align_combo)
        r3.addStretch(1)
        lay.addLayout(r3)

        r4 = QHBoxLayout()
        r4.setSpacing(6)
        r4.addWidget(QLabel("颜色"))
        self.color_btn = QToolButton(self)
        self.color_btn.setObjectName("Nudge")
        self.color_btn.setFixedSize(QSize(26, 22))
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.setToolTip("文字颜色")
        r4.addWidget(self.color_btn)
        r4.addSpacing(6)
        r4.addWidget(QLabel("位置"))
        self.nudges = {}
        for key, text, tip in (
            ("left", "←", "左移 1 像素"),
            ("up", "↑", "上移 1 像素"),
            ("down", "↓", "下移 1 像素"),
            ("right", "→", "右移 1 像素"),
        ):
            b = QToolButton(self)
            b.setObjectName("Nudge")
            b.setText(text)
            b.setToolTip(tip)
            b.setFixedSize(QSize(24, 22))
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            self.nudges[key] = b
            r4.addWidget(b)
        self.pos_label = QLabel("0, 0")
        self.pos_label.setObjectName("Hint")
        r4.addWidget(self.pos_label)
        r4.addStretch(1)
        lay.addLayout(r4)

        r5 = QHBoxLayout()
        r5.setSpacing(6)
        self.btn_reset = QPushButton("还原位置")
        self.btn_reset.setObjectName("Mini")
        self.btn_reset.setCursor(Qt.PointingHandCursor)
        self.btn_reset.setFocusPolicy(Qt.NoFocus)
        r5.addWidget(self.btn_reset)
        r5.addStretch(1)
        self.btn_apply = QPushButton("应用")
        self.btn_apply.setObjectName("Go")
        self.btn_apply.setCursor(Qt.PointingHandCursor)
        self.btn_apply.setFocusPolicy(Qt.NoFocus)
        r5.addWidget(self.btn_apply)
        lay.addLayout(r5)

        self.set_color(self._color)
        self.text_edit.textChanged.connect(self._on_change)
        self.bold_chk.toggled.connect(self._on_change)
        self.size_spin.valueChanged.connect(self._on_change)
        self.track_spin.valueChanged.connect(self._on_change)
        self.align_combo.currentIndexChanged.connect(self._on_change)
        self.shape_combo.currentIndexChanged.connect(self._on_shape)
        self.color_btn.clicked.connect(self._pick_color)
        self.btn_apply.clicked.connect(self.applyRequested)
        self.btn_x.clicked.connect(self.closeRequested)
        self.btn_reset.clicked.connect(self._reset_pos)
        for key, btn in self.nudges.items():
            btn.clicked.connect(lambda _=False, k=key: self._nudge(k))

    def _on_shape(self, _idx):
        self.shapeChanged.emit(self.shape())

    def _on_change(self, *_args):
        if self._loading:
            return
        self.changed.emit()

    def _nudge(self, key):
        if key == "left":
            self._dx -= 1
        elif key == "right":
            self._dx += 1
        elif key == "up":
            self._dy -= 1
        else:
            self._dy += 1
        self.pos_label.setText("%d, %d" % (self._dx, self._dy))
        if not self._loading:
            self.changed.emit()

    def _reset_pos(self):
        self._dx = 0
        self._dy = 0
        self.pos_label.setText("0, 0")
        if not self._loading:
            self.changed.emit()

    def _pick_color(self):
        par = self.parentWidget() or self
        if self._pop is None:
            from ..ui.colorpopup import ColorPopup

            self._pop = ColorPopup(self._color, par)
            self._pop.picked.connect(self._on_color_picked)
        self._pop.hex.setText(self._color if self._color.startswith("#") else "#" + self._color)
        anchor = self.color_btn.mapTo(par, self.color_btn.rect().bottomLeft())
        self._pop.show_at(anchor)

    def _on_color_picked(self, color):
        self.set_color(color)
        self.changed.emit()

    def set_color(self, hexcolor):
        self._color = hexcolor or "#333333"
        pm = QPixmap(18, 18)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setBrush(QColor(self._color))
        p.setPen(QColor(255, 255, 255, 170))
        p.drawRoundedRect(1, 1, 16, 16, 3, 3)
        p.end()
        self.color_btn.setIcon(QIcon(pm))

    def color(self):
        return self._color

    def shape(self):
        return self.shape_combo.currentData() or "rect"

    def set_shape(self, key):
        for i in range(self.shape_combo.count()):
            if self.shape_combo.itemData(i) == key:
                self._loading = True
                self.shape_combo.setCurrentIndex(i)
                self._loading = False
                return

    def set_source(self, text, count=0):
        one = (text or "").replace("\n", " ")
        if len(one) > 46:
            one = one[:44] + "…"
        self.src_label.setText("原字：%s" % one if one else "")
        self.title.setText("改字")

    def set_idle(self):
        self._loading = True
        self.title.setText("改字")
        self.src_label.setText("拖框选字，或切到「画笔圈选」按住圈住文字，松开自动闭合识别")
        self.text_edit.clear()
        self.info.setText("")
        self._dx = 0
        self._dy = 0
        self.pos_label.setText("0, 0")
        self.btn_apply.setEnabled(True)
        self._loading = False

    def set_busy(self, busy):
        self.btn_apply.setEnabled(not busy)
        self.btn_reset.setEnabled(not busy)

    def focus_text(self):
        self.text_edit.setFocus(Qt.OtherFocusReason)
        self.text_edit.selectAll()

    def load_style(self, style, text=""):
        self._loading = True
        if text:
            self.text_edit.setPlainText(text)
        else:
            self.text_edit.clear()
        key = style.get("font") or "msyh"
        self.set_font(key)
        self.size_spin.setValue(int(style.get("size_px") or 0))
        self.bold_chk.setChecked(bool(style.get("bold")))
        self.track_spin.setValue(float(style.get("tracking") or 0.0))
        self.set_color(style.get("color") or "#333333")
        for i in range(self.align_combo.count()):
            if self.align_combo.itemData(i) == (style.get("align") or "left"):
                self.align_combo.setCurrentIndex(i)
                break
        self.info.setText("检测 %dpx" % int(style.get("size_px") or 0) if style.get("size_px") else "")
        self._dx = 0
        self._dy = 0
        self.pos_label.setText("0, 0")
        self._loading = False

    def set_font(self, key):
        self._font = key or "msyh"
        label = ""
        for k, lb in font_choices():
            if k == self._font:
                label = lb
                break
        self.font_label.setText("字体 %s（自动匹配）" % (label or self._font))

    def params(self):
        return {
            "font": self._font,
            "size_px": int(self.size_spin.value()),
            "color": self._color,
            "bold": self.bold_chk.isChecked(),
            "tracking": float(self.track_spin.value()),
            "align": self.align_combo.currentData() or "left",
            "dx": self._dx,
            "dy": self._dy,
        }

    def text(self):
        return self.text_edit.toPlainText()

    def pref_height(self, w):
        self.setFixedWidth(int(w))
        self.adjustSize()
        h = self.sizeHint().height()
        return max(300, min(430, int(h)))
