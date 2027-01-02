import ctypes
import queue
import threading


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def _mem_mb():
    try:
        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        p = _PMC()
        p.cb = ctypes.sizeof(_PMC)
        f = ctypes.WinDLL("psapi").GetProcessMemoryInfo
        f.argtypes = [ctypes.c_void_p, ctypes.POINTER(_PMC), ctypes.c_ulong]
        f.restype = ctypes.c_int
        if not f(k.GetCurrentProcess(), ctypes.byref(p), p.cb):
            return "?"
        return "%d/%dMB" % (p.WorkingSetSize // 1048576, p.PeakWorkingSetSize // 1048576)
    except Exception:
        return "?"

from PySide6.QtCore import QObject, QTimer, Signal


class OcrRunner(QObject):
    finished = Signal(int, object, str)
    progressed = Signal(int, int, int)
    _inst = None
    _seq = 0

    def __init__(self):
        super().__init__()
        self._q = queue.Queue()
        self._timer = None
        self._alive = 0

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def submit(self, img, kind="tiled"):
        OcrRunner._seq += 1
        job = OcrRunner._seq
        self._alive += 1
        t = threading.Thread(target=self._work, args=(job, img, kind), daemon=True)
        t.start()
        self._ensure_poll()
        return job

    def _work(self, job, img, kind):
        from .engine import OcrEngine
        from ..logbook import trace

        blocks = []
        err = ""
        try:
            trace("worker: start job=%d %s %dx%d" % (job, kind, img.width(), img.height()))
            if kind == "best":
                blocks = OcrEngine.recognize_best(img)
            else:
                blocks = OcrEngine.recognize_blocks_tiled(
                    img, progress=lambda d, t: self._q.put(("step", job, d, t))
                )
        except Exception as e:
            err = "%s: %s" % (type(e).__name__, e)
        trace("worker: end job=%d blocks=%d err=%s mem=%s"
              % (job, len(blocks or []), err, _mem_mb()))
        self._q.put(("done", job, blocks, err))

    def _ensure_poll(self):
        if self._timer is None:
            t = QTimer(self)
            t.setInterval(100)
            t.timeout.connect(self._drain)
            self._timer = t
        if not self._timer.isActive():
            self._timer.start()

    def _drain(self):
        for _ in range(128):
            try:
                item = self._q.get_nowait()
            except queue.Empty:
                break
            if item[0] == "step":
                self.progressed.emit(item[1], item[2], item[3])
            else:
                self._alive = max(0, self._alive - 1)
                self.finished.emit(item[1], item[2], item[3])
        if self._q.empty() and self._alive <= 0 and self._timer is not None:
            self._timer.stop()
