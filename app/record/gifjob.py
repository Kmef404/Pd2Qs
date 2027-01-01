import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .recorder import default_ffmpeg

NO_WIN = 0x08000000


class GifJob(QThread):
    finished_ok = Signal(str, bool)

    def __init__(self, src, dst, fps=12, width=800, parent=None):
        super().__init__(parent)
        self.src = Path(src)
        self.dst = Path(dst)
        self.fps = max(4, int(fps))
        self.width = max(160, int(width))

    def run(self):
        ok = False
        pal = Path(tempfile.gettempdir()) / "pd2q_pal.png"
        try:
            exe = default_ffmpeg()
            chain = "fps=%d,scale=%d:-1:flags=lanczos" % (self.fps, self.width)
            first = [
                exe, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(self.src),
                "-vf", chain + ",palettegen=stats_mode=diff",
                str(pal),
            ]
            r1 = subprocess.run(first, capture_output=True, creationflags=NO_WIN)
            if r1.returncode == 0 and pal.exists():
                second = [
                    exe, "-hide_banner", "-loglevel", "error", "-y",
                    "-i", str(self.src), "-i", str(pal),
                    "-lavfi", chain + " [x];[x][1:v] paletteuse=dither=bayer:bayer_scale=3",
                    "-loop", "0",
                    str(self.dst),
                ]
                r2 = subprocess.run(second, capture_output=True, creationflags=NO_WIN)
                ok = r2.returncode == 0 and self.dst.exists() and self.dst.stat().st_size > 0
        except Exception:
            ok = False
        finally:
            try:
                pal.unlink(missing_ok=True)
            except Exception:
                pass
            if ok:
                try:
                    self.src.unlink(missing_ok=True)
                except Exception:
                    pass
        self.finished_ok.emit(str(self.dst), ok)
