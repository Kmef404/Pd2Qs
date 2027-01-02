import os
import sys
import threading

import numpy as np

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage


def _has_word(text):
    for ch in text or "":
        if ch.isalnum() or ("\u4e00" <= ch <= "\u9fff"):
            return True
    return False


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
    _lock = threading.Lock()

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
        try:
            with cls._lock:
                result, _elapse = engine(arr, text_score=0.35, box_thresh=0.4, use_cls=False)
        except MemoryError:
            return []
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
    def _fit(cls, qimage, max_side=8000, max_pixels=60000000):
        w, h = qimage.width(), qimage.height()
        if w < 4 or h < 4:
            return qimage, 1.0
        s = 1.0
        long_side = max(w, h)
        if long_side > max_side:
            s = max_side / float(long_side)
        if w * h * s * s > max_pixels:
            s = (max_pixels / float(w * h)) ** 0.5
        if s >= 0.999:
            return qimage, 1.0
        return (
            qimage.scaled(
                max(4, int(round(w * s))),
                max(4, int(round(h * s))),
                Qt.IgnoreAspectRatio,
                Qt.SmoothTransformation,
            ),
            s,
        )

    @classmethod
    def recognize_blocks_big(cls, qimage, scale=None):
        w, h = qimage.width(), qimage.height()
        if w < 4 or h < 4:
            return []
        if scale is None:
            scale = 2.0 if max(w, h) <= 2400 else 1.0
            if min(w, h) <= 120 and scale < 2.5:
                scale = 2.5
        img = qimage
        if scale > 1.01:
            img = qimage.scaled(
                int(round(w * scale)),
                int(round(h * scale)),
                Qt.IgnoreAspectRatio,
                Qt.SmoothTransformation,
            )
        blocks = cls.recognize_blocks(img)
        if not blocks and max(w, h) <= 1500:
            blocks = cls.recognize_blocks(cls._enhance(img))
        if not blocks and max(w, h) <= 1500:
            blocks = cls.recognize_blocks(qimage)
        if scale > 1.01:
            fixed = []
            for (bx, by, bw, bh), text, score in blocks:
                fixed.append(((bx / scale, by / scale, bw / scale, bh / scale), text, score))
            blocks = fixed
        return blocks

    @classmethod
    def recognize_blocks_tiled(cls, qimage, tile=780, overlap=50, progress=None):
        w, h = qimage.width(), qimage.height()
        if w < 4 or h < 4:
            return []
        small, s = cls._fit(qimage)
        if s < 0.999:
            got = cls.recognize_blocks_tiled(
                small,
                max(360, int(round(tile * s))),
                max(24, int(round(overlap * s))),
                progress,
            )
            return [
                ((bx / s, by / s, bw / s, bh / s), text, score)
                for (bx, by, bw, bh), text, score in got
            ]
        tile = max(240, min(tile, w, h))
        overlap = max(16, min(overlap, tile // 3))
        if max(w, h) <= tile + 200:
            return cls.recognize_blocks_big(qimage)
        step = max(120, tile - overlap)
        xs = list(range(0, max(1, w - tile + 1), step))
        ys = list(range(0, max(1, h - tile + 1), step))
        if xs and xs[-1] + tile < w:
            xs.append(w - tile)
        if ys and ys[-1] + tile < h:
            ys.append(h - tile)
        out = []
        total = max(1, len(xs) * len(ys))
        done = 0
        for oy in ys:
            for ox in xs:
                cw = min(tile, w - ox)
                ch = min(tile, h - oy)
                if cw < 8 or ch < 8:
                    continue
                crop = qimage.copy(int(ox), int(oy), int(cw), int(ch))
                try:
                    got = cls.recognize_blocks(crop)
                except Exception:
                    got = []
                if not got:
                    try:
                        got = cls.recognize_blocks(cls._enhance(crop))
                    except Exception:
                        got = []
                if not got and tile < 600:
                    try:
                        got = cls.recognize_blocks_big(crop, 2.0)
                    except Exception:
                        got = []
                for (bx, by, bw, bh), text, score in got:
                    out.append(((bx + ox, by + oy, bw, bh), text, score))
                done += 1
                if progress is not None:
                    try:
                        progress(done, total)
                    except Exception:
                        progress = None
        return cls._dedupe(out)

    @classmethod
    def _dedupe(cls, blocks):
        kept = []
        for box, text, score in blocks:
            bx, by, bw, bh = box
            area = max(1.0, bw * bh)
            cx, cy = bx + bw / 2.0, by + bh / 2.0
            drop = False
            for kbox, ktext, _ks in kept:
                kx, ky, kw, kh = kbox
                if not (kx - 2 <= cx <= kx + kw + 2 and ky - 2 <= cy <= ky + kh + 2):
                    continue
                ix = max(0.0, min(bx + bw, kx + kw) - max(bx, kx))
                iy = max(0.0, min(by + bh, ky + kh) - max(by, ky))
                if ix * iy / area > 0.35 or (text and text == ktext):
                    drop = True
                    break
            if not drop:
                kept.append((box, text, score))
        kept.sort(key=lambda b: (int(b[0][1] / 8), b[0][0]))
        return kept

    @classmethod
    def _enhance(cls, qimage):
        im = qimage.convertToFormat(QImage.Format_Grayscale8)
        bpl = im.bytesPerLine()
        arr = np.frombuffer(bytes(im.constBits()), dtype=np.uint8)
        arr = arr.reshape(im.height(), bpl)[:, : im.width()].astype(np.float32)
        lo = float(np.percentile(arr, 2))
        hi = float(np.percentile(arr, 98))
        if hi - lo < 12:
            hi = lo + 12
        arr = (arr - lo) * (255.0 / (hi - lo))
        arr = np.clip(arr, 0, 255).astype(np.uint8)
        if float(arr.mean()) < 110:
            arr = 255 - arr
        arr = np.ascontiguousarray(arr)
        h, w = arr.shape
        out = QImage(arr.data, w, h, w, QImage.Format_Grayscale8).copy()
        return out.convertToFormat(QImage.Format_RGB888)

    @classmethod
    def _sharpen(cls, qimage):
        im = qimage.convertToFormat(QImage.Format_Grayscale8)
        bpl = im.bytesPerLine()
        arr = np.frombuffer(bytes(im.constBits()), dtype=np.uint8)
        arr = arr.reshape(im.height(), bpl)[:, : im.width()].astype(np.float32)
        k = np.array([[1, 2, 1], [2, 4, 2], [1, 2, 1]], dtype=np.float32) / 16.0
        pad = np.pad(arr, 1, mode="edge")
        blur = np.zeros_like(arr)
        hh, ww = arr.shape
        for dy in range(3):
            for dx in range(3):
                blur += k[dy, dx] * pad[dy : dy + hh, dx : dx + ww]
        sharp = np.ascontiguousarray(np.clip(arr * 1.9 - blur * 0.9, 0, 255).astype(np.uint8))
        out = QImage(sharp.data, ww, hh, ww, QImage.Format_Grayscale8).copy()
        return out.convertToFormat(QImage.Format_RGB888)

    @classmethod
    def recognize_best(cls, qimage):
        w, h = qimage.width(), qimage.height()
        if w < 4 or h < 4:
            return []
        full_w, full_h = w, h
        small, s = cls._fit(qimage, 2600, 4000000)
        if s < 0.999:
            qimage = small
            w, h = qimage.width(), qimage.height()
        pools = []
        for fn, img in (
            (cls.recognize_blocks_tiled, qimage),
            (cls.recognize_blocks_big, qimage),
        ):
            try:
                pools.append(fn(img))
            except Exception:
                pass
        if w * h <= 2500000:
            try:
                enh = cls._enhance(qimage)
                pools.append(cls.recognize_blocks_big(enh))
                pools.append(cls.recognize_blocks_tiled(enh))
            except Exception:
                pass
        if w * h <= 1400000:
            try:
                sharp = cls._sharpen(cls._enhance(qimage))
                pools.append(cls.recognize_blocks_big(sharp, 2.5))
            except Exception:
                pass
        try:
            if min(w, h) <= 260:
                pools.append(cls.recognize_blocks_big(qimage, 3.0))
        except Exception:
            pass
        cand = []
        for blocks in pools:
            for box, text, score in blocks:
                t = (text or "").strip()
                if not t or not _has_word(t):
                    continue
                cand.append((box, t, float(score or 0.0)))
        if not cand:
            return []
        out = []
        cand.sort(key=lambda b: (-b[2], -len(b[1])))
        for box, text, score in cand:
            bx, by, bw, bh = box
            dup = False
            for kbox, _kt, _ks in out:
                kx, ky, kw, kh = kbox
                ix = max(0.0, min(bx + bw, kx + kw) - max(bx, kx))
                iy = max(0.0, min(by + bh, ky + kh) - max(by, ky))
                if ix * iy / max(1.0, min(bw * bh, kw * kh)) > 0.5:
                    dup = True
                    break
            if not dup:
                out.append((box, text, score))
        if s < 0.999:
            out = [
                ((bx / s, by / s, bw / s, bh / s), text, score)
                for (bx, by, bw, bh), text, score in out
            ]
        out.sort(key=lambda b: (int(b[0][1] / 8), b[0][0]))
        return out

    @classmethod
    def error_text(cls):
        return cls._error or ""
