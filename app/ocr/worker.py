from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Sig(QObject):
    done = Signal(int, object, str)
    step = Signal(int, int, int)


class _Task(QRunnable):
    def __init__(self, job_id, img, kind, sig):
        super().__init__()
        self.setAutoDelete(False)
        self.job = job_id
        self.img = img
        self.kind = kind
        self.sig = sig

    def run(self):
        from .engine import OcrEngine
        from ..logbook import trace

        trace("worker: start job=%d %s %dx%d" % (self.job, self.kind, self.img.width(), self.img.height()))

        blocks = []
        err = ""
        try:
            if self.kind == "best":
                blocks = OcrEngine.recognize_best(self.img)
            else:
                blocks = OcrEngine.recognize_blocks_tiled(
                    self.img, progress=lambda d, t: self.sig.step.emit(self.job, d, t)
                )
        except Exception as e:
            err = "%s: %s" % (type(e).__name__, e)
        trace("worker: end job=%d blocks=%d err=%s" % (self.job, len(blocks or []), err))
        self.sig.done.emit(self.job, blocks, err)


class OcrRunner(QObject):
    finished = Signal(int, object, str)
    progressed = Signal(int, int, int)
    _pool = None
    _seq = 0
    _inst = None

    def __init__(self):
        super().__init__()
        self._keep = []

    @classmethod
    def instance(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    @classmethod
    def pool(cls):
        if cls._pool is None:
            p = QThreadPool()
            p.setMaxThreadCount(1)
            cls._pool = p
        return cls._pool

    def submit(self, img, kind="tiled"):
        OcrRunner._seq += 1
        job = OcrRunner._seq
        sig = _Sig()
        sig.done.connect(self._on_done)
        sig.step.connect(self._on_step)
        task = _Task(job, img, kind, sig)
        self._keep.append((job, task, sig))
        self.pool().start(task)
        return job

    def _on_step(self, job, done, total):
        self.progressed.emit(job, done, total)

    def _on_done(self, job, blocks, err):
        self._keep = [x for x in self._keep if x[0] != job]
        self.finished.emit(job, blocks, err)
