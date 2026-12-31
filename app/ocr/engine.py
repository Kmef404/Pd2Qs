import os
import sys

import numpy as np
from PySide6.QtGui import QImage


def _prepare_rapidocr():
    import importlib

    base = getattr(sys, "_MEIPASS", None)
    if base:
        pkg_dir = os.path.join(base, "rapidocr_onnxruntime")
        if os.path.isdir(pkg_dir) and pkg_dir in sys.path:
            sys.path.remove(pkg_dir)
    for sub in ("ch_ppocr_v3_det", "ch_ppocr_v3_rec", "ch_ppocr_v2_cls"):
        if sub in sys.modules:
            mod = sys.modules[sub]
            if hasattr(mod, "TextDetector") or hasattr(mod, "TextRecognizer") or hasattr(mod, "TextClassifier"):
                continue
            sys.modules.pop(sub, None)
        try:
            mod = importlib.import_module("rapidocr_onnxruntime." + sub)
        except Exception:
            continue
        sys.modules[sub] = mod


def qimage_to_rgb_array(img):
    if img is None or img.isNull():
        return None
    im = img.convertToFormat(QImage.Format_RGB888)
    bpl = im.bytesPerLine()
    buf = bytes(im.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(im.height(), bpl)
    arr = arr[:, : im.width() * 3].reshape(im.height(), im.width(), 3)
    return np.ascontiguousarray(arr)


class OcrEngine:
    _engine = None
    _error = None

    @classmethod
    def available(cls):
        _prepare_rapidocr()
        try:
            import rapidocr_onnxruntime  # noqa: F401

            return True
        except Exception as e:
            cls._error = str(e)
            return False

    @classmethod
    def get(cls):
        if cls._engine is None:
            _prepare_rapidocr()
            from rapidocr_onnxruntime import RapidOCR

            cls._engine = RapidOCR()
        return cls._engine

    @classmethod
    def _run(cls, qimage):
        arr = qimage_to_rgb_array(qimage)
        if arr is None:
            return []
        engine = cls.get()
        result, _elapse = engine(arr, text_score=0.35, box_thresh=0.4, use_cls=False)
        return result or []

    @classmethod
    def recognize(cls, qimage):
        lines = []
        for item in cls._run(qimage):
            if len(item) >= 2:
                lines.append(str(item[1]))
        return "\n".join(lines), lines

    @classmethod
    def recognize_blocks(cls, qimage):
        blocks = []
        for item in cls._run(qimage):
            if len(item) < 2:
                continue
            text = str(item[1]).strip()
            if not text:
                continue
            score = float(item[2]) if len(item) > 2 else 1.0
            box = item[0]
            xs = []
            ys = []
            for pt in box:
                xs.append(float(pt[0]))
                ys.append(float(pt[1]))
            if not xs or not ys:
                continue
            blocks.append(
                (
                    (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)),
                    text,
                    score,
                )
            )
        return blocks

    @classmethod
    def error_text(cls):
        return cls._error or ""
