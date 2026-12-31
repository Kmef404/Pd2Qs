from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
)

STYLE = """
QDialog { background: #1d1d21; }
QLabel { color: #dcdce2; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QTextEdit { background: #26262d; color: #eaeaf0; border: 1px solid #37373f;
    border-radius: 8px; padding: 8px; font-family: "Microsoft YaHei UI"; font-size: 14px; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 5px 16px; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton:hover { background: #35353f; }
QPushButton#Copy { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Copy[copied="true"] { background: #17b26a; border-color: #17b26a; }
"""


class TextResultDialog(QDialog):
    def __init__(self, title, text, sub_title=None, sub_text=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setStyleSheet(STYLE)
        self.resize(760, 520)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        head = QLabel(title)
        root.addWidget(head)

        split = QSplitter(Qt.Vertical if sub_text is None else Qt.Vertical)
        self.edit = QTextEdit()
        self.edit.setPlainText(text)
        split.addWidget(self.edit)
        self.sub = None
        if sub_text is not None:
            self.sub = QTextEdit()
            self.sub.setPlainText(sub_text)
            split.addWidget(self.sub)
        root.addWidget(split, 1)

        bar = QHBoxLayout()
        self.tip = QLabel("")
        self.tip.setStyleSheet("color:#8a8a95;")
        bar.addWidget(self.tip)
        bar.addStretch(1)
        self.copy_btn = QPushButton("复制文本")
        self.copy_btn.setObjectName("Copy")
        self.copy_btn.clicked.connect(self._copy)
        bar.addWidget(self.copy_btn)
        close = QPushButton("关闭")
        close.clicked.connect(self.accept)
        bar.addWidget(close)
        root.addLayout(bar)
        self._text = text

    def _copy(self):
        QGuiApplication.clipboard().setText(self.edit.toPlainText())
        self.copy_btn.setText("已复制")
        self.copy_btn.setProperty("copied", "true")
        self.copy_btn.style().unpolish(self.copy_btn)
        self.copy_btn.style().polish(self.copy_btn)
        QTimer.singleShot(1600, self._reset_copy)

    def _reset_copy(self):
        try:
            self.copy_btn.setText("复制文本")
            self.copy_btn.setProperty("copied", "false")
            self.copy_btn.style().unpolish(self.copy_btn)
            self.copy_btn.style().polish(self.copy_btn)
        except Exception:
            pass
