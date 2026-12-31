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
QScrollBar::handle:vertical { background: rgba(255,255,255,32); border-radius: 3px;
    min-height: 36px; margin: 3px; }
QScrollBar::handle:vertical:hover { background: rgba(255,255,255,70); }
QScrollBar::handle:vertical:pressed { background: rgba(255,255,255,96); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; border: none; background: none; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 0; border: none; }
QScrollBar::handle:horizontal { background: rgba(255,255,255,32); border-radius: 3px;
    min-width: 36px; margin: 3px; }
QScrollBar::handle:horizontal:hover { background: rgba(255,255,255,70); }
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
    ("hotkey_ocr", "屏幕识图（框选后识别文字）"),
    ("hotkey_trans", "屏幕翻译（识别并翻译选区）"),
    ("hotkey_record", "录屏（开始或停止全屏录制）"),
    ("hotkey_pin", "贴图（剪贴板图片贴到屏幕）"),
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
        rup = QHBoxLayout()
        rup.addStretch(1)
        self.btn_check_update = QPushButton("检查更新")
        self.btn_check_update.clicked.connect(self.checkUpdate.emit)
        rup.addWidget(self.btn_check_update)
        f_upd.addRow(QLabel(""), rup)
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
