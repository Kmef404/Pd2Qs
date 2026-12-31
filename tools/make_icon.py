import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtGui import QGuiApplication

from app.ui.appicon import _render

SIZES = (16, 24, 32, 48, 64, 128, 256)


def main():
    out_dir = ROOT / "assets"
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "_ico_tmp"
    tmp.mkdir(exist_ok=True)
    for size in SIZES:
        _render(size).save(str(tmp / ("%d.png" % size)))
    try:
        from PIL import Image
    except ImportError:
        print("需要 Pillow 才能生成 ico：pip install pillow")
        return 1
    base = Image.open(str(tmp / "256.png")).convert("RGBA")
    target = out_dir / "pd2q.ico"
    base.save(str(target), sizes=[(s, s) for s in SIZES])
    for size in SIZES:
        (tmp / ("%d.png" % size)).unlink(missing_ok=True)
    tmp.rmdir()
    print("已生成 %s" % target)
    return 0


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    sys.exit(main())
