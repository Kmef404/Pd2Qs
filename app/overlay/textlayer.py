from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QTextCursor, QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

BASE_QSS = """
QFrame#Glass { background: rgba(26,26,31,242); border: 1px solid rgba(255,255,255,28);
    border-radius: 10px; }
QLabel { color: #cfcfd8; font-family: "Microsoft YaHei UI"; font-size: 12px;
    background: transparent; }
QPlainTextEdit { background: rgba(17,17,21,238); color: #eaeaf0;
    border: 1px solid rgba(255,255,255,22); border-radius: 8px;
    selection-background-color: rgba(45,108,255,190); selection-color: #ffffff;
    font-family: "Microsoft YaHei UI"; font-size: 14px; padding: 8px; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 4px 12px; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QPushButton:hover { background: #35353f; }
QPushButton#Blue { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Blue:hover { background: #3f7bff; }
QPushButton#Green { background: #1f9d55; border-color: #1f9d55; color: #ffffff; }
QPushButton#Flat { background: transparent; border: none; color: #9a9aa5; padding: 2px 6px; }
QPushButton#Flat:hover { color: #ffffff; background: rgba(255,255,255,24); }
QComboBox { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 3px 6px; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QComboBox QAbstractItemView { background: #232328; color: #e8e8ee;
    selection-background-color: #2d6cff; border: 1px solid rgba(255,255,255,30); }
QTextEdit { background: rgba(17,17,21,238); color: #eaeaf0;
    border: 1px solid rgba(255,255,255,22); border-radius: 8px;
    font-family: "Microsoft YaHei UI"; font-size: 13px; padding: 6px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: rgba(255,255,255,40); border-radius: 3px;
    min-height: 30px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
"""


def restyle(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class NoWheelCombo(QComboBox):
    def wheelEvent(self, e):
        e.ignore()


class TextLayer(QFrame):
    selectionChanged = Signal(bool)
    copyRequested = Signal(str)
    translateRequested = Signal(str)
    closeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Glass")
        self.setStyleSheet(BASE_QSS)
        self.setCursor(Qt.ArrowCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        head = QHBoxLayout()
        head.setSpacing(6)
        self.title = QLabel("识别到的文字")
        self.title.setStyleSheet("color:#9ec1ff;font-weight:600;")
        head.addWidget(self.title)
        head.addStretch(1)
        b_all = QPushButton("全选")
        b_all.setObjectName("Flat")
        b_copy = QPushButton("复制全部")
        b_copy.setObjectName("Flat")
        b_x = QPushButton("×")
        b_x.setObjectName("Flat")
        b_x.setFixedWidth(24)
        for b in (b_all, b_copy, b_x):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            head.addWidget(b)
        lay.addLayout(head)

        self.browser = QPlainTextEdit()
        self.browser.setReadOnly(True)
        self.browser.setFocusPolicy(Qt.NoFocus)
        self.browser.setAttribute(Qt.WA_InputMethodEnabled, False)
        self.browser.setInputMethodHints(Qt.ImhNone)
        self.browser.setFrameShape(QFrame.NoFrame)
        self.browser.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.browser.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.browser.document().setDocumentMargin(10)
        lay.addWidget(self.browser, 1)

        b_all.clicked.connect(self._all)
        b_copy.clicked.connect(lambda: self.copyRequested.emit(self.browser.toPlainText()))
        b_x.clicked.connect(self.closeRequested)
        self.browser.selectionChanged.connect(self._on_sel)

    def paintEvent(self, e):
        from ..logbook import trace

        n = getattr(self, "_pn", 0)
        self._pn = n + 1
        if n < 4:
            trace("panel paint begin #%d visible=%s" % (n, self.isVisible()))
        super().paintEvent(e)
        if n < 4:
            trace("panel paint end #%d" % n)

    def _all(self):
        cur = self.browser.textCursor()
        cur.select(QTextCursor.Document)
        self.browser.setTextCursor(cur)

    def _on_sel(self):
        self.selectionChanged.emit(self.browser.textCursor().hasSelection())

    def set_text(self, text):
        self.browser.setPlainText(text)
        self.title.setText("识别到的文字 · %d 字符" % len(text or ""))

    def set_loading(self):
        self.browser.setPlainText("")
        self.title.setText("正在识别文字…")

    def text(self):
        return self.browser.toPlainText()

    def selected(self):
        cur = self.browser.textCursor()
        return cur.selectedText().replace("\u2029", "\n") if cur.hasSelection() else ""

    def selection_rect(self):
        cur = self.browser.textCursor()
        r = self.browser.cursorRect(cur)
        p = self.browser.mapTo(self.parentWidget(), r.bottomLeft())
        return p


class SelBar(QFrame):
    copyClicked = Signal(str)
    translateClicked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Glass")
        self.setStyleSheet(BASE_QSS)
        self.setCursor(Qt.ArrowCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(4)
        self.b_copy = QPushButton("复制")
        self.b_copy.setObjectName("Blue")
        self.b_trans = QPushButton("翻译")
        self.b_trans.setObjectName("Blue")
        for b in (self.b_copy, self.b_trans):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            lay.addWidget(b)
        self._payload = ""
        self.b_copy.clicked.connect(self._copy)
        self.b_trans.clicked.connect(lambda: self.translateClicked.emit(self._payload))

    def set_payload(self, text):
        self._payload = text or ""
        self.b_copy.setText("复制")
        self.b_copy.setObjectName("Blue")
        self.b_copy.setStyleSheet("")
        restyle(self.b_copy)

    def _copy(self):
        QGuiApplication.clipboard().setText(self._payload)
        self.copyClicked.emit(self._payload)
        self.b_copy.setObjectName("Green")
        self.b_copy.setStyleSheet("")
        restyle(self.b_copy)
        self.b_copy.setText("已复制")


class LangBar(QFrame):
    go = Signal(str, str)
    closed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Glass")
        self.setStyleSheet(BASE_QSS)
        self.setCursor(Qt.ArrowCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(6)

        self.src = NoWheelCombo()
        self.src.setFixedWidth(112)
        self.dst = NoWheelCombo()
        self.dst.setFixedWidth(112)
        from ..ocr.translate import LANGS

        self.src.addItem("自动识别", "")
        for name, code in LANGS:
            self.src.addItem(name, code)
        for name, code in LANGS:
            self.dst.addItem(name, code)
        self.arrow = QLabel("→")
        self.b_go = QPushButton("翻译")
        self.b_go.setObjectName("Blue")
        self.b_x = QPushButton("×")
        self.b_x.setObjectName("Flat")
        self.b_x.setFixedWidth(24)
        for b in (self.b_go, self.b_x):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
        lay.addWidget(QLabel("语言"))
        lay.addWidget(self.src)
        lay.addWidget(self.arrow)
        lay.addWidget(self.dst)
        lay.addWidget(self.b_go)
        lay.addWidget(self.b_x)

        self.b_go.clicked.connect(self._go)
        self.b_x.clicked.connect(self.closed)

    def _go(self):
        self.go.emit(self.src.currentData() or "", self.dst.currentData() or "zh")

    def set_dst(self, code):
        i = self.dst.findData(code)
        if i >= 0:
            self.dst.setCurrentIndex(i)

    def set_src(self, code):
        i = self.src.findData(code or "")
        if i >= 0:
            self.src.setCurrentIndex(i)

    def dst_code(self):
        return self.dst.currentData() or "zh"

    def src_code(self):
        return self.src.currentData() or ""

    def set_busy(self, busy):
        self.b_go.setEnabled(not busy)
        self.b_go.setText("翻译中…" if busy else "翻译")


class ResultBox(QFrame):
    closeRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Glass")
        self.setStyleSheet(BASE_QSS)
        self.setCursor(Qt.ArrowCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        head = QHBoxLayout()
        self.title = QLabel("译文")
        self.title.setStyleSheet("color:#9ec1ff;font-weight:600;")
        head.addWidget(self.title)
        head.addStretch(1)
        self.b_copy = QPushButton("复制")
        self.b_copy.setObjectName("Blue")
        self.b_x = QPushButton("×")
        self.b_x.setObjectName("Flat")
        self.b_x.setFixedWidth(24)
        for b in (self.b_copy, self.b_x):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
            head.addWidget(b)
        lay.addLayout(head)

        self.edit = QTextEdit()
        self.edit.setReadOnly(True)
        lay.addWidget(self.edit, 1)

        self.b_copy.clicked.connect(self._copy)
        self.b_x.clicked.connect(self.closeRequested)

    def set_text(self, text, title="译文"):
        self.edit.setPlainText(text or "")
        self.title.setText(title)
        self.b_copy.setText("复制")
        self.b_copy.setObjectName("Blue")
        self.b_copy.setStyleSheet("")
        restyle(self.b_copy)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.edit.toPlainText())
        self.b_copy.setText("已复制")
        self.b_copy.setObjectName("Green")
        self.b_copy.setStyleSheet("")
        restyle(self.b_copy)

    def pref_height(self, w):
        self.setFixedWidth(int(w))
        return 300


def place_near(child, anchor, host, size, prefer="below", margin=8):
    x = anchor.x()
    y = anchor.y() + margin
    w = size.width()
    h = size.height()
    if prefer == "above" or y + h > host.height() - 6:
        y = anchor.y() - h - margin
    if y < 6:
        y = 6
    if x + w > host.width() - 6:
        x = host.width() - w - 6
    if x < 6:
        x = 6
    child.move(QPoint(int(x), int(y)))
    child.resize(QSize(int(w), int(h)))
