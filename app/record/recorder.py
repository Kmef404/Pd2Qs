import ctypes
import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, QProcess, QTimer, Signal

kernel32 = ctypes.windll.kernel32
ntdll = ctypes.WinDLL("ntdll")
PROCESS_SUSPEND_RESUME = 0x0800
CREATE_NO_WINDOW = 0x08000000

QUALITY = {
    "lossless": ["-crf", "0", "-preset", "ultrafast"],
    "high": ["-crf", "18", "-preset", "veryfast"],
    "normal": ["-crf", "23", "-preset", "veryfast"],
}


def default_ffmpeg():
    from ..config import APP_TITLE, CFG, project_root

    p = CFG.get("ffmpeg_path")
    if p and Path(p).exists():
        return p
    local = project_root() / "ffmpeg.exe"
    if local.exists():
        return str(local)
    for c in (
        r"D:\KKClip\ffmpeg.exe",
        r"C:\ffmpeg\bin\ffmpeg.exe",
        r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
    ):
        if Path(c).exists():
            return c
    return "ffmpeg"


class FfmpegRecorder(QObject):
    started = Signal()
    stopped = Signal(str, bool, float)
    log = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc = None
        self.out_path = None
        self.paused = False
        self._paused_ms = 0
        self._pause_t = None
        self.timer = QElapsedTimer()
        self._hpid = None
        self._pending = None

    def is_running(self):
        return self.proc is not None and self.proc.state() != QProcess.NotRunning

    def build_args(self, rect, fps, quality, out_path, mic=None, mouse=True):
        x, y, w, h = rect
        w -= w % 2
        h -= h % 2
        if w < 16 or h < 16:
            w, h = max(16, w), max(16, h)
        args = ["-hide_banner", "-loglevel", "error", "-y"]
        args += ["-f", "gdigrab", "-framerate", str(int(fps))]
        args += ["-offset_x", str(int(x)), "-offset_y", str(int(y))]
        args += ["-video_size", "%dx%d" % (w, h)]
        args += ["-draw_mouse", "1" if mouse else "0"]
        args += ["-i", "desktop"]
        if mic:
            args += ["-f", "dshow", "-i", "audio=%s" % mic]
        args += ["-c:v", "libx264"]
        args += QUALITY.get(quality, QUALITY["high"])
        args += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]
        if mic:
            args += ["-c:a", "aac", "-b:a", "192k"]
        args += [str(out_path)]
        return args

    def start(self, rect, fps=30, quality="high", mic=None, out_dir=None, mouse=True):
        if self.is_running():
            return False, "已经在录制中"
        exe = default_ffmpeg()
        if not Path(exe).exists() and exe != "ffmpeg":
            return False, "找不到 ffmpeg：%s" % exe
        d = Path(out_dir or default_record_dir())
        d.mkdir(parents=True, exist_ok=True)
        self.out_path = d / ("录屏_%s.mp4" % datetime.now().strftime("%Y%m%d_%H%M%S"))
        args = self.build_args(rect, fps, quality, self.out_path, mic, mouse)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._on_out)
        try:
            self.proc.setCreateProcessArgumentsModifier(
                lambda a: setattr(a, "flags", a.flags | CREATE_NO_WINDOW)
            )
        except Exception:
            pass
        self.proc.start(exe, args)
        if not self.proc.waitForStarted(5000):
            self.proc = None
            return False, "ffmpeg 启动失败"
        self.paused = False
        self._paused_ms = 0
        self._pause_t = None
        self.timer.restart()
        QTimer.singleShot(600, self.started.emit)
        return True, str(self.out_path)

    def _on_out(self):
        try:
            data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "ignore").strip()
        except Exception:
            return
        if data:
            self.log.emit(data)

    def elapsed_ms(self):
        if not self.timer.isValid():
            return 0
        t = self.timer.elapsed() - self._paused_ms
        if self.paused and self._pause_t is not None:
            t -= int(self._pause_t.elapsed())
        return max(0, t)

    def pause(self):
        if not self.is_running() or self.paused:
            return
        pid = int(self.proc.processId())
        handle = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
        if handle:
            ntdll.NtSuspendProcess(handle)
            kernel32.CloseHandle(handle)
            self.paused = True
            self._pause_t = QElapsedTimer()
            self._pause_t.start()

    def resume(self):
        if not self.is_running() or not self.paused:
            return
        pid = int(self.proc.processId())
        handle = kernel32.OpenProcess(PROCESS_SUSPEND_RESUME, False, pid)
        if handle:
            ntdll.NtResumeProcess(handle)
            kernel32.CloseHandle(handle)
        if self._pause_t is not None:
            self._paused_ms += self._pause_t.elapsed()
        self.paused = False
        self._pause_t = None

    def stop(self):
        if not self.is_running():
            self.stopped.emit("", False, 0)
            return
        if self.paused:
            self.resume()
        dur = self.elapsed_ms() / 1000.0
        try:
            self.proc.write(b"q\n")
            self.proc.closeWriteChannel()
        except Exception:
            pass
        ok = self.proc.waitForFinished(15000)
        if not ok:
            try:
                self.proc.kill()
                self.proc.waitForFinished(3000)
            except Exception:
                pass
        path = str(self.out_path) if self.out_path else ""
        good = bool(path and Path(path).exists() and Path(path).stat().st_size > 2048)
        self.proc = None
        self.stopped.emit(path, good, dur)

    def to_gif(self, src, dst=None, width=None, fps=12):
        exe = default_ffmpeg()
        src = Path(src)
        dst = Path(dst) if dst else src.with_suffix(".gif")
        vf = "fps=%d" % fps
        if width:
            vf += ",scale=%d:-1:flags=lanczos" % int(width)
        palette = dst.with_suffix(".palette.png")
        p1 = QProcess()
        p1.start(
            exe,
            ["-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
             "-vf", vf + ",palettegen", str(palette)],
        )
        p1.waitForFinished(120000)
        p2 = QProcess()
        p2.start(
            exe,
            ["-hide_banner", "-loglevel", "error", "-y", "-i", str(src),
             "-i", str(palette), "-lavfi", vf + " [x];[x][1:v] paletteuse", str(dst)],
        )
        p2.waitForFinished(180000)
        try:
            palette.unlink(missing_ok=True)
        except Exception:
            pass
        return dst if dst.exists() else None

    @staticmethod
    def list_audio_devices():
        exe = default_ffmpeg()
        p = QProcess()
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.start(exe, ["-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"])
        p.waitForFinished(8000)
        text = bytes(p.readAllStandardOutput()).decode("utf-8", "ignore")
        names = []
        cur_audio = False
        for line in text.splitlines():
            if "(audio)" in line:
                cur_audio = True
            elif "(video)" in line:
                cur_audio = False
            if cur_audio:
                if '"' in line:
                    name = line.split('"')[1]
                    if name not in names and "Alternative name" not in line:
                        names.append(name)
        return names


def default_record_dir():
    from ..config import CFG

    return CFG.get("record_dir") or str(Path.home() / "Videos" / APP_TITLE)
