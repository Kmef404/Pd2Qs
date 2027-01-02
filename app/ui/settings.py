from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QGridLayout,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..autostart import apply_state, is_enabled
from ..config import APP_VERSION, CFG, DEFAULTS

STYLE_TMPL = """
QLabel { color: #dededf; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QWidget#SetInner { background: transparent; }
QGroupBox { color: #dededf; border: 1px solid #34343c; border-radius: 8px;
    margin-top: 14px; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #9ec1ff; }
QLineEdit, QKeySequenceEdit, QComboBox, QSpinBox {
    background: #26262d; color: #e8e8ef; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 4px 6px; min-height: 22px;
    font-family: "Microsoft YaHei UI"; font-size: 13px;
}
QLineEdit:focus, QKeySequenceEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #3f7bff; }
QComboBox { padding-right: 26px; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right;
    width: 26px; border: none; background: transparent; }
QComboBox::down-arrow { image: url("@ARROW@"); width: 12px; height: 7px; }
QComboBox QAbstractItemView { background: #26262d; color: #e8e8ef; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 4px; outline: none;
    selection-background-color: #2d6cff; selection-color: #ffffff; }
QComboBox QAbstractItemView::item { min-height: 24px; padding: 2px 8px; border-radius: 4px; }
QCheckBox { color: #dededf; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton { background: #2b2b33; color: #e6e6ec; border: 1px solid #3a3a44;
    border-radius: 6px; padding: 5px 14px; font-family: "Microsoft YaHei UI"; font-size: 13px; }
QPushButton:hover { background: #35353f; }
QPushButton#Primary { background: #2d6cff; border-color: #2d6cff; color: white; }
QPushButton#Primary:hover { background: #3f7bff; }
QPushButton#Ghost { background: transparent; border: 1px solid #33333c; color: #8f8f9a;
    padding: 3px 10px; font-size: 12px; }
QPushButton#Ghost:hover { background: #26262d; color: #dcdce4; border-color: #45454f; }
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; border: none; }
QScrollBar::handle:vertical { background: rgba(226,226,236,140); border-radius: 4px;
    min-height: 36px; margin: 3px; }
QScrollBar::handle:vertical:hover { background: rgba(240,240,248,200); }
QScrollBar::handle:vertical:pressed { background: rgba(255,255,255,240); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; background: none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; border: none; }
QScrollBar::handle:horizontal { background: rgba(226,226,236,140); border-radius: 4px;
    min-width: 36px; margin: 3px; }
QScrollBar::handle:horizontal:hover { background: rgba(240,240,248,200); }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; border: none; background: none; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
QFrame#AutoBar { background: #1b1b21; border: 1px solid #2a2a33; border-radius: 8px; }
QLabel#AutoTitle { color: #ececf2; font-size: 13px; font-weight: 600; }
QLabel#AutoDesc { color: #7f7f8b; font-size: 11px; }
QLabel#AutoState { color: #8f8f9a; font-size: 11px; }
"""

KEY_ACTIONS = [
    ("hotkey_shot", "截图（框选截取屏幕）"),
    ("hotkey_longshot", "长截图（滚动拼接成长图）"),
    ("hotkey_ocr", "识别文字（框选后像网页那样选字复制）"),
    ("hotkey_trans", "屏幕翻译（框选后识别并把译文贴成贴图）"),
    ("hotkey_record", "录屏（开始或停止全屏录制）"),
    ("hotkey_gif", "GIF 框选录制（框选一块录成动图）"),
    ("hotkey_pin", "贴图（从图片库挑一张贴到屏幕）"),
    ("hotkey_clear_pin", "清空贴图（关掉屏幕上所有贴图）"),
]


class Switch(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        on = self.isChecked()
        r = QRectF(0.5, 2.0, 45.0, 22.0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2d6cff") if on else QColor("#3d3d47"))
        p.drawRoundedRect(r, 11.0, 11.0)
        d = 18.0
        x = r.right() - d - 2.0 if on else r.left() + 2.0
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QRectF(x, r.top() + 2.0, d, d))
        p.end()


def _arrow_png():
    from ..config import data_dir

    p = data_dir() / "arrow_down.png"
    if not p.exists():
        pm = QPixmap(12, 7)
        pm.fill(Qt.transparent)
        pnt = QPainter(pm)
        pnt.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor("#a8a8b4"))
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        pnt.setPen(pen)
        pnt.drawLine(QPointF(2.2, 2.2), QPointF(6.0, 6.0))
        pnt.drawLine(QPointF(6.0, 6.0), QPointF(9.8, 2.2))
        pnt.end()
        try:
            pm.save(str(p))
        except Exception:
            return ""
    return str(p).replace("\\", "/")


class NoWheelComboBox(QComboBox):
    def wheelEvent(self, e):
        e.ignore()


class NoWheelSpinBox(QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)

    def wheelEvent(self, e):
        e.ignore()


class SettingsPanel(QWidget):
    saved = Signal()
    closeModeChanged = Signal()
    checkUpdate = Signal()
    ballToggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet(STYLE_TMPL.replace("@ARROW@", _arrow_png()))
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(8)

        self.scroll = scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("SetInner")
        inner.setMaximumWidth(900)
        root = QVBoxLayout(inner)
        root.setContentsMargins(6, 2, 10, 6)
        root.setSpacing(10)

        bar = QFrame()
        bar.setObjectName("AutoBar")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(14, 9, 12, 9)
        hb.setSpacing(12)
        self.autostart = Switch()
        self.autostart.setToolTip("开机后只在托盘里运行")
        hb.addWidget(self.autostart, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(1)
        at = QLabel("开机自启")
        at.setObjectName("AutoTitle")
        self.auto_desc = QLabel("")
        self.auto_desc.setObjectName("AutoDesc")
        col.addWidget(at)
        col.addWidget(self.auto_desc)
        hb.addLayout(col, 1)
        self.b_auto = QPushButton("应用")
        self.b_auto.setObjectName("Ghost")
        self.b_auto.setCursor(Qt.PointingHandCursor)
        self.b_auto.setFixedWidth(72)
        self.b_auto.clicked.connect(self._apply_autostart)
        hb.addWidget(self.b_auto)
        root.addWidget(bar)
        self.autostart.toggled.connect(self._sync_auto_ui)
        self.refresh_autostart()

        bar2 = QFrame()
        bar2.setObjectName("AutoBar")
        hb2 = QHBoxLayout(bar2)
        hb2.setContentsMargins(14, 9, 12, 9)
        hb2.setSpacing(12)
        self.ball = Switch()
        self.ball.setToolTip("常驻屏幕的快捷球，拖到边缘会吸附成发光线")
        hb2.addWidget(self.ball, 0, Qt.AlignVCenter)
        col2 = QVBoxLayout()
        col2.setSpacing(1)
        bt = QLabel("悬浮球")
        bt.setObjectName("AutoTitle")
        self.ball_desc = QLabel("")
        self.ball_desc.setObjectName("AutoDesc")
        col2.addWidget(bt)
        col2.addWidget(self.ball_desc)
        hb2.addLayout(col2, 1)
        root.addWidget(bar2)
        self.ball.setChecked(bool(CFG.get("ball_enabled", True)))
        self._sync_ball_ui()
        self.ball.toggled.connect(self._sync_ball_ui)
        self.ball.toggled.connect(self._on_ball_toggled)

        g_top = QGroupBox("贴上边时显示")
        gv = QVBoxLayout(g_top)
        gv.setContentsMargins(14, 12, 14, 10)
        gv.setSpacing(7)
        rowt = QHBoxLayout()
        rowt.setSpacing(14)
        lt = QLabel("球吸附到屏幕上边时")
        lt.setFixedWidth(210)
        self.top_style = NoWheelComboBox()
        self.top_style.setFixedWidth(260)
        self.top_style.addItem("只有荧光线", "strip")
        self.top_style.addItem("只有悬挂线", "hang")
        self.top_style.addItem("荧光线加悬挂线", "both")
        self._set_combo_data(self.top_style, CFG.get("ball_top_style", "both"))
        self.top_style.setToolTip("球吸附到屏幕上边时用哪种样子，改完立即生效")
        rowt.addWidget(lt, 0, Qt.AlignVCenter)
        rowt.addWidget(self.top_style, 0, Qt.AlignVCenter)
        rowt.addStretch(1)
        gv.addLayout(rowt)
        top_hint = QLabel(
            "只有荧光线：和左右两边一样，鼠标靠过去球从线里滑下来；"
            "只有悬挂线：球一直挂在屏幕上方的一根彩线上，缓慢摆来摆去，不自动收起；"
            "荧光线加悬挂线：线缩在边上，靠过去球被彩线吊着滑下来"
        )
        top_hint.setWordWrap(True)
        top_hint.setStyleSheet("color:#6f6f7a;font-size:11px;")
        gv.addWidget(top_hint)
        root.addWidget(g_top)
        self.top_style.currentIndexChanged.connect(self._on_top_style)

        g_hot = QGroupBox("快捷键")
        hv = QVBoxLayout(g_hot)
        hv.setContentsMargins(14, 12, 14, 10)
        hv.setSpacing(8)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(7)
        grid.setColumnStretch(2, 1)
        self.keys = {}
        for r, (key, label) in enumerate(KEY_ACTIONS):
            lb = QLabel(label)
            lb.setFixedWidth(210)
            ed = QKeySequenceEdit(QKeySequence(CFG.get(key) or ""))
            ed.setMaximumSequenceLength(1)
            ed.setFixedWidth(220)
            ed.setToolTip("点进来后按下想用的组合键，按退格可清空")
            self.keys[key] = ed
            grid.addWidget(lb, r, 0, Qt.AlignVCenter)
            grid.addWidget(ed, r, 1, Qt.AlignVCenter)
        hv.addLayout(grid)
        hint = QLabel("每个功能的组合键都可以改，清空表示不启用")
        hint.setStyleSheet("color:#6f6f7a;font-size:11px;")
        hv.addWidget(hint)
        hrow = QHBoxLayout()
        hrow.addStretch(1)
        rb_hot = QPushButton("恢复默认")
        rb_hot.setObjectName("Ghost")
        rb_hot.setCursor(Qt.PointingHandCursor)
        rb_hot.clicked.connect(self._reset_hot)
        hrow.addWidget(rb_hot)
        hv.addLayout(hrow)
        root.addWidget(g_hot)

        g_shot = QGroupBox("截图")
        f_shot = QFormLayout(g_shot)
        f_shot.setLabelAlignment(Qt.AlignRight)
        self.save_dir = QLineEdit(CFG.get("save_dir") or "")
        row = QHBoxLayout()
        row.addWidget(self.save_dir, 1)
        b = QPushButton("浏览")
        b.clicked.connect(self._browse_save)
        row.addWidget(b)
        f_shot.addRow(QLabel("保存目录"), row)
        self.fmt = NoWheelComboBox()
        self.fmt.addItems(["png", "jpg", "bmp"])
        self.fmt.setCurrentText((CFG.get("save_format") or "png").lower())
        f_shot.addRow(QLabel("图片格式"), self.fmt)
        self.win_detect = QCheckBox("自动识别窗口与控件")
        self.win_detect.setChecked(bool(CFG.get("auto_window_detect", True)))
        f_shot.addRow(QLabel(""), self.win_detect)
        self.mag = QCheckBox("显示放大镜")
        self.mag.setChecked(bool(CFG.get("magnifier", True)))
        f_shot.addRow(QLabel(""), self.mag)
        self.mag_zoom = NoWheelSpinBox()
        self.mag_zoom.setRange(3, 20)
        self.mag_zoom.setValue(int(CFG.get("magnifier_zoom", 8)))
        f_shot.addRow(QLabel("放大倍数"), self.mag_zoom)
        self.keep = NoWheelSpinBox()
        self.keep.setRange(10, 2000)
        self.keep.setValue(int(CFG.get("keep_history", 100) or 100))
        f_shot.addRow(QLabel("自动清理保留数"), self.keep)
        self.watermark = QLineEdit(CFG.get("watermark") or "")
        self.watermark.setPlaceholderText("留空则截图时不自动加水印")
        f_shot.addRow(QLabel("水印文字"), self.watermark)
        one = QCheckBox("保存后同时复制到剪贴板")
        one.setChecked(bool(CFG.get("copy_after_save", True)))
        f_shot.addRow(QLabel(""), one)
        self.copy_after_save = one
        rb_shot = self._reset_row(f_shot)
        rb_shot.clicked.connect(self._reset_shot)
        root.addWidget(g_shot)

        g_rec = QGroupBox("录屏")
        f_rec = QFormLayout(g_rec)
        f_rec.setLabelAlignment(Qt.AlignRight)
        self.rec_dir = QLineEdit(CFG.get("record_dir") or "")
        row2 = QHBoxLayout()
        row2.addWidget(self.rec_dir, 1)
        b2 = QPushButton("浏览")
        b2.clicked.connect(self._browse_rec)
        row2.addWidget(b2)
        f_rec.addRow(QLabel("保存目录"), row2)
        self.ffmpeg = QLineEdit(CFG.get("ffmpeg_path") or "")
        self.ffmpeg.setPlaceholderText("留空自动查找同目录与常见路径")
        row3 = QHBoxLayout()
        row3.addWidget(self.ffmpeg, 1)
        b3 = QPushButton("浏览")
        b3.clicked.connect(self._browse_ffmpeg)
        row3.addWidget(b3)
        f_rec.addRow(QLabel("ffmpeg 路径"), row3)
        self.quality = NoWheelComboBox()
        self.quality.addItem("无损（体积最大）", "lossless")
        self.quality.addItem("高（视觉无损，推荐）", "high")
        self.quality.addItem("标准", "normal")
        self._set_combo_data(self.quality, CFG.get("record_quality") or "high")
        f_rec.addRow(QLabel("画质"), self.quality)
        self.fps = NoWheelSpinBox()
        self.fps.setRange(10, 120)
        self.fps.setValue(int(CFG.get("record_fps", 30)))
        f_rec.addRow(QLabel("帧率"), self.fps)
        rb_rec = self._reset_row(f_rec)
        rb_rec.clicked.connect(self._reset_rec)
        root.addWidget(g_rec)

        g_delay = QGroupBox("延时")
        f_delay = QFormLayout(g_delay)
        f_delay.setLabelAlignment(Qt.AlignRight)
        self.d_shot = NoWheelSpinBox()
        self.d_shot.setRange(0, 30)
        self.d_shot.setSuffix(" 秒")
        self.d_shot.setValue(int(CFG.get("delay_shot", 0) or 0))
        f_delay.addRow(QLabel("截图延时"), self.d_shot)
        self.d_rec = NoWheelSpinBox()
        self.d_rec.setRange(0, 30)
        self.d_rec.setSuffix(" 秒")
        self.d_rec.setValue(int(CFG.get("delay_record", 0) or 0))
        f_delay.addRow(QLabel("录屏延时（框选与全屏共用）"), self.d_rec)
        self.d_gif = NoWheelSpinBox()
        self.d_gif.setRange(0, 30)
        self.d_gif.setSuffix(" 秒")
        self.d_gif.setValue(int(CFG.get("delay_gif", 0) or 0))
        f_delay.addRow(QLabel("GIF 延时"), self.d_gif)
        d_tip = QLabel("填 0 就是不延时；填了延时的话，开始前屏幕正中会显示倒计时")
        d_tip.setStyleSheet("color:#6f6f7a;font-size:11px;")
        f_delay.addRow(QLabel(""), d_tip)
        rb_delay = self._reset_row(f_delay)
        rb_delay.clicked.connect(self._reset_delay)
        root.addWidget(g_delay)

        g_gif = QGroupBox("GIF")
        f_gif = QFormLayout(g_gif)
        f_gif.setLabelAlignment(Qt.AlignRight)
        self.gif_fps = NoWheelSpinBox()
        self.gif_fps.setRange(4, 30)
        self.gif_fps.setValue(int(CFG.get("gif_fps", 12) or 12))
        f_gif.addRow(QLabel("帧率"), self.gif_fps)
        self.gif_width = NoWheelSpinBox()
        self.gif_width.setRange(160, 1920)
        self.gif_width.setSingleStep(40)
        self.gif_width.setSuffix(" 像素")
        self.gif_width.setValue(int(CFG.get("gif_width", 800) or 800))
        f_gif.addRow(QLabel("宽度"), self.gif_width)
        g_tip = QLabel("录 GIF 时框多大都能录，输出按这里的宽度等比缩小，宽度越小文件越小")
        g_tip.setStyleSheet("color:#6f6f7a;font-size:11px;")
        f_gif.addRow(QLabel(""), g_tip)
        rb_gif = self._reset_row(f_gif)
        rb_gif.clicked.connect(self._reset_gif)
        root.addWidget(g_gif)

        g_win = QGroupBox("窗口")
        f_win = QFormLayout(g_win)
        f_win.setLabelAlignment(Qt.AlignRight)
        self.close_mode = NoWheelComboBox()
        self.close_mode.addItem("最小化到托盘（快捷键继续可用）", True)
        self.close_mode.addItem("关闭并退出软件", False)
        self._set_combo_data(self.close_mode, CFG.get("close_to_tray", True))
        f_win.addRow(QLabel("点击关闭按钮时"), self.close_mode)
        rb_win = self._reset_row(f_win)
        rb_win.clicked.connect(self._reset_win)
        root.addWidget(g_win)

        g_upd = QGroupBox("在线更新")
        f_upd = QFormLayout(g_upd)
        f_upd.setLabelAlignment(Qt.AlignRight)
        self.auto_update = QCheckBox("启动时自动检查 GitHub 上的新版本")
        self.auto_update.setChecked(bool(CFG.get("auto_update", True)))
        f_upd.addRow(QLabel(""), self.auto_update)
        self.ver_label = QLabel("当前版本 %s" % APP_VERSION)
        self.ver_label.setStyleSheet("color:#9a9aa5;font-size:12px;")
        f_upd.addRow(QLabel("版本"), self.ver_label)
        rb_upd = self._reset_row(f_upd)
        rb_upd.clicked.connect(self._reset_upd)
        root.addWidget(g_upd)

        root.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)

        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 8, 0, 0)
        self.tip = QLabel("")
        self.tip.setStyleSheet("color:#6f6f7a;font-size:12px;")
        bottom.addWidget(self.tip)
        bottom.addStretch(1)
        allr = QPushButton("全部恢复默认")
        allr.setObjectName("Ghost")
        allr.clicked.connect(self._reset_all)
        bottom.addWidget(allr)
        ok = QPushButton("保存设置")
        ok.setObjectName("Primary")
        ok.clicked.connect(self._save)
        bottom.addWidget(ok)
        outer.addLayout(bottom)
        self.setMinimumWidth(600)

    def refresh_autostart(self):
        real = is_enabled()
        self.autostart.blockSignals(True)
        self.autostart.setChecked(real)
        self.autostart.blockSignals(False)
        self._sync_auto_ui()

    def _sync_auto_ui(self, *_):
        on = self.autostart.isChecked()
        self.auto_desc.setText(
            "开机后只隐藏运行在托盘，不弹主界面" if on else "开机时不自动启动"
        )
        dirty = bool(on) != bool(is_enabled())
        want = "Primary" if dirty else "Ghost"
        if self.b_auto.objectName() != want:
            self.b_auto.setObjectName(want)
            self.b_auto.style().unpolish(self.b_auto)
            self.b_auto.style().polish(self.b_auto)
            self.b_auto.update()
        if hasattr(self, "tip"):
            self.tip.setText("开机自启有改动，点右侧「应用」立即生效" if dirty else "")

    def _sync_ball_ui(self, *_):
        on = self.ball.isChecked()
        self.ball_desc.setText(
            "屏幕上会显示悬浮球，按住可拖动，靠近边缘自动吸附" if on else "悬浮球已收起"
        )
        if hasattr(self, "top_style"):
            self.top_style.setEnabled(on)

    def _on_ball_toggled(self, on):
        CFG["ball_enabled"] = bool(on)
        self.ballToggled.emit(bool(on))

    def _on_top_style(self, *_):
        CFG["ball_top_style"] = self.top_style.currentData() or "both"
        self.top_style.setEnabled(self.ball.isChecked())
        self.ballToggled.emit(bool(self.ball.isChecked()))

    def _apply_autostart(self):
        want = self.autostart.isChecked()
        ok = apply_state(want)
        self.refresh_autostart()
        if ok:
            self.tip.setText(
                "开机自启已%s，立即生效，关机再开机也是这个状态" % ("开启" if want else "关闭")
            )
        else:
            self.tip.setText("开机自启没写入成功，可能被系统安全策略拦住了")

    def _reset_row(self, layout):
        row = QHBoxLayout()
        row.addStretch(1)
        b = QPushButton("恢复默认")
        b.setObjectName("Ghost")
        b.setCursor(Qt.PointingHandCursor)
        row.addWidget(b)
        layout.addRow(QLabel(""), row)
        return b

    def _set_combo_data(self, combo, value):
        for i in range(combo.count()):
            if combo.itemData(i) == value:
                combo.setCurrentIndex(i)
                return

    def _hint(self, name):
        self.tip.setText("%s已恢复默认值，点保存设置后生效" % name)

    def _reset_hot(self):
        for key, ed in self.keys.items():
            ed.setKeySequence(QKeySequence(DEFAULTS[key]))
        self._hint("快捷键")

    def _reset_shot(self):
        self.save_dir.setText(DEFAULTS["save_dir"])
        self.fmt.setCurrentText(DEFAULTS["save_format"])
        self.win_detect.setChecked(bool(DEFAULTS["auto_window_detect"]))
        self.mag.setChecked(bool(DEFAULTS["magnifier"]))
        self.mag_zoom.setValue(int(DEFAULTS["magnifier_zoom"]))
        self.keep.setValue(int(DEFAULTS["keep_history"]))
        self.watermark.setText(DEFAULTS["watermark"])
        self.copy_after_save.setChecked(bool(DEFAULTS["copy_after_save"]))
        self._hint("截图")

    def _reset_rec(self):
        self.rec_dir.setText(DEFAULTS["record_dir"])
        self.ffmpeg.setText(DEFAULTS["ffmpeg_path"])
        self._set_combo_data(self.quality, DEFAULTS["record_quality"])
        self.fps.setValue(int(DEFAULTS["record_fps"]))
        self._hint("录屏")

    def _reset_delay(self):
        self.d_shot.setValue(int(DEFAULTS["delay_shot"]))
        self.d_rec.setValue(int(DEFAULTS["delay_record"]))
        self.d_gif.setValue(int(DEFAULTS["delay_gif"]))
        self._hint("延时")

    def _reset_gif(self):
        self.gif_fps.setValue(int(DEFAULTS["gif_fps"]))
        self.gif_width.setValue(int(DEFAULTS["gif_width"]))
        self._hint("GIF")

    def _reset_win(self):
        self._set_combo_data(self.close_mode, DEFAULTS["close_to_tray"])
        self._hint("窗口")

    def _reset_upd(self):
        self.auto_update.setChecked(bool(DEFAULTS["auto_update"]))
        self._hint("在线更新")

    def _reset_all(self):
        self._reset_hot()
        self._reset_shot()
        self._reset_rec()
        self._reset_delay()
        self._reset_gif()
        self._reset_win()
        self._reset_upd()
        self.tip.setText("全部设置已恢复默认值，点保存设置后生效")

    def _browse_save(self):
        d = QFileDialog.getExistingDirectory(self, "选择保存目录", self.save_dir.text())
        if d:
            self.save_dir.setText(d)

    def _browse_rec(self):
        d = QFileDialog.getExistingDirectory(self, "选择录屏目录", self.rec_dir.text())
        if d:
            self.rec_dir.setText(d)

    def _browse_ffmpeg(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择 ffmpeg", "", "ffmpeg (ffmpeg.exe);;所有文件 (*)")
        if f:
            self.ffmpeg.setText(f)

    def _save(self):
        data = {
            "save_dir": self.save_dir.text().strip(),
            "save_format": self.fmt.currentText(),
            "auto_window_detect": self.win_detect.isChecked(),
            "magnifier": self.mag.isChecked(),
            "magnifier_zoom": self.mag_zoom.value(),
            "keep_history": self.keep.value(),
            "watermark": self.watermark.text(),
            "copy_after_save": self.copy_after_save.isChecked(),
            "record_dir": self.rec_dir.text().strip(),
            "ffmpeg_path": self.ffmpeg.text().strip(),
            "record_quality": self.quality.currentData(),
            "record_fps": self.fps.value(),
            "delay_shot": self.d_shot.value(),
            "delay_record": self.d_rec.value(),
            "delay_gif": self.d_gif.value(),
            "gif_fps": self.gif_fps.value(),
            "gif_width": self.gif_width.value(),
            "ball_enabled": self.ball.isChecked(),
            "ball_top_style": self.top_style.currentData() or "both",
            "close_to_tray": bool(self.close_mode.currentData()),
            "auto_update": self.auto_update.isChecked(),
        }
        seen = {}
        labels = dict(KEY_ACTIONS)
        for key, ed in self.keys.items():
            seq = ed.keySequence().toString()
            if not seq:
                data[key] = ""
                continue
            if seq in seen:
                self.tip.setText(
                    "「%s」和「%s」的键重复了，换一个再保存"
                    % (labels.get(seen[seq], seen[seq]), labels.get(key, key))
                )
                return
            seen[seq] = key
            data[key] = seq
        CFG.update(data)
        self.tip.setText("设置已保存")
        self.closeModeChanged.emit()
        self.saved.emit()
