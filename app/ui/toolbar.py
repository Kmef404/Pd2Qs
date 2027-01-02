from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from .icons import make_icon
from .colorpopup import ColorPopup

STYLE = """
QWidget#ShotBar {
    background: rgba(28,28,32,238);
    border: 1px solid rgba(255,255,255,18);
    border-radius: 9px;
}
QToolButton {
    border: none;
    border-radius: 5px;
    padding: 3px;
    background: transparent;
}
QToolButton:hover {
    background: rgba(255,255,255,28);
}
QToolButton:checked {
    background: rgba(45,108,255,220);
}
QToolButton:pressed {
    background: rgba(255,255,255,40);
}
QFrame#Sep {
    background: rgba(255,255,255,30);
    max-width: 1px;
    min-width: 1px;
}
QLabel#Dim {
    color: rgba(235,235,240,210);
    font-family: "Microsoft YaHei UI";
    font-size: 12px;
}
"""

TOOLS = [
    ("move", "选择 / 移动", "move"),
    ("rect", "矩形", "rect"),
    ("ellipse", "椭圆", "ellipse"),
    ("arrow", "箭头", "arrow"),
    ("line", "直线", "line"),
    ("leaf", "柳叶笔", "leaf"),
    ("pen", "画笔", "pen"),
    ("marker", "荧光笔", "marker"),
    ("text", "文字", "text"),
    ("number", "序号", "number"),
    ("mosaic", "马赛克", "mosaic"),
    ("highlight", "高亮", "highlight"),
    ("fill", "颜色填充", "fill"),
    ("picker", "取色器", "picker"),
]


class ShotBar(QWidget):
    toolChanged = Signal(str)
    actionRequested = Signal(str)
    colorChanged = Signal(str)
    widthChanged = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ShotBar")
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(2)

        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self._buttons = {}
        for key, tip, icon in TOOLS:
            btn = self._mk(tip, icon)
            btn.setCheckable(True)
            self.group.addButton(btn)
            self._buttons[key] = btn
            lay.addWidget(btn)
            btn.clicked.connect(lambda _=False, k=key: self._on_tool(k))

        lay.addWidget(self._sep())

        self.undo_btn = self._mk("撤销 (Ctrl+Z)", "undo")
        self.redo_btn = self._mk("重做 (Ctrl+Y)", "redo")
        lay.addWidget(self.undo_btn)
        lay.addWidget(self.redo_btn)
        self.undo_btn.clicked.connect(lambda: self.actionRequested.emit("undo"))
        self.redo_btn.clicked.connect(lambda: self.actionRequested.emit("redo"))

        lay.addWidget(self._sep())

        self.color_btn = QToolButton(self)
        self.color_btn.setToolTip("颜色")
        self.color_btn.setFixedSize(QSize(24, 24))
        self.color_btn.setCursor(Qt.PointingHandCursor)
        self.color_btn.clicked.connect(self._pick_color)
        lay.addWidget(self.color_btn)

        self.width_btn = self._mk("线宽", "marker")
        self.width_btn.setToolTip("线宽")
        self.width_btn.clicked.connect(self._pick_width)
        lay.addWidget(self.width_btn)

        self.size_label = QLabel("", self)
        self.size_label.setObjectName("Dim")
        self.size_label.setAlignment(Qt.AlignCenter)
        self.size_label.setMinimumWidth(96)
        self.size_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)
        lay.addWidget(self.size_label)

        lay.addWidget(self._sep())

        self.save_btn = self._mk("保存 (Ctrl+S)", "check")
        self.copy_btn = self._mk("复制 (Ctrl+C)", "copy")
        self.pin_btn = self._mk("贴到屏幕 (Ctrl+T)", "pin")
        self.ocr_btn = self._mk("识别文字（可选中复制或翻译）", "ocr")
        self.retype_btn = self._mk("改字（无痕替换图中文字）", "retype")
        self.water_btn = self._mk("添加水印", "watermark")
        self.collage_btn = self._mk("拼图", "collage")
        self.close_btn = self._mk("退出 (Esc)", "close")
        lay.addWidget(self.copy_btn)
        lay.addWidget(self.pin_btn)
        lay.addWidget(self.ocr_btn)
        lay.addWidget(self.retype_btn)
        lay.addWidget(self.water_btn)
        lay.addWidget(self.collage_btn)
        lay.addWidget(self.save_btn)
        lay.addWidget(self.close_btn)
        self.save_btn.clicked.connect(lambda: self.actionRequested.emit("save"))
        self.copy_btn.clicked.connect(lambda: self.actionRequested.emit("copy"))
        self.pin_btn.clicked.connect(lambda: self.actionRequested.emit("pin"))
        self.ocr_btn.clicked.connect(lambda: self.actionRequested.emit("ocr"))
        self.retype_btn.clicked.connect(lambda: self.actionRequested.emit("retype"))
        self.water_btn.clicked.connect(lambda: self.actionRequested.emit("watermark"))
        self.collage_btn.clicked.connect(lambda: self.actionRequested.emit("collage"))
        self.close_btn.clicked.connect(lambda: self.actionRequested.emit("cancel"))

        self.set_tool("move")
        self.set_color("#FF3B30")
        self.set_width(3)

    def _mk(self, tip, icon):
        btn = QToolButton(self)
        btn.setToolTip(tip)
        btn.setIcon(make_icon(icon))
        btn.setIconSize(QSize(20, 20))
        btn.setFixedSize(QSize(30, 30))
        btn.setCursor(Qt.PointingHandCursor)
        btn.setAutoRaise(True)
        return btn

    def _sep(self):
        f = QFrame(self)
        f.setObjectName("Sep")
        f.setFrameShape(QFrame.VLine)
        f.setFixedWidth(9)
        f.setStyleSheet("background: transparent;")
        inner = QFrame(f)
        return f

    def _on_tool(self, key):
        self.set_tool(key, emit=True)

    def set_tool(self, key, emit=True):
        self._tool = key
        if key in self._buttons:
            self._buttons[key].setChecked(True)
        if emit:
            self.toolChanged.emit(key)

    def current_tool(self):
        return getattr(self, "_tool", "move")

    def _pick_color(self):
        self._open_color(self.color_btn, self._color, self._apply_color)

    def _open_color(self, anchor, current, on_pick):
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

    def _apply_color(self, hexcolor):
        self.set_color(hexcolor)
        self.colorChanged.emit(self._color)

    def set_color(self, hexcolor):
        self._color = hexcolor
        pm = QPixmap(18, 18)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setBrush(QColor(hexcolor))
        p.setPen(QColor(255, 255, 255, 180))
        p.drawEllipse(1, 1, 16, 16)
        p.end()
        from PySide6.QtGui import QIcon

        self.color_btn.setIcon(QIcon(pm))

    def color(self):
        return getattr(self, "_color", "#FF3B30")

    def _pick_width(self):
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#232328;color:#e6e6ea;border:1px solid rgba(255,255,255,30);}"
            "QMenu::item{padding:5px 22px;}QMenu::item:selected{background:#2d6cff;}"
        )
        for w in (1, 2, 3, 5, 8, 12):
            act = QAction("%d px" % w, menu)
            act.setData(w)
            act.triggered.connect(lambda _=False, v=w: self._apply_width(v))
            menu.addAction(act)
        menu.exec(self.width_btn.mapToGlobal(self.width_btn.rect().bottomLeft()))

    def _apply_width(self, w):
        self.set_width(w)
        self.widthChanged.emit(w)

    def set_width(self, w):
        self._width = w
        self.width_btn.setToolTip("线宽 %d px" % w)

    def width(self):
        return getattr(self, "_width", 3)

    def set_size_text(self, text):
        self.size_label.setText(text)

    def set_scale(self, s):
        s = max(0.7, min(1.0, float(s)))
        if abs(s - getattr(self, "_scale", 0.0)) < 0.01:
            return
        self._scale = s
        side = int(round(30 * s))
        icon = int(round(20 * s))
        self.group.blockSignals(True)
        for btn in self._buttons.values():
            btn.setFixedSize(QSize(side, side))
            btn.setIconSize(QSize(icon, icon))
        self.group.blockSignals(False)
        for btn in (
            self.undo_btn,
            self.redo_btn,
            self.width_btn,
            self.save_btn,
            self.copy_btn,
            self.pin_btn,
            self.ocr_btn,
            self.retype_btn,
            self.water_btn,
            self.collage_btn,
            self.close_btn,
        ):
            btn.setFixedSize(QSize(side, side))
            btn.setIconSize(QSize(icon, icon))
        self.color_btn.setFixedSize(QSize(int(round(24 * s)), int(round(24 * s))))
        lay = self.layout()
        if lay is not None:
            lay.setSpacing(2 if s > 0.86 else 1)
            lay.setContentsMargins(7 if s < 0.86 else 8, 5, 7 if s < 0.86 else 8, 5)
        self.size_label.setMinimumWidth(int(round(96 * max(0.82, s))))

    def set_undo_state(self, can_undo, can_redo):
        self.undo_btn.setEnabled(can_undo)
        self.redo_btn.setEnabled(can_redo)
        self.undo_btn.setIcon(make_icon("undo", "#f2f2f7" if can_undo else "#5e5e68"))
        self.redo_btn.setIcon(make_icon("redo", "#f2f2f7" if can_redo else "#5e5e68"))
