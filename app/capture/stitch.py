import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter


def frame_feature(img, target_w=96):
    if img is None or img.isNull():
        return None
    im = img.convertToFormat(QImage.Format_Grayscale8)
    h = max(1, int(im.height() * target_w / max(1, im.width())))
    scaled = im.scaled(target_w, h, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    bpl = scaled.bytesPerLine()
    arr = np.frombuffer(bytes(scaled.constBits()), dtype=np.uint8)
    arr = arr.reshape(scaled.height(), bpl)[:, :target_w]
    return arr.astype(np.float32)


def best_shift(prev_feat, new_feat, early=1.2):
    ov = prev_feat.shape[0]
    h = new_feat.shape[0]
    if h < ov:
        return 0, 999.0
    best_y = 0
    best = 1e18
    for y in range(0, h - ov + 1):
        seg = new_feat[y:y + ov]
        score = float(np.abs(seg - prev_feat).mean())
        if score < best:
            best = score
            best_y = y
            if score < early:
                break
    return best_y, best


def append_frame(acc, img, min_overlap=24, ratio=0.32, max_score=40.0):
    if img is None or img.isNull():
        return acc, 0
    if acc is None or acc.isNull():
        return img.copy(), img.height()
    h_acc = acc.height()
    h_new = img.height()
    ov = max(min_overlap, int(h_new * ratio))
    if h_acc < ov:
        ov = h_acc
    prev = acc.copy(0, h_acc - ov, acc.width(), ov)
    fa = frame_feature(prev)
    fb = frame_feature(img)
    if fa is None or fb is None:
        return acc, 0
    y_small, score = best_shift(fa, fb)
    if score > max_score:
        return acc, 0
    y_full = int(round(y_small * h_new / max(1, fb.shape[0])))
    if y_full <= 1:
        return acc, 0
    start = min(y_full + ov, h_new - 1)
    add = h_new - start
    if add <= 2:
        return acc, 0
    part = img.copy(0, start, img.width(), add)
    out = QImage(acc.width(), h_acc + add, QImage.Format_RGBA8888)
    p = QPainter(out)
    p.drawImage(0, 0, acc)
    p.drawImage(0, h_acc, part)
    p.end()
    return out, add
