import ctypes
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _dpi():
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


_dpi()

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
os.environ.setdefault("OMP_NUM_THREADS", "4")

from PySide6.QtCore import QObject, QPoint, QRect, QThread, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QGuiApplication, QImage
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from app import update as upd
from app.collage.window import CollageWindow
from app.config import APP_NAME, APP_TITLE, CFG
from app.hotkey import HotkeyManager, format_sequence
from app.overlay.countdown import Countdown
from app.overlay.shotwindow import ShotOverlay
from app.pin.pinwindow import PinWindow
from app.record.bar import RecordBar
from app.record.frame import RegionFrame
from app.record.gifjob import GifJob
from app.record.recorder import FfmpegRecorder, default_ffmpeg, default_record_dir
from app.ui.appicon import make_app_icon
from app.ui.ball import FloatingBall
from app.ui.mainwindow import MainWindow
from app.ui.updateui import CheckDialog, UpdateDialog, UpdateToast

APP_KEY = "Pd2QShot.SingleInstance.v1"


class CheckThread(QThread):
    done = Signal(object)
    fail = Signal(str)

    def run(self):
        try:
            self.done.emit(upd.check())
        except Exception as e:
            self.fail.emit(str(e))


class DownloadThread(QThread):
    progress = Signal(int, int)
    done = Signal(str)
    fail = Signal(str)

    def __init__(self, asset, parent=None):
        super().__init__(parent)
        self.asset = asset
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        try:
            tmp = upd.update_dir()
            path = upd.download(
                self.asset, tmp, lambda g, t: self.progress.emit(g, t), lambda: self._stop
            )
            self.done.emit(str(path))
        except Exception as e:
            self.fail.emit(str(e))


class MainApp(QObject):
    def __init__(self, app, tray_only=False):
        super().__init__()
        self.app = app
        self.tray_only = bool(tray_only)
        self.overlay = None
        self.pins = []
        self.collage = None
        self.recorder = FfmpegRecorder(self)
        self.recorder.stopped.connect(self._on_record_stopped)
        self.recbar = RecordBar()
        self.recframe = RegionFrame()
        self.recbar.pauseToggled.connect(self.toggle_pause)
        self.recbar.stopClicked.connect(self.stop_recording)
        self.recbar.hideClicked.connect(self.recbar.hide)
        self.rec_timer = QTimer(self)
        self.rec_timer.timeout.connect(self._tick_record)
        self.record_anchor = None
        self._pending = ""
        self.gif_mode = False
        self.gif_job = None
        self.countdown = None
        self.ball = None
        self._ball_hidden = False

        self.window = MainWindow()
        self.window.setWindowIcon(make_app_icon())
        self.window.actionRequested.connect(self.on_action)
        self.window.settingsSaved.connect(self._on_settings_saved)
        self.window.quitRequested.connect(self.quit)
        self.window.updateCheckRequested.connect(lambda: self.check_update(True))
        self.window.settings_panel.ballToggled.connect(self._apply_ball)
        self.tray = QSystemTrayIcon(make_app_icon(), self)
        self.tray.setToolTip(APP_TITLE)
        self.menu = self._build_menu()
        self.menu.aboutToShow.connect(self._sync_menu)
        self.menu.ensurePolished()
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_tray)
        self.tray.show()

        self.hotkeys = HotkeyManager(self)
        self.hotkeys.triggered.connect(self._on_hotkey)
        self.hotkeys.failed.connect(self._on_hotkey_failed)
        self.register_hotkeys()
        self._apply_ball(bool(CFG.get("ball_enabled", True)))

        self.update_info = None
        self.update_dialog = None
        self.check_dialog = None
        self.update_toast = None
        self.update_check_thread = None
        self.update_download_thread = None
        self.update_manual = False

        if not self.tray_only:
            self.window.show_and_raise()
        self._check_last_update()
        QTimer.singleShot(1200 if not self.tray_only else 4000, self.auto_check_update)

    def _check_last_update(self):
        try:
            upd.cleanup_old()
        except Exception:
            pass
        try:
            upd.cleanup_mei()
        except Exception:
            pass
        try:
            text = upd.read_result()
        except Exception:
            text = ""
        if not text:
            return
        if text.startswith("FAIL"):
            self.status("上次自动更新没有成功替换，请重新点一次更新", 8000)
        else:
            self.status("已更新到 v%s" % upd.APP_VERSION, 5000)

    def _busy(self, t):
        if t is None:
            return False
        try:
            return bool(t.isRunning())
        except RuntimeError:
            return False

    def auto_check_update(self):
        if not CFG.get("auto_update", True):
            return
        if self._busy(self.update_check_thread):
            return
        self.check_update(False)

    def check_update(self, manual=False):
        if self._busy(self.update_check_thread):
            if manual:
                self.status("正在检查更新…", 3000)
            return
        self.update_manual = bool(manual)
        if manual:
            self._open_check_dialog()
        t = CheckThread(self)
        t.done.connect(self._on_update_checked)
        t.fail.connect(self._on_update_failed)
        t.finished.connect(t.deleteLater)
        t.finished.connect(self._drop_check_thread)
        self.update_check_thread = t
        t.start()
        if manual:
            self.status("正在检查更新…", 3000)

    def _open_check_dialog(self):
        if self.check_dialog is not None:
            self.check_dialog.close()
        dlg = CheckDialog(upd.APP_VERSION)
        dlg.dismissed.connect(self._on_check_dialog_closed)
        self.check_dialog = dlg
        host = self.window if self.window.isVisible() else None
        dlg.show_center(host)
        self.window.set_check_busy(True)

    def _on_check_dialog_closed(self):
        self.check_dialog = None
        self.window.set_check_busy(False)

    def _close_check_dialog(self):
        if self.check_dialog is not None:
            dlg = self.check_dialog
            self.check_dialog = None
            dlg.hide()
            dlg.deleteLater()
        self.window.set_check_busy(False)

    def _drop_check_thread(self):
        self.update_check_thread = None

    def _on_update_failed(self, msg):
        if self.check_dialog is not None:
            self.check_dialog.set_state("检查更新失败", msg, "知道了")
        if self.update_manual:
            self.status(msg, 6000)
            self.update_manual = False

    def _on_update_checked(self, info):
        self.update_info = info or {}
        manual = self.update_manual
        self.update_manual = False
        kind = (info or {}).get("kind")
        if kind not in ("release", "source"):
            if manual:
                ver = (info or {}).get("version") or upd.APP_VERSION
                if self.check_dialog is not None:
                    self.check_dialog.set_state(
                        "已是最新版本",
                        "当前版本 v%s，和 GitHub 仓库保持一致。" % ver,
                        "知道了",
                    )
                self.status("已是最新版本 %s" % upd.APP_VERSION, 4000)
            return
        self._close_check_dialog()
        quiet = self.tray_only or not self.window.isVisible()
        if quiet:
            self._silent_update(info)
        else:
            self._show_update(info)

    def _show_update(self, info):
        if self.update_dialog is not None:
            self.update_dialog.close()
        dlg = UpdateDialog(info)
        dlg.startRequested.connect(lambda: self._begin_update(info, False))
        dlg.backgroundRequested.connect(lambda: self._background_update(info))
        dlg.destroyed.connect(lambda _=None: setattr(self, "update_dialog", None))
        self.update_dialog = dlg
        dlg.show_center(self.window)

    def _background_update(self, info):
        dlg = self.update_dialog
        self.update_dialog = None
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()
        self.tray.showMessage(
            APP_TITLE, "已转到后台更新，更新完会自动重新打开", make_app_icon(), 4000
        )
        self.window.hide()
        QTimer.singleShot(150, lambda: self._silent_update(info))

    def _silent_update(self, info):
        if self.update_toast is not None:
            self.update_toast.close()
        toast = UpdateToast()
        toast.clicked.connect(lambda: self._open_project(info))
        self.update_toast = toast
        if not info.get("asset"):
            toast.set_text(
                "%s 有新版本" % APP_TITLE,
                "仓库有更新，点这里打开仓库查看",
            )
            toast.pop()
            return
        toast.set_text("%s 有新版本" % APP_TITLE, "正在准备下载更新包")
        toast.pop()
        QTimer.singleShot(120, lambda: self._begin_update(info, True))

    def _open_project(self, info):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl((info or {}).get("url") or upd.PROJECT_URL))

    def _begin_update(self, info, quiet):
        asset = info.get("asset")
        if not asset:
            return
        if quiet:
            if self.update_toast is not None:
                self.update_toast.set_progress(0, 0)
        else:
            if self.update_dialog is not None:
                self.update_dialog.begin_download()
        if not upd.can_self_update():
            text = "源码运行模式不会自动替换 exe，请重新打包后再更新"
            if quiet:
                if self.update_toast is not None:
                    self.update_toast.set_done(text)
            else:
                if self.update_dialog is not None:
                    self.update_dialog.fail(text)
            return
        if self._busy(self.update_download_thread):
            return
        t = DownloadThread(asset, self)
        t.progress.connect(lambda g, tt: self._on_update_progress(g, tt))
        t.done.connect(lambda p: self._on_update_downloaded(p, quiet))
        t.fail.connect(lambda m: self._on_update_download_failed(m, quiet))
        t.finished.connect(t.deleteLater)
        t.finished.connect(self._drop_download_thread)
        self.update_download_thread = t
        t.start()

    def _drop_download_thread(self):
        self.update_download_thread = None

    def _on_update_progress(self, got, total):
        if self.update_dialog is not None and self.update_dialog.isVisible():
            self.update_dialog.set_progress(got, total)
        elif self.update_toast is not None:
            self.update_toast.set_progress(got, total)

    def _on_update_download_failed(self, msg, quiet):
        if quiet:
            if self.update_toast is not None:
                self.update_toast.set_done("更新失败：%s" % msg)
        else:
            if self.update_dialog is not None:
                self.update_dialog.fail(msg)

    def _on_update_downloaded(self, path, quiet):
        try:
            exe = upd.prepare_exe(path)
        except Exception as e:
            self._on_update_download_failed(str(e), quiet)
            return
        if quiet:
            if self.update_toast is not None:
                self.update_toast.set_done("更新完成，正在重启")
        else:
            if self.update_dialog is not None:
                self.update_dialog.finish()
        QTimer.singleShot(1300, lambda: self._apply_update(exe, quiet))

    def _apply_update(self, exe, to_tray=None):
        if to_tray is None:
            to_tray = self.tray_only
        try:
            upd.launch_updater(exe, tray_restart=bool(to_tray))
        except Exception as e:
            text = "无法启动更新程序：%s" % e
            if self.update_dialog is not None:
                self.update_dialog.fail(text)
            if self.update_toast is not None:
                self.update_toast.set_done(text)
            self.status(text, 6000)
            return
        QTimer.singleShot(400, self.quit)

    def _build_menu(self):
        m = QMenu()
        m.setStyleSheet(
            "QMenu{background:#232328;color:#e8e8ee;border:1px solid rgba(255,255,255,30);"
            "padding:5px;}QMenu::item{padding:6px 26px;border-radius:4px;}"
            "QMenu::item:selected{background:#2d6cff;}"
            "QMenu::separator{height:1px;background:rgba(255,255,255,25);margin:4px 8px;}"
        )
        self.a_window = QAction("主界面", m)
        self.a_window.triggered.connect(self.show_window)
        self.a_shot = QAction("截图", m)
        self.a_shot.triggered.connect(self.take_shot)
        self.a_long = QAction("长截图", m)
        self.a_long.triggered.connect(self.take_longshot)
        self.a_trans = QAction("屏幕翻译", m)
        self.a_trans.triggered.connect(self.take_translate)
        self.a_record_full = QAction("录屏 · 全屏", m)
        self.a_record_full.triggered.connect(self.record_fullscreen)
        self.a_record_region = QAction("录屏 · 框选区域", m)
        self.a_record_region.triggered.connect(self.record_region)
        self.a_gif = QAction("GIF · 框选录制", m)
        self.a_gif.triggered.connect(self.gif_region)
        self.a_stop = QAction("停止录制", m)
        self.a_stop.triggered.connect(self.stop_recording)
        self.a_stop.setEnabled(False)
        self.a_pin = QAction("贴图（从图片库）", m)
        self.a_pin.triggered.connect(self.pin_picker)
        self.a_clear = QAction("清空屏幕上的贴图", m)
        self.a_clear.triggered.connect(self.clear_pins)
        self.a_collage = QAction("拼图", m)
        self.a_collage.triggered.connect(lambda: self.open_collage(None))
        self.a_settings = QAction("设置…", m)
        self.a_settings.triggered.connect(self.open_settings)
        self.a_update = QAction("检查更新", m)
        self.a_update.triggered.connect(lambda: self.check_update(True))
        self.a_quit = QAction("退出", m)
        self.a_quit.triggered.connect(self.quit)
        m.addAction(self.a_window)
        m.addSeparator()
        m.addAction(self.a_shot)
        m.addAction(self.a_long)
        m.addAction(self.a_trans)
        m.addSeparator()
        m.addAction(self.a_record_full)
        m.addAction(self.a_record_region)
        m.addAction(self.a_gif)
        m.addAction(self.a_stop)
        m.addSeparator()
        m.addAction(self.a_pin)
        m.addAction(self.a_clear)
        m.addAction(self.a_collage)
        m.addAction(self.a_update)
        m.addAction(self.a_settings)
        m.addSeparator()
        m.addAction(self.a_quit)
        self._menu_base = {
            a: a.text()
            for a in (
                self.a_window,
                self.a_shot,
                self.a_long,
                self.a_trans,
                self.a_record_full,
                self.a_record_region,
                self.a_gif,
                self.a_stop,
                self.a_pin,
                self.a_clear,
                self.a_collage,
                self.a_settings,
                self.a_quit,
            )
        }
        return m

    def _sync_menu(self):
        for a, key in (
            (self.a_shot, "hotkey_shot"),
            (self.a_long, "hotkey_longshot"),
            (self.a_trans, "hotkey_trans"),
            (self.a_record_full, "hotkey_record"),
            (self.a_gif, "hotkey_gif"),
            (self.a_pin, "hotkey_pin"),
            (self.a_clear, "hotkey_clear_pin"),
        ):
            base = self._menu_base.get(a, a.text().split("\t")[0])
            seq = CFG.get(key)
            if seq:
                a.setText("%s\t%s" % (base, format_sequence(seq)))
            else:
                a.setText(base)

    def status(self, text, ms=4000):
        if self.window is not None and self.window.isVisible():
            self.window.set_status(text, ms)
        else:
            self._pending = text

    def show_window(self):
        from app.logbook import trace

        trace("main window show")
        self.window.show_and_raise()
        if self._pending:
            self.window.set_status(self._pending)
            self._pending = ""

    def register_hotkeys(self):
        mapping = {}
        for key in ("hotkey_shot", "hotkey_longshot", "hotkey_ocr", "hotkey_trans",
                    "hotkey_record", "hotkey_pin", "hotkey_gif", "hotkey_clear_pin"):
            seq = CFG.get(key)
            if seq:
                mapping[key] = seq
        self.hotkeys.start(mapping)
        self._sync_menu()

    def _on_settings_saved(self):
        self.hotkeys.unregister_all()
        self.register_hotkeys()
        self._apply_ball(bool(CFG.get("ball_enabled", True)))

    def _on_hotkey_failed(self, seqs):
        self.status("快捷键被占用：%s，可在设置里换一个组合" % "、".join(seqs), 8000)

    def _on_tray(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_window()

    def _on_hotkey(self, name):
        from app.logbook import trace

        trace("hotkey %s" % name)
        if name == "hotkey_shot":
            self.take_shot()
        elif name == "hotkey_longshot":
            self.take_longshot()
        elif name == "hotkey_ocr":
            self.take_ocr()
        elif name == "hotkey_trans":
            self.take_translate()
        elif name == "hotkey_record":
            if self.recorder.is_running():
                self.stop_recording()
            else:
                self.record_fullscreen()
        elif name == "hotkey_pin":
            self.pin_picker()
        elif name == "hotkey_gif":
            self.gif_region()
        elif name == "hotkey_clear_pin":
            self.clear_pins()

    def on_action(self, key):
        if key == "shot":
            self.take_shot()
        elif key == "longshot":
            self.take_longshot()
        elif key == "ocr":
            self.take_ocr()
        elif key == "translate":
            self.take_translate()
        elif key == "record_full":
            self.record_fullscreen()
        elif key == "record_region":
            self.record_region()
        elif key == "gif":
            self.gif_region()
        elif key == "stop":
            self.stop_recording()
        elif key == "pin":
            self.pin_picker()
        elif key == "clear_pin":
            self.clear_pins()
        elif key == "collage":
            self.open_collage(None)
            QTimer.singleShot(0, self._ball_resume)
        elif key == "settings":
            self.open_main()
            QTimer.singleShot(0, self._ball_resume)
        elif key == "open_main":
            self.open_main()
            QTimer.singleShot(0, self._ball_resume)
        elif key == "close_ball":
            CFG["ball_enabled"] = False
            try:
                CFG.save()
            except Exception:
                pass
            self._apply_ball(False)
            self.status("悬浮球已关闭，可在设置里重新打开", 4000)
        elif key == "quit":
            QTimer.singleShot(0, self.quit)
        elif key in ("pin", "clear_pin", "stop"):
            QTimer.singleShot(0, self._ball_resume)

    def _hide_window(self):
        if self.window is not None and self.window.isVisible():
            self._win_back = True
            self.window.hide()

    def _apply_ball(self, on):
        if on:
            if self.ball is not None:
                try:
                    self.ball.show()
                    self.ball.raise_()
                    self.ball.refresh_top()
                    return
                except RuntimeError:
                    self.ball = None
            b = FloatingBall()
            b.setWindowIcon(make_app_icon())
            b.action.connect(self.on_action)
            self.ball = b
            b.show()
            b.raise_()
            return
        b = self.ball
        self.ball = None
        if b is not None:
            try:
                b.close()
                b.deleteLater()
            except RuntimeError:
                pass
            self.status("悬浮球已关闭", 3000)

    def _delay_of(self, key):
        try:
            return max(0, min(60, int(CFG.get(key, 0) or 0)))
        except Exception:
            return 0

    def _run_later(self, key, fn):
        d = self._delay_of(key)
        if d <= 0:
            QTimer.singleShot(210, fn)
            return
        self._close_countdown()
        cd = Countdown(d, "秒后开始，点一下这里取消")
        cd.done.connect(fn)
        cd.cancelled.connect(lambda: self._on_delay_cancelled())
        self.countdown = cd
        cd.start()

    def _on_delay_cancelled(self):
        self.countdown = None
        self.status("已取消", 2500)
        self._ball_resume()

    def _close_countdown(self):
        cd = self.countdown
        self.countdown = None
        if cd is None:
            return
        try:
            cd.stop()
            cd.deleteLater()
        except RuntimeError:
            pass

    def _ball_suspend(self):
        self._ball_hidden = True
        if self.ball is not None:
            try:
                self.ball.hide()
            except RuntimeError:
                pass

    def _ball_resume(self):
        if self.recorder.is_running() or self.overlay is not None:
            return
        self._ball_hidden = False
        if getattr(self, "_win_back", False):
            self._win_back = False
            QTimer.singleShot(0, self.show_window)
        if not CFG.get("ball_enabled", True) or self.ball is None:
            return
        try:
            self.ball.show()
            self.ball.raise_()
        except RuntimeError:
            pass

    def clear_pins(self):
        n = len(self.pins)
        for w in list(self.pins):
            try:
                w.close()
            except RuntimeError:
                pass
        self.pins.clear()
        if n:
            self.status("已清空屏幕上的 %d 张贴图" % n, 3000)
        else:
            self.status("屏幕上没有贴图", 2500)

    def _spawn_overlay(self, mode):
        self._close_countdown()
        try:
            ov = ShotOverlay(mode=mode)
        except Exception as e:
            self.status("无法开始：%s" % e, 6000)
            self._ball_resume()
            return
        self.overlay = ov
        ov.copied.connect(self._on_copied)
        ov.saved.connect(self._on_saved)
        ov.pinned.connect(self._on_pinned)
        ov.translated.connect(self._on_translated)
        ov.collageRequested.connect(self.open_collage)
        ov.cancelled.connect(self._clear_overlay)
        ov.regionSelected.connect(self._on_region_selected)
        ov.notify.connect(lambda t: self.status(t, 5000))
        ov.destroyed.connect(self._overlay_gone)
        ov.start()

    def _overlay_gone(self, *_):
        self.overlay = None
        self._ball_resume()

    def take_shot(self):
        if self.overlay is not None:
            return
        self._ball_suspend()
        self._hide_window()
        self._run_later("delay_shot", lambda: self._spawn_overlay("shot"))

    def take_longshot(self):
        if self.overlay is not None:
            return
        self._ball_suspend()
        self._hide_window()
        QTimer.singleShot(210, lambda: self._spawn_overlay("longshot"))

    def take_ocr(self):
        if self.overlay is not None:
            return
        self._ball_suspend()
        self._hide_window()
        QTimer.singleShot(210, lambda: self._spawn_overlay("ocr"))

    def take_translate(self):
        if self.overlay is not None:
            return
        from app.ocr.translate import has_model

        if not has_model(CFG.get("translate_to") or "zh"):
            self.status("没找到离线翻译模型，把 models 文件夹放到软件同目录后重试", 7000)
            self.show_window()
            self.window.goto(1)
            return
        self._ball_suspend()
        self._hide_window()
        QTimer.singleShot(210, lambda: self._spawn_overlay("translate"))

    def _clear_overlay(self):
        self.overlay = None
        self._ball_resume()

    def _shot_dir(self):
        d = Path(CFG.get("save_dir") or (Path.home() / "Pictures" / APP_TITLE))
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _save_image(self, img, ask=False):
        if img.isNull():
            return None
        d = self._shot_dir()
        fmt = (CFG.get("save_format") or "png").lower()
        if ask:
            from PySide6.QtWidgets import QFileDialog

            path, _ = QFileDialog.getSaveFileName(
                None, "保存截图", str(d / "截图.png"),
                "PNG (*.png);;JPEG (*.jpg);;BMP (*.bmp)"
            )
            if not path:
                return None
        else:
            path = str(d / ("截图_%s.%s" % (datetime.now().strftime("%Y%m%d_%H%M%S"), fmt)))
        if img.save(path):
            self._trim_history()
            return path
        return None

    def _trim_history(self):
        try:
            keep = int(CFG.get("keep_history", 100) or 100)
            files = sorted(
                self._shot_dir().glob("截图_*"), key=lambda p: p.stat().st_mtime, reverse=True
            )
            for f in files[keep:]:
                f.unlink(missing_ok=True)
        except Exception:
            pass

    def _on_copied(self, img):
        QApplication.clipboard().setImage(img)
        self._clear_overlay()
        self.status("已复制 %d × %d 到剪贴板" % (img.width(), img.height()), 3000)

    def _on_saved(self, img):
        ask = bool(CFG.get("save_ask", False))
        path = self._save_image(img, ask)
        self._clear_overlay()
        if not path:
            return
        if CFG.get("copy_after_save", True):
            QApplication.clipboard().setImage(img)
        self.status("已保存 %s  ·  %d × %d" % (Path(path).name, img.width(), img.height()), 5000)
        if self.window.isVisible():
            self.window.refresh_recent()

    def _on_pinned(self, img):
        self._clear_overlay()
        self.make_pin(img)

    def _on_translated(self, img, pos, text=""):
        self._clear_overlay()
        self.make_pin(img, None, pos, text)

    def make_pin(self, img, dpr=None, pos=None, text=""):
        if dpr is None:
            dpr = QGuiApplication.primaryScreen().devicePixelRatio()
        pw = PinWindow(img, dpr, pos)
        pw.set_text(text)
        pw.closed.connect(self._remove_pin)
        pw.clearAllRequested.connect(self.clear_pins)
        self.pins.append(pw)
        pw.show()
        pw.raise_()

    def _remove_pin(self, w):
        try:
            self.pins.remove(w)
        except ValueError:
            pass

    def pin_clipboard(self):
        cb = QApplication.clipboard()
        img = cb.image()
        if img.isNull():
            self.status("剪贴板里没有图片", 3000)
            return
        self.make_pin(img, 1.0)

    def pin_picker(self):
        from app.pin.picker import PinPicker

        if getattr(self, "picker", None) is not None:
            try:
                self.picker.close()
            except Exception:
                pass
        start = CFG.get("save_dir") or ""
        pw = PinPicker(start)
        pw.setWindowIcon(make_app_icon())
        pw.pinRequested.connect(self.pin_file)
        pw.show()
        pw.raise_()
        pw.activateWindow()
        self.picker = pw

    def pin_file(self, path):
        from PySide6.QtGui import QImage

        img = QImage(path)
        if img.isNull():
            self.status("这张图打不开", 3000)
            return
        self.make_pin(img, 1.0)

    def open_collage(self, img=None):
        if img is not None and not img.isNull():
            win = CollageWindow(img)
        else:
            win = CollageWindow(None)
        win.setWindowIcon(make_app_icon())
        win.show()
        win.raise_()
        self.collage = win

    def open_main(self):
        self.show_window()
        self.window.goto(0)

    def open_settings(self):
        self.show_window()
        self.window.goto(1)

    def open_save_dir(self):
        import os

        p = self._shot_dir()
        os.startfile(str(p))

    def _virtual_physical(self):
        screens = QGuiApplication.screens()
        if not screens:
            return (0, 0, 1920, 1080)
        rect = QRect(screens[0].geometry())
        for s in screens[1:]:
            rect = rect.united(s.geometry())
        dpr = screens[0].devicePixelRatio()
        return (
            int(round(rect.left() * dpr)),
            int(round(rect.top() * dpr)),
            int(round(rect.width() * dpr)),
            int(round(rect.height() * dpr)),
        )

    def record_fullscreen(self):
        if self.recorder.is_running():
            self.stop_recording()
            return
        self.record_anchor = None
        self._ball_suspend()
        self._hide_window()
        self._run_later("delay_record", self._record_full_now)

    def _record_full_now(self):
        self.record_anchor = None
        self.gif_mode = False
        self.start_recording(self._virtual_physical(), None)

    def record_region(self):
        if self.recorder.is_running():
            self.stop_recording()
            return
        if self.overlay is not None:
            return
        self._ball_suspend()
        self._hide_window()
        self._run_later("delay_record", lambda: self._spawn_overlay("region"))

    def gif_region(self):
        if self.recorder.is_running():
            self.status("正在录制，先停止当前录制再录 GIF", 4000)
            return
        if self.overlay is not None:
            return
        self._ball_suspend()
        self._hide_window()
        self._run_later("delay_gif", lambda: self._spawn_overlay("gif"))

    def _on_region_selected(self, rect, mode):
        self.overlay = None
        scr = QGuiApplication.screenAt(rect.center()) or QGuiApplication.primaryScreen()
        dpr = scr.devicePixelRatio()
        phys = (
            int(round(rect.left() * dpr)),
            int(round(rect.top() * dpr)),
            int(round(rect.width() * dpr)),
            int(round(rect.height() * dpr)),
        )
        self.record_anchor = rect
        self.start_recording(phys, rect, gif=(mode == "gif"))

    def start_recording(self, rect_phys, anchor, gif=False):
        exe = default_ffmpeg()
        if not Path(exe).exists() and exe != "ffmpeg":
            self.status("找不到 ffmpeg.exe，请到设置里指定路径", 8000)
            self.show_window()
            self.window.goto(1)
            return
        self.gif_mode = bool(gif)
        out_dir = default_record_dir()
        if gif:
            out_dir = Path(tempfile.gettempdir()) / "Pd2QShot_gif"
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
            except Exception:
                pass
        ok, msg = self.recorder.start(
            rect_phys,
            fps=int(CFG.get("record_fps", 30)),
            quality=CFG.get("record_quality") or "high",
            out_dir=out_dir,
        )
        if not ok:
            self.status("无法开始录制：%s" % msg, 6000)
            return
        self.a_stop.setEnabled(True)
        self.recbar.start("%d × %d" % (rect_phys[2], rect_phys[3]), anchor)
        self.recframe.start(anchor, gif=gif, text="%s %d × %d" % ("GIF 录制中" if gif else "录制中", rect_phys[2], rect_phys[3]))
        self.rec_timer.start(200)
        if gif:
            self.status("开始录 GIF %d × %d，停止后自动转成动图" % (rect_phys[2], rect_phys[3]), 4000)
        else:
            self.status("开始录制 %d × %d" % (rect_phys[2], rect_phys[3]), 3000)

    def toggle_pause(self):
        if not self.recorder.is_running():
            return
        if self.recorder.paused:
            self.recorder.resume()
            self.recbar.set_paused(False)
            self.recframe.set_paused(False)
        else:
            self.recorder.pause()
            self.recbar.set_paused(True)
            self.recframe.set_paused(True)

    def stop_recording(self):
        if not self.recorder.is_running():
            self.rec_timer.stop()
            self.recbar.hide()
            self.recframe.hide()
            self.a_stop.setEnabled(False)
            return
        self.recorder.stop()

    def _tick_record(self):
        if not self.recorder.is_running():
            return
        self.recbar.set_time(self.recorder.elapsed_ms() / 1000.0)

    def _on_record_stopped(self, path, ok, dur):
        self.rec_timer.stop()
        self.recbar.set_paused(False)
        self.recframe.set_paused(False)
        self.recbar.hide()
        self.recframe.hide()
        self.a_stop.setEnabled(False)
        self._ball_resume()
        if ok and self.gif_mode and path:
            self.gif_mode = False
            self._make_gif(path)
            return
        self.gif_mode = False
        if ok:
            self.status("录制完成 %s（%.1f 秒）" % (Path(path).name, dur), 6000)
        else:
            self.status("录制失败，检查 ffmpeg 与编码设置", 6000)
        if self.window.isVisible():
            self.window.refresh_recent()

    def _make_gif(self, src):
        d = self._shot_dir()
        dst = d / ("动图_%s.gif" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        self.status("正在把录到的画面转成 GIF…", 8000)
        job = GifJob(
            src,
            dst,
            int(CFG.get("gif_fps", 12) or 12),
            int(CFG.get("gif_width", 800) or 800),
            self,
        )
        job.finished_ok.connect(self._on_gif_done)
        self.gif_job = job
        job.start()

    def _on_gif_done(self, path, ok):
        self.gif_job = None
        if ok:
            try:
                size = Path(path).stat().st_size / 1048576.0
            except Exception:
                size = 0.0
            self.status("GIF 已保存 %s（%.1f MB）" % (Path(path).name, size), 7000)
        else:
            self.status("GIF 生成失败，检查 ffmpeg 与录屏设置", 7000)
        if self.window.isVisible():
            self.window.refresh_recent()

    def quit(self):
        try:
            self.rec_timer.stop()
            if self.recorder.is_running():
                self.recorder.stop()
        except Exception:
            pass
        try:
            self._close_countdown()
        except Exception:
            pass
        try:
            if self.ball is not None:
                self.ball.close()
        except Exception:
            pass
        try:
            self.hotkeys.unregister_all()
        except Exception:
            pass
        try:
            self.tray.hide()
        except Exception:
            pass
        try:
            self.window._force_quit = True
            self.window.close()
        except Exception:
            pass
        self.app.quit()


def _install_wer_dumps():
    import winreg

    try:
        if getattr(sys, "frozen", False):
            home = Path(sys.executable).resolve().parent
            target = home / "dumps"
            target.mkdir(parents=True, exist_ok=True)
        else:
            target = Path(os.environ.get("LOCALAPPDATA") or ".") / "Pd2QShot" / "dumps"
            target.mkdir(parents=True, exist_ok=True)
    except Exception:
        import tempfile

        target = Path(tempfile.gettempdir()) / "Pd2QShot_dumps"
        try:
            target.mkdir(parents=True, exist_ok=True)
        except Exception:
            return None
    name = Path(sys.executable).name if getattr(sys, "frozen", False) else "python.exe"
    key = "Software\\Microsoft\\Windows\\Windows Error Reporting\\LocalDumps\\" + name
    try:
        k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_WRITE)
        winreg.SetValueEx(k, "DumpFolder", 0, winreg.REG_EXPAND_SZ, str(target))
        winreg.SetValueEx(k, "DumpType", 0, winreg.REG_DWORD, 2)
        winreg.SetValueEx(k, "DumpCount", 0, winreg.REG_DWORD, 4)
        winreg.CloseKey(k)
    except Exception:
        return None
    return str(target)


def _install_crash_log():
    import faulthandler
    import tempfile
    import time
    import traceback

    base = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Pd2QShot"
    try:
        base.mkdir(parents=True, exist_ok=True)
    except Exception:
        return None
    log = base / "crash.log"
    try:
        if log.exists() and log.stat().st_size > 1024 * 1024:
            log.unlink()
    except Exception:
        pass
    try:
        f = open(log, "a", buffering=1, encoding="utf-8", errors="replace")
    except Exception:
        return None
    f.write("\n===== %s pid=%d =====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid()))
    try:
        ef = open(base / "stderr.log", "a", buffering=1, encoding="utf-8", errors="replace")
        ef.write("\n===== %s pid=%d =====\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid()))
        os.dup2(ef.fileno(), 1)
        os.dup2(ef.fileno(), 2)
        sys.stdout = ef
        sys.stderr = ef
    except Exception:
        pass
    try:
        faulthandler.enable(f, all_threads=True)
    except Exception:
        pass

    def _hook(t, v, tb):
        try:
            f.write("".join(traceback.format_exception(t, v, tb)))
            f.flush()
        except Exception:
            pass
        sys.__excepthook__(t, v, tb)

    sys.excepthook = _hook

    def _unraisable(u):
        try:
            f.write("[unraisable] %s %r\n" % (getattr(u, "err_msg", ""), getattr(u, "exc_value", None)))
            f.flush()
        except Exception:
            pass

    sys.unraisablehook = _unraisable

    try:
        from PySide6.QtCore import QtMsgType, qInstallMessageHandler

        def _qt_log(mode, ctx, msg):
            if mode in (QtMsgType.QtFatalMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtWarningMsg):
                try:
                    f.write("[qt %s] %s\n" % (mode.name, msg))
                    f.flush()
                except Exception:
                    pass

        qInstallMessageHandler(_qt_log)
    except Exception:
        pass

    try:
        from app.logbook import bind

        bind(f)
    except Exception:
        pass

    try:
        d = _install_wer_dumps()
        if d:
            f.write("[dump] folder=%s\n" % d)
            f.flush()
    except Exception:
        pass
    return f


def _ocr_selftest():
    from PySide6.QtGui import QColor, QFont, QImage, QPainter

    img = QImage(1200, 760, QImage.Format_RGB32)
    img.fill(QColor("#ffffff"))
    p = QPainter(img)
    p.setPen(QColor("#1b1b1f"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(30)
    p.setFont(f)
    y = 80
    for i in range(4):
        p.drawText(60, y, "识别文字压力测试 第 %d 行 ABCDEFGH 0123456789" % (i + 1))
        y += 150
    p.end()
    from app.ocr.engine import OcrEngine

    if not OcrEngine.available():
        print("OCR unavailable:", OcrEngine.error_text(), flush=True)
        return 2
    blocks = OcrEngine.recognize_blocks_tiled(img)
    print("selftest blocks", len(blocks), flush=True)
    for box, text, score in blocks[:6]:
        print("   ", text, round(float(score), 2), flush=True)
    return 0


def _ocr_flow_selftest(mode="full"):
    from PySide6.QtCore import QEventLoop, QRect, QTimer

    from app.overlay.shotwindow import ShotOverlay

    if mode == "nolayer":
        ShotOverlay._ensure_text_layer = lambda self: None
    elif mode == "notext":
        ShotOverlay._ensure_text_layer = lambda self: None
        ShotOverlay._layout_text_layer = lambda self: None

    ov = ShotOverlay("shot")
    ov.show()
    ov.raise_()
    w, h = ov.vrect.width(), ov.vrect.height()
    ov.sel = QRect(int(w * 0.04), int(h * 0.04), int(w * 0.9), int(h * 0.9))
    ov.sel_dpr = float(ov.devicePixelRatioF() or 1.0)
    ov.sel_locked = True
    ov.update()
    loop = QEventLoop()
    st = {"done": 0.0}

    def tick():
        from app.logbook import trace

        now = __import__("time").time()
        if ov._ocr_ready and not st["done"]:
            st["done"] = now
            trace("flow: ocr ready rows=%d" % len(ov.text_blocks))
        if st["done"] and now - st["done"] > 5.0:
            loop.quit()

    t = QTimer()
    t.timeout.connect(tick)
    t.start(120)
    QTimer.singleShot(120000, loop.quit)
    from app.logbook import trace

    trace("flow: submit %s %dx%d" % (mode, ov.sel.width(), ov.sel.height()))
    ov._enter_text_mode()
    loop.exec()
    trace("flow: survived rows=%d" % len(ov.text_blocks))
    ov.close()
    print("flow ok", mode, len(ov.text_blocks), flush=True)
    return 0


def _real_right_click(ov):
    import time

    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from app.logbook import trace

    def pump(ms):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            QApplication.processEvents()
            time.sleep(0.01)

    def send(widget, kind, pos, btn):
        gp = widget.mapToGlobal(pos)
        ev = QMouseEvent(kind, QPointF(pos), QPointF(gp), btn, btn, Qt.NoModifier)
        QApplication.sendEvent(widget, ev)

    lay = ov.text_layer
    if lay is not None:
        b = lay.browser
        c = b.rect().center()
        trace("exit: focus panel first")
        send(b, QEvent.MouseButtonPress, c, Qt.LeftButton)
        send(b, QEvent.MouseButtonRelease, c, Qt.LeftButton)
        pump(250)
        trace("exit: focus widget=%s" % type(QApplication.focusWidget()).__name__)
    pos = QPoint(ov.sel.left() + 24, ov.sel.top() + 24)
    trace("exit: right click at %d,%d layer=%s"
          % (pos.x(), pos.y(), ov.text_layer.isVisible() if ov.text_layer else None))
    send(ov, QEvent.MouseButtonPress, pos, Qt.RightButton)
    trace("exit: press sent")
    send(ov, QEvent.MouseButtonRelease, pos, Qt.RightButton)
    trace("exit: release sent")
    pump(400)
    trace("exit: layer now=%s"
          % (ov.text_layer.isVisible() if ov.text_layer else None))
    send(ov, QEvent.MouseButtonPress, pos, Qt.RightButton)
    send(ov, QEvent.MouseButtonRelease, pos, Qt.RightButton)
    pump(300)
    send(ov, QEvent.MouseButtonPress, pos, Qt.RightButton)
    send(ov, QEvent.MouseButtonRelease, pos, Qt.RightButton)
    trace("exit: cancel clicked")
    pump(600)
    trace("exit: after close")


def _real_drag_click(ov):
    import time

    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from app.logbook import trace

    def pump(ms):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            QApplication.processEvents()
            time.sleep(0.01)

    def send(widget, kind, pos):
        gp = widget.mapToGlobal(pos)
        ev = QMouseEvent(
            kind, QPointF(pos), QPointF(gp), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier
        )
        QApplication.sendEvent(widget, ev)

    w, h = ov.width(), ov.height()
    a = QPoint(int(w * 0.12), int(h * 0.14))
    b = QPoint(int(w * 0.9), int(h * 0.86))
    send(ov, QEvent.MouseButtonPress, a)
    for i in range(1, 8):
        send(
            ov,
            QEvent.MouseMove,
            QPoint(a.x() + (b.x() - a.x()) * i // 7, a.y() + (b.y() - a.y()) * i // 7),
        )
        pump(20)
    send(ov, QEvent.MouseButtonRelease, b)
    pump(400)
    trace("real: sel=%dx%d bar=%s" % (ov.sel.width(), ov.sel.height(), ov.bar is not None))
    if ov.bar is not None:
        c = ov.bar.ocr_btn.rect().center()
        send(ov.bar.ocr_btn, QEvent.MouseButtonPress, c)
        send(ov.bar.ocr_btn, QEvent.MouseButtonRelease, c)
        trace("real: clicked ocr")


def _ocr_flow_real(app):
    import time

    from PySide6.QtCore import QEventLoop, QRect, QTimer

    from app.logbook import trace

    holder = {}

    def got():
        holder["app"] = MainApp(app, tray_only=True)
        QTimer.singleShot(600, holder["app"].take_shot)

    QTimer.singleShot(400, got)
    loop = QEventLoop()
    st = {"overlay": None, "done": 0.0}

    def tick():
        a = holder.get("app")
        if a is None:
            return
        ov = a.overlay
        if ov is not None and st["overlay"] is not ov:
            st["overlay"] = ov
            trace("real: overlay up")
            QTimer.singleShot(300, lambda: _real_drag_click(ov))
        if ov is not None and ov._ocr_ready and not st["done"]:
            st["done"] = time.time()
            trace("real: ocr ready rows=%d" % len(ov.text_blocks))
            QTimer.singleShot(600, lambda: _real_right_click(ov))
        if st["done"] and time.time() - st["done"] > 5.0:
            loop.quit()

    t = QTimer()
    t.timeout.connect(tick)
    t.start(150)
    QTimer.singleShot(120000, loop.quit)
    loop.exec()
    trace("real: survived")
    print("real flow ok", flush=True)
    return 0


def _ocr_flow_mouse():
    import time

    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    from app.logbook import trace
    from app.overlay.shotwindow import ShotOverlay

    def pump(ms):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            QApplication.processEvents()
            time.sleep(0.01)

    def send(widget, kind, pos, btn=Qt.LeftButton):
        gp = widget.mapToGlobal(pos)
        ev = QMouseEvent(kind, QPointF(pos), QPointF(gp), btn, btn, Qt.NoModifier)
        QApplication.sendEvent(widget, ev)

    def round_one(tag):
        ov = ShotOverlay("shot")
        ov.show()
        ov.raise_()
        pump(500)
        w, h = ov.width(), ov.height()
        a = QPoint(int(w * 0.12), int(h * 0.14))
        b = QPoint(int(w * 0.9), int(h * 0.86))
        send(ov, QEvent.MouseButtonPress, a)
        for i in range(1, 8):
            p = QPoint(a.x() + (b.x() - a.x()) * i // 7,
                       a.y() + (b.y() - a.y()) * i // 7)
            send(ov, QEvent.MouseMove, p)
            pump(20)
        send(ov, QEvent.MouseButtonRelease, b)
        pump(350)
        if ov.bar is None:
            trace("%s: no bar" % tag)
            return False
        c = ov.bar.ocr_btn.rect().center()
        send(ov.bar.ocr_btn, QEvent.MouseButtonPress, c)
        send(ov.bar.ocr_btn, QEvent.MouseButtonRelease, c)
        trace("%s: clicked ocr btn" % tag)
        t0 = time.time()
        while time.time() - t0 < 40.0:
            pump(120)
            if ov._ocr_ready:
                break
        trace("%s: ocr rows=%d layer=%s"
              % (tag, len(ov.text_blocks), ov.text_layer is not None))
        pump(500)
        send(ov, QEvent.MouseButtonPress, a, Qt.RightButton)
        send(ov, QEvent.MouseButtonRelease, a, Qt.RightButton)
        trace("%s: exit text" % tag)
        pump(400)
        send(ov, QEvent.MouseButtonPress, a, Qt.RightButton)
        send(ov, QEvent.MouseButtonRelease, a, Qt.RightButton)
        pump(300)
        send(ov, QEvent.MouseButtonPress, a, Qt.RightButton)
        send(ov, QEvent.MouseButtonRelease, a, Qt.RightButton)
        trace("%s: close clicked" % tag)
        pump(700)
        trace("%s: closed" % tag)
        return True

    round_one("r1")
    round_one("r2")
    round_one("r3")
    print("mouse flow ok", flush=True)
    return 0


def main():
    global _CRASH_FILE
    _CRASH_FILE = _install_crash_log()
    tray_only = "--tray" in sys.argv
    args = [sys.argv[0]] + [a for a in sys.argv[1:] if a != "--tray"]
    app = QApplication(args)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_TITLE)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(make_app_icon())
    if "--ocr-selftest" in sys.argv:
        return _ocr_selftest()
    for a in sys.argv[1:]:
        if a.startswith("--flow="):
            arg = a.split("=", 1)[1]
            if arg == "real":
                return _ocr_flow_real(app)
            if arg == "mouse":
                return _ocr_flow_mouse()
            return _ocr_flow_selftest(arg)

    sock = QLocalSocket()
    sock.connectToServer(APP_KEY)
    if sock.waitForConnected(300):
        sock.write(b"activate")
        sock.flush()
        sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return 0

    server = QLocalServer()
    QLocalServer.removeServer(APP_KEY)
    server.listen(APP_KEY)

    main_app = MainApp(app, tray_only=tray_only)

    def _on_new_conn():
        s = server.nextPendingConnection()
        if s is None:
            return
        s.waitForReadyRead(300)
        s.close()
        QTimer.singleShot(0, main_app.show_window)

    server.newConnection.connect(_on_new_conn)

    app._kk = main_app
    app._kk_server = server
    return app.exec()


_CRASH_FILE = None


_SEH_HANDLER = None


if __name__ == "__main__":
    sys.exit(main())
