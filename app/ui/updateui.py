from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..config import APP_TITLE, APP_VERSION
from .appicon import make_app_icon

PANEL_QSS = """
QWidget#UpdCard { background: #1b1b21; border: 1px solid #2c2c36; border-radius: 12px; }
QLabel#UpdTitle { color: #f2f2f6; font-family: "Microsoft YaHei UI"; font-size: 15px; font-weight: 600; }
QLabel#UpdSub { color: #8b8b96; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QLabel#UpdState { color: #9a9aa5; font-family: "Microsoft YaHei UI"; font-size: 12px; }
QTextBrowser { background: #16161b; border: 1px solid #26262e; border-radius: 8px;
    color: #cfcfd8; font-family: "Microsoft YaHei UI"; font-size: 12px; padding: 8px 4px 8px 8px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: rgba(226,226,236,150); border-radius: 4px;
    min-height: 32px; margin: 3px; }
QScrollBar::handle:vertical:hover { background: rgba(240,240,248,210); }
QScrollBar::handle:vertical:pressed { background: rgba(255,255,255,245); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; background: none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; border: none; }
QScrollBar::handle:horizontal { background: rgba(226,226,236,150); border-radius: 4px;
    min-width: 32px; margin: 3px; }
QScrollBar::handle:horizontal:hover { background: rgba(240,240,248,210); }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; border: none; background: none; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
QProgressBar { background: #20202a; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #2d6cff; border-radius: 3px; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 6px 16px; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton:hover { background: #35353f; }
QPushButton#Primary { background: #2d6cff; border-color: #2d6cff; color: #ffffff; }
QPushButton#Primary:hover { background: #3f7bff; }
QPushButton#UpdClose { background: transparent; border: none; color: #9a9aa5;
    padding: 0; font-size: 15px; }
QPushButton#UpdClose:hover { color: #ffffff; background: #2c2c36; border-radius: 6px; }
"""


class UpdateDialog(QWidget):
    startRequested = Signal()
    backgroundRequested = Signal()
    dismissed = Signal()

    def __init__(self, info, parent=None):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(560)
        self.setWindowIcon(make_app_icon())
        self.setStyleSheet(PANEL_QSS)
        self._info = info
        self._done = False

        card = QFrame()
        card.setObjectName("UpdCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)

        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 16, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(make_app_icon().pixmap(QSize(22, 22)))
        head.addWidget(icon)
        has_pkg = bool(info.get("asset"))
        title_text = "发现新版本 v%s" % info.get("version", "") if has_pkg else "GitHub 仓库有更新"
        title = QLabel(title_text)
        title.setObjectName("UpdTitle")
        head.addWidget(title)
        head.addStretch(1)
        close = QPushButton("✕")
        close.setObjectName("UpdClose")
        close.setFixedSize(QSize(26, 26))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self._later)
        head.addWidget(close)
        lay.addLayout(head)

        if has_pkg:
            sub_text = "当前版本 %s  ·  有新版本可自动更新" % APP_VERSION
        else:
            sub_text = "当前版本 %s  ·  源码已更新到 %s，暂未提供安装包" % (
                APP_VERSION,
                info.get("version") or "最新",
            )
        sub = QLabel(sub_text)
        sub.setObjectName("UpdSub")
        lay.addWidget(sub)

        notes = QTextBrowser()
        notes.setFrameShape(QFrame.NoFrame)
        notes.setFixedHeight(190)
        notes.setOpenExternalLinks(True)
        notes.setHtml(self._notes_html(info.get("notes") or "作者没有写更新说明。"))
        lay.addWidget(notes)

        self.bar = QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.hide()
        lay.addWidget(self.bar)

        foot = QHBoxLayout()
        self.state = QLabel("")
        self.state.setObjectName("UpdState")
        foot.addWidget(self.state, 1)
        self.btn_later = QPushButton("后台更新")
        self.btn_later.setToolTip("收起主界面到托盘，在后台把更新下完并重启")
        self.btn_later.clicked.connect(self.background)
        foot.addWidget(self.btn_later)
        self.btn_go = QPushButton("立即更新" if info.get("asset") else "前往仓库")
        self.btn_go.setObjectName("Primary")
        self.btn_go.clicked.connect(self._go)
        foot.addWidget(self.btn_go)
        lay.addLayout(foot)

    def _notes_html(self, text):
        safe = (
            text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace("\r\n", "\n").replace("\n", "<br>")
        )
        return "<div style='line-height:160%%'>%s</div>" % safe

    def _go(self):
        if self._done:
            return
        if self._info.get("asset"):
            self.startRequested.emit()
            self.btn_go.setEnabled(False)
            self.btn_go.setText("正在更新")
        else:
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl

            QDesktopServices.openUrl(QUrl(self._info.get("url") or ""))
            self.hide()

    def _later(self):
        if self._done:
            return
        self.hide()
        self.dismissed.emit()

    def background(self):
        if self._done or not self._info.get("asset"):
            return
        self.hide()
        self.backgroundRequested.emit()

    def begin_download(self):
        self._done = False
        self.bar.show()
        self.bar.setRange(0, 0)
        self.state.setText("正在连接更新服务器…")
        self.btn_go.setEnabled(False)
        self.btn_go.setText("正在更新")

    def set_progress(self, got, total):
        self.bar.show()
        if self.btn_go.isEnabled():
            self.btn_go.setEnabled(False)
            self.btn_go.setText("正在更新")
        if total:
            pct = int(got * 100 / total)
            self.bar.setRange(0, 100)
            self.bar.setValue(max(0, min(100, pct)))
            self.state.setText("正在下载  %d%%   %s / %s" % (pct, _mb(got), _mb(total)))
        else:
            self.bar.setRange(0, 0)
            self.state.setText("正在下载  %s" % _mb(got))

    def set_state(self, text):
        self.state.setText(text)

    def finish(self):
        self._done = True
        self.bar.setRange(0, 100)
        self.bar.setValue(100)
        self.state.setText("更新完成，正在重启")
        self.btn_later.setEnabled(False)
        self.btn_go.setEnabled(False)

    def fail(self, text):
        self._done = False
        self.bar.hide()
        self.state.setText(text)
        self.btn_go.setEnabled(True)
        self.btn_go.setText("重试")

    def show_center(self, host=None):
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        if host is not None and host.isVisible():
            g = host.frameGeometry()
            x = g.center().x() - self.width() // 2
            y = g.center().y() - self.height() // 2
        else:
            x = scr.center().x() - self.width() // 2
            y = scr.center().y() - self.height() // 2
        x = max(scr.left() + 8, min(x, scr.right() - self.width() - 8))
        y = max(scr.top() + 8, min(y, scr.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()


class CheckDialog(QWidget):
    dismissed = Signal()

    def __init__(self, version, parent=None):
        super().__init__(None)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setFixedWidth(420)
        self.setWindowIcon(make_app_icon())
        self.setStyleSheet(PANEL_QSS)

        card = QFrame()
        card.setObjectName("UpdCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 16, 16, 16)
        lay.setSpacing(10)

        head = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(make_app_icon().pixmap(QSize(22, 22)))
        head.addWidget(icon)
        self.title = QLabel("检查更新")
        self.title.setObjectName("UpdTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        close = QPushButton("✕")
        close.setObjectName("UpdClose")
        close.setFixedSize(QSize(26, 26))
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self._close)
        head.addWidget(close)
        lay.addLayout(head)

        self.sub = QLabel("当前版本 v%s" % version)
        self.sub.setObjectName("UpdSub")
        lay.addWidget(self.sub)

        self.body = QLabel("正在检查更新…")
        self.body.setObjectName("UpdSub")
        self.body.setMinimumHeight(46)
        self.body.setWordWrap(True)
        lay.addWidget(self.body)

        foot = QHBoxLayout()
        foot.addStretch(1)
        self.btn = QPushButton("关闭")
        self.btn.setObjectName("Primary")
        self.btn.clicked.connect(self._close)
        self.btn.hide()
        foot.addWidget(self.btn)
        lay.addLayout(foot)

    def set_state(self, title, body, button="知道了"):
        self.title.setText(title)
        self.body.setText(body)
        self.btn.setText(button)
        self.btn.show()
        self.adjustSize()
        self.raise_()
        self.activateWindow()

    def _close(self):
        self.hide()
        self.dismissed.emit()
        self.deleteLater()

    def show_center(self, host=None):
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        if host is not None and host.isVisible():
            g = host.frameGeometry()
            x = g.center().x() - self.width() // 2
            y = g.center().y() - self.height() // 2
        else:
            x = scr.center().x() - self.width() // 2
            y = scr.center().y() - self.height() // 2
        x = max(scr.left() + 8, min(x, scr.right() - self.width() - 8))
        y = max(scr.top() + 8, min(y, scr.bottom() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()


class UpdateToast(QWidget):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(None)
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(360)
        self.setStyleSheet(PANEL_QSS)
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self.hide)

        card = QFrame()
        card.setObjectName("UpdCard")
        card.setAttribute(Qt.WA_StyledBackground, True)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(7)

        head = QHBoxLayout()
        head.setSpacing(8)
        icon = QLabel()
        icon.setPixmap(make_app_icon().pixmap(QSize(18, 18)))
        head.addWidget(icon)
        self.title = QLabel("%s 有新版本" % APP_TITLE)
        self.title.setObjectName("UpdTitle")
        head.addWidget(self.title)
        head.addStretch(1)
        lay.addLayout(head)

        self.body = QLabel("正在检查更新")
        self.body.setObjectName("UpdSub")
        self.body.setWordWrap(True)
        lay.addWidget(self.body)

        self.bar = QProgressBar()
        self.bar.setFixedHeight(5)
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.hide()
        lay.addWidget(self.bar)

    def set_text(self, title, body):
        self.title.setText(title)
        self.body.setText(body)

    def set_progress(self, got, total):
        self.bar.show()
        if self.isVisible():
            self._hide_timer.start(20000)
        if total:
            self.bar.setRange(0, 100)
            self.bar.setValue(max(0, min(100, int(got * 100 / total))))
            self.body.setText("后台更新中  %d%%   %s" % (int(got * 100 / total), _mb(total)))
        else:
            self.bar.setRange(0, 0)
            self.body.setText("后台更新中  %s" % _mb(got))

    def set_done(self, text):
        self.bar.hide()
        self.body.setText(text)
        self._hide_timer.start(2600)

    def pop(self):
        self.adjustSize()
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 18, scr.bottom() - self.height() - 18)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(220)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
        anim.start()
        self._anim = anim
        self._hide_timer.start(9000)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(e)


def _mb(n):
    n = float(n or 0)
    if n >= 1024 * 1024:
        return "%.1f MB" % (n / 1048576.0)
    if n >= 1024:
        return "%.0f KB" % (n / 1024.0)
    return "%.0f B" % n
