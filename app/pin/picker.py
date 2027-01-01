import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff")

STYLE = """
QDialog, QWidget#Root { background: #17171c; }
QLabel { color: #d5d5de; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QLabel#Head { color: #f0f0f4; font-size: 14px; font-weight: 600; }
QLabel#Path { color: #8f8f9a; font-size: 11px; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 5px 14px; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QPushButton:hover { background: #35353f; }
QPushButton#Primary { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Primary:hover { background: #3f7bff; }
QPushButton#Primary:disabled { background: #2b2b33; border-color: #3a3a44; color: #6a6a74; }
QScrollArea { background: #17171c; border: none; }
QWidget#Grid { background: #17171c; }
QFrame#Tile { background: #1f1f26; border: 1px solid #2a2a33; border-radius: 8px; }
QFrame#Tile[sel="true"] { border: 2px solid #2d6cff; background: #23232d; }
QFrame#Tile:hover { background: #24242d; }
QScrollBar:vertical { background: transparent; width: 10px; border: none; }
QScrollBar::handle:vertical { background: rgba(255,255,255,40); border-radius: 3px;
    min-height: 30px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


class Tile(QFrame):
    clicked = Signal(object)
    opened = Signal(object)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = Path(path)
        self.setObjectName("Tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(QSize(196, 168))
        self.setProperty("sel", "false")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)

        self.thumb = QLabel(self)
        self.thumb.setFixedSize(QSize(184, 112))
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setStyleSheet("background:#101014;border-radius:5px;")
        lay.addWidget(self.thumb)

        name = QLabel(self.path.stem[:18], self)
        name.setStyleSheet("color:#dcdce4;font-size:11px;")
        lay.addWidget(name)

        try:
            import datetime

            t = datetime.datetime.fromtimestamp(self.path.stat().st_mtime).strftime("%m-%d %H:%M")
        except Exception:
            t = ""
        meta = QLabel(t, self)
        meta.setObjectName("Path")
        lay.addWidget(meta)

        self._load_thumb()

    def _load_thumb(self):
        reader = QImageReader(str(self.path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and size.width() > 0:
            k = min(184.0 / size.width(), 112.0 / size.height())
            reader.setScaledSize(QSize(max(1, int(size.width() * k)), max(1, int(size.height() * k))))
        img = reader.read()
        if img.isNull():
            self.thumb.setText("无法预览")
            return
        pm = QPixmap.fromImage(img)
        self.thumb.setPixmap(pm)

    def set_selected(self, on):
        self.setProperty("sel", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self)
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.opened.emit(self)
        super().mouseDoubleClickEvent(e)


class PinPicker(QWidget):
    pinRequested = Signal(str)

    def __init__(self, start_dir=None, parent=None):
        super().__init__(parent, Qt.Window | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        self.setObjectName("Root")
        self.setStyleSheet(STYLE)
        self.setWindowTitle("选择要贴到屏幕的图片")
        self.resize(920, 640)
        self.folder = Path(start_dir or Path.home())
        self.selected = None
        self.tiles = []
        self._cols = 4

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("图片库")
        t.setObjectName("Head")
        head.addWidget(t)
        self.path_label = QLabel("")
        self.path_label.setObjectName("Path")
        head.addWidget(self.path_label)
        head.addStretch(1)
        b_dir = QPushButton("换目录")
        b_dir.clicked.connect(self.pick_dir)
        b_re = QPushButton("刷新")
        b_re.clicked.connect(self.reload)
        head.addWidget(b_dir)
        head.addWidget(b_re)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.holder = QWidget()
        self.holder.setObjectName("Grid")
        self.grid = QGridLayout(self.holder)
        self.grid.setContentsMargins(2, 2, 2, 2)
        self.grid.setSpacing(10)
        self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.scroll.setWidget(self.holder)
        root.addWidget(self.scroll, 1)

        self.empty = QLabel("这个目录里还没有图片，换个目录或先截几张图")
        self.empty.setAlignment(Qt.AlignCenter)
        self.empty.setStyleSheet("color:#7b7b86;font-size:12px;")
        root.addWidget(self.empty)

        foot = QHBoxLayout()
        foot.addStretch(1)
        b_cancel = QPushButton("取消")
        b_cancel.clicked.connect(self.close)
        self.b_pin = QPushButton("贴到屏幕")
        self.b_pin.setObjectName("Primary")
        self.b_pin.setEnabled(False)
        self.b_pin.clicked.connect(self._pin)
        foot.addWidget(b_cancel)
        foot.addWidget(self.b_pin)
        root.addLayout(foot)

        self.reload()

    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择图片目录", str(self.folder))
        if d:
            self.folder = Path(d)
            self.selected = None
            self.b_pin.setEnabled(False)
            self.reload()

    def _files(self):
        out = []
        try:
            for p in self.folder.iterdir():
                if p.is_file() and p.suffix.lower() in IMAGE_EXT:
                    out.append(p)
        except Exception:
            return []
        out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return out

    def reload(self):
        while self.grid.count():
            it = self.grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
        self.tiles = []
        self.path_label.setText(str(self.folder))
        files = self._files()
        self.empty.setVisible(not files)
        self.scroll.setVisible(bool(files))
        for p in files:
            t = Tile(p, self.holder)
            t.clicked.connect(self._select)
            t.opened.connect(self._open)
            self.tiles.append(t)
        self._relayout()

    def _relayout(self):
        for i in reversed(range(self.grid.count())):
            it = self.grid.takeAt(i)
            w = it.widget()
            if w is not None:
                w.setParent(self.holder)
        cols = max(1, int((self.scroll.width() - 26) / 206))
        self._cols = cols
        for i, t in enumerate(self.tiles):
            self.grid.addWidget(t, i // cols, i % cols)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cols = max(1, int((self.scroll.width() - 26) / 206))
        if cols != self._cols:
            self._relayout()

    def _select(self, tile):
        self.selected = tile.path
        for t in self.tiles:
            t.set_selected(t is tile)
        self.b_pin.setEnabled(True)

    def _open(self, tile):
        self.selected = tile.path
        self._pin()

    def _pin(self):
        if self.selected is None:
            return
        self.pinRequested.emit(str(self.selected))
        self.close()

    def selected_path(self):
        return str(self.selected) if self.selected else ""


def load_image(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    return reader.read()
