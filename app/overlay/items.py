import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetricsF,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

MOSAIC_BLOCK = 14


def new_item(kind, color, width, **kw):
    it = {
        "kind": kind,
        "pts": [],
        "color": color,
        "w": width,
        "alpha": 255,
        "text": "",
        "size": 18,
        "bold": False,
        "extra": {},
    }
    it.update(kw)
    return it


def text_boxes_in_image(img, threshold=128):
    try:
        import numpy as np
    except Exception:
        return []
    if img is None or img.isNull():
        return []
    im = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = im.width(), im.height()
    if w < 8 or h < 8:
        return []
    bpl = im.bytesPerLine()
    buf = bytes(im.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape((h, bpl // 4, 4))
    rgb = arr[:, :w, :3].astype(np.int16)
    gray = (rgb[:, :, 0] * 30 + rgb[:, :, 1] * 59 + rgb[:, :, 2] * 11) // 100
    ink = gray < threshold
    row_ink = ink.sum(axis=1)
    row_thr = max(1, int(w * 0.004))
    rows = row_ink > row_thr
    bands = []
    start = None
    for y in range(h):
        if rows[y] and start is None:
            start = y
        elif not rows[y] and start is not None:
            if y - start >= 4:
                bands.append((start, y))
            start = None
    if start is not None and h - start >= 4:
        bands.append((start, h))
    boxes = []
    for y0, y1 in bands:
        sub = ink[y0:y1, :]
        col_ink = sub.sum(axis=0)
        cols = col_ink > 0
        gap = 0
        x_start = None
        last = None
        segs = []
        for x in range(w):
            if cols[x]:
                if x_start is None:
                    x_start = x
                last = x
                gap = 0
            else:
                if x_start is not None:
                    gap += 1
                    if gap > max(6, int((y1 - y0) * 0.8)):
                        segs.append((x_start, last + 1))
                        x_start = None
                        gap = 0
        if x_start is not None:
            segs.append((x_start, last + 1))
        for x0, x1 in segs:
            if x1 - x0 >= 4:
                boxes.append(QRect(x0, y0, x1 - x0, y1 - y0))
    merged = []
    for b in boxes:
        placed = False
        for i, m in enumerate(merged):
            if abs(m.top() - b.top()) < max(m.height(), b.height()) and b.left() - m.right() < max(8, m.height()):
                merged[i] = m.united(b)
                placed = True
                break
        if not placed:
            merged.append(QRect(b))
    out = []
    for m in merged:
        if m.width() > 3 and m.height() > 3:
            out.append(m)
    return out


def pixelate(painter, base, rect_logical, dpr, block=MOSAIC_BLOCK, strength=1.0):
    if base is None:
        return
    x = int(rect_logical.x() * dpr)
    y = int(rect_logical.y() * dpr)
    w = max(1, int(rect_logical.width() * dpr))
    h = max(1, int(rect_logical.height() * dpr))
    src = base.copy(x, y, w, h)
    if src.isNull():
        return
    bw = max(1, int(src.width() / block))
    bh = max(1, int(src.height() / block))
    small = src.scaled(bw, bh, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    big = small.scaled(w, h, Qt.IgnoreAspectRatio, Qt.FastTransformation)
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
    painter.drawImage(QRectF(rect_logical), big)
    painter.restore()


def _arrow_head(p0, p1, size):
    ang = math.atan2(p1.y() - p0.y(), p1.x() - p0.x())
    bx = p1.x() - size * math.cos(ang)
    by = p1.y() - size * math.sin(ang)
    half = size * 0.45
    sx = -math.sin(ang) * half
    sy = math.cos(ang) * half
    return QPolygonF([p1, QPointF(bx + sx, by + sy), QPointF(bx - sx, by - sy)])


def _resample(pts, step=2.0):
    out = [QPointF(pts[0])]
    for i in range(1, len(pts)):
        p0 = pts[i - 1]
        p1 = pts[i]
        seg = math.hypot(p1.x() - p0.x(), p1.y() - p0.y())
        if seg <= 0.01:
            continue
        d = step
        while d < seg:
            t = d / seg
            out.append(QPointF(p0.x() + (p1.x() - p0.x()) * t, p0.y() + (p1.y() - p0.y()) * t))
            d += step
    out.append(QPointF(pts[-1]))
    return out


def leaf_of(it):
    st = (it.get("extra") or {}).get("leaf")
    return st if isinstance(st, dict) else None


def leaf_points(st):
    c = st.get("c")
    out = []
    if c is None:
        return out
    for s in st.get("samples") or []:
        try:
            a = float(s[1])
            r = float(s[2])
        except Exception:
            continue
        out.append(QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a)))
    return out


def leaf_path(it):
    st = leaf_of(it)
    if not st:
        return None
    c = st.get("c")
    pts = leaf_points(st)
    if c is None or len(pts) < 2:
        return None
    path = QPainterPath(c)
    path.setFillRule(Qt.WindingFill)
    for q in pts:
        path.lineTo(q)
    path.closeSubpath()
    return None if path.isEmpty() else path


def circle_poly(c, r, n=28):
    r = max(1.0, float(r))
    out = []
    for i in range(n):
        a = 2 * math.pi * i / float(n)
        out.append(QPointF(c.x() + r * math.cos(a), c.y() + r * math.sin(a)))
    return out


def _poly_path(poly):
    if isinstance(poly, QPainterPath):
        return poly
    if not poly or len(poly) < 3:
        return None
    pp = QPainterPath(poly[0])
    for q in poly[1:]:
        pp.lineTo(q)
    pp.closeSubpath()
    return pp


def add_cut(it, poly, cap=140):
    path = _poly_path(poly)
    if path is None:
        return it
    out = dict(it)
    extra = dict(it.get("extra") or {})
    cuts = list(extra.get("cuts") or [])
    if isinstance(poly, QPainterPath):
        cuts.append(poly)
    else:
        cuts.append([QPointF(q) for q in poly])
    if len(cuts) > cap:
        merged = QPainterPath()
        merged.setFillRule(Qt.WindingFill)
        for c in cuts:
            pp = _poly_path(c)
            if pp is not None:
                merged.addPath(pp)
        cuts = [merged]
    extra["cuts"] = cuts
    out["extra"] = extra
    return out


def add_cut_poly(it, points, cap=140):
    return add_cut(it, points, cap)


def cut_path(it):
    cuts = (it.get("extra") or {}).get("cuts") or []
    if not cuts:
        return None
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    ok = False
    for poly in cuts:
        pp = _poly_path(poly)
        if pp is None:
            continue
        path.addPath(pp)
        ok = True
    return path if ok else None


def item_bounds(it):
    k = it.get("kind")
    pts = it.get("pts") or []
    extra = it.get("extra") or {}
    if k in ("watermark", "retype"):
        r = extra.get("rect")
        return QRectF(r) if r is not None else QRectF()
    if k == "number":
        if not pts:
            return QRectF()
        size = float(max(16, int(it.get("size", 22))))
        c = pts[0]
        r = QRectF(c.x() - size, c.y() - size, size * 2, size * 2)
        note = extra.get("note") or ""
        if note:
            if len(note) > 24:
                note = note[:23] + "…"
            f = QFont("Microsoft YaHei UI")
            f.setPixelSize(max(12, int(size * 0.58)))
            fm = QFontMetricsF(f)
            tw = fm.horizontalAdvance(note)
            th = fm.height()
            r = r.united(QRectF(c.x() + size + 6, c.y() - th / 2, tw + 6, th))
        return r
    if k == "text":
        if not pts:
            return QRectF()
        text = it.get("text") or ""
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(int(it.get("size", 18)))
        f.setBold(bool(it.get("bold", False)))
        fm = QFontMetricsF(f)
        lines = text.split("\n") if text else [""]
        w = 0.0
        for line in lines:
            w = max(w, fm.horizontalAdvance(line))
        h = fm.lineSpacing() * max(1, len(lines))
        return QRectF(pts[0].x(), pts[0].y(), max(w, 6.0), h)
    if k in ("automosaic", "mosaic_auto"):
        r = QRectF()
        for b in extra.get("boxes", []):
            r = r.united(QRectF(b))
        return r
    if k == "leaf":
        path = leaf_path(it)
        if path is not None:
            return path.boundingRect().adjusted(-2, -2, 2, 2)
        st = leaf_of(it) or {}
        c = st.get("c")
        if c is not None:
            return QRectF(c.x() - 6, c.y() - 6, 12, 12)
    if not pts:
        return QRectF()
    xs = [p.x() for p in pts]
    ys = [p.y() for p in pts]
    pad = max(2.0, float(it.get("w", 3)) * 1.6)
    return QRectF(
        min(xs) - pad, min(ys) - pad, max(xs) - min(xs) + pad * 2, max(ys) - min(ys) + pad * 2
    )


def offset_item(it, dx, dy):
    out = dict(it)
    out["pts"] = [QPointF(q.x() + dx, q.y() + dy) for q in (it.get("pts") or [])]
    extra = dict(it.get("extra") or {})
    rect = extra.get("rect")
    if rect is not None:
        extra["rect"] = QRectF(rect).translated(dx, dy)
        out["extra"] = extra
    boxes = extra.get("boxes")
    if boxes:
        extra["boxes"] = [QRectF(b).translated(dx, dy) for b in boxes]
        out["extra"] = extra
    st = extra.get("leaf")
    if isinstance(st, dict):
        st2 = dict(st)
        c = st.get("c")
        if c is not None:
            st2["c"] = QPointF(c.x() + dx, c.y() + dy)
        extra["leaf"] = st2
        out["extra"] = extra
    cuts = extra.get("cuts")
    if cuts:
        nc = []
        for poly in cuts:
            if isinstance(poly, QPainterPath):
                pth = QPainterPath(poly)
                pth.translate(dx, dy)
                nc.append(pth)
            else:
                nc.append([QPointF(q.x() + dx, q.y() + dy) for q in poly])
        extra["cuts"] = nc
        out["extra"] = extra
    return out


def scale_item(it, k, anchor=None):
    out = dict(it)
    if anchor is None:
        b = item_bounds(it)
        ax = b.center().x()
        ay = b.center().y()
    else:
        ax, ay = anchor
    pts = it.get("pts") or []
    if pts:
        out["pts"] = [QPointF(ax + (q.x() - ax) * k, ay + (q.y() - ay) * k) for q in pts]
    extra = dict(it.get("extra") or {})
    rect = extra.get("rect")
    if rect is not None:
        r = QRectF(rect)
        extra["rect"] = QRectF(
            ax + (r.x() - ax) * k,
            ay + (r.y() - ay) * k,
            r.width() * k,
            r.height() * k,
        )
        out["extra"] = extra
    boxes = extra.get("boxes")
    if boxes:
        nb = []
        for b in boxes:
            r = QRectF(b)
            nb.append(QRectF(ax + (r.x() - ax) * k, ay + (r.y() - ay) * k,
                             r.width() * k, r.height() * k))
        extra["boxes"] = nb
        out["extra"] = extra
    st = extra.get("leaf")
    if isinstance(st, dict):
        st2 = dict(st)
        c = st.get("c")
        if c is not None:
            st2["c"] = QPointF(ax + (c.x() - ax) * k, ay + (c.y() - ay) * k)
        samples = []
        for s in st.get("samples") or []:
            try:
                samples.append([float(s[0]), float(s[1]), float(s[2]) * k])
            except Exception:
                continue
        st2["samples"] = samples
        cur = st.get("cursor")
        if isinstance(cur, (list, tuple)) and len(cur) >= 2:
            st2["cursor"] = [float(cur[0]), float(cur[1]) * k]
        extra["leaf"] = st2
        out["extra"] = extra
    cuts = extra.get("cuts")
    if cuts:
        nc = []
        for poly in cuts:
            if isinstance(poly, QPainterPath):
                pth = QPainterPath()
                pth.setFillRule(poly.fillRule())
                for i in range(poly.elementCount()):
                    e = poly.elementAt(i)
                    if i == 0 or e.type == 0:
                        pth.moveTo(ax + (e.x - ax) * k, ay + (e.y - ay) * k)
                    else:
                        pth.lineTo(ax + (e.x - ax) * k, ay + (e.y - ay) * k)
                nc.append(pth)
            else:
                nc.append([QPointF(ax + (q.x() - ax) * k, ay + (q.y() - ay) * k) for q in poly])
        extra["cuts"] = nc
        out["extra"] = extra
    if it.get("kind") in ("text", "number", "watermark"):
        out["size"] = max(8, float(it.get("size", 18)) * k)
    return out


def paint_items(painter, items, base=None, dpr=1.0):
    for it in items:
        try:
            _paint_one(painter, it, base, dpr)
        except Exception:
            continue


def _pen(it):
    c = QColor(it["color"])
    c.setAlpha(it.get("alpha", 255))
    pen = QPen(c)
    pen.setWidthF(max(1.0, it["w"]))
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _paint_one(p, it, base, dpr):
    cuts = cut_path(it)
    if cuts is None:
        _paint_shape(p, it, base, dpr)
        return
    p.save()
    try:
        region = p.clipPath()
        if region.isEmpty():
            region = QPainterPath()
            region.addRect(QRectF(-1000000.0, -1000000.0, 2000000.0, 2000000.0))
        p.setClipPath(region.subtracted(cuts))
        _paint_shape(p, it, base, dpr)
    finally:
        p.restore()


def _paint_shape(p, it, base, dpr):
    k = it["kind"]
    pts = it["pts"]
    if not pts and k not in ("watermark", "retype"):
        return
    col = QColor(it["color"])
    col.setAlpha(it.get("alpha", 255))

    if k in ("rect", "ellipse", "fill", "highlight"):
        if len(pts) < 2:
            r = QRectF(pts[0], pts[0])
        else:
            r = QRectF(pts[0], pts[-1]).normalized()
        if r.width() < 1 or r.height() < 1:
            return
        if k == "highlight":
            c = QColor(it["color"])
            c.setAlpha(int(70 * it.get("alpha", 255) / 255))
            p.fillRect(r, c)
            return
        if k == "fill":
            p.fillRect(r, col)
            return
        p.setPen(_pen(it))
        p.setBrush(Qt.NoBrush)
        if k == "rect":
            p.drawRect(r)
        else:
            p.drawEllipse(r)
        return

    if k == "arrow":
        if len(pts) < 2:
            return
        p0, p1 = pts[0], pts[-1]
        dx = p1.x() - p0.x()
        dy = p1.y() - p0.y()
        ln = math.hypot(dx, dy)
        if ln < 0.5:
            return
        ux = dx / ln
        uy = dy / ln
        head = min(max(11.0, float(it["w"]) * 5.0), ln * 0.92)
        shaft = QPointF(p1.x() - ux * head * 0.74, p1.y() - uy * head * 0.74)
        p.setPen(_pen(it))
        p.setBrush(Qt.NoBrush)
        p.drawLine(p0, shaft)
        p.setBrush(QBrush(col))
        p.setPen(Qt.NoPen)
        p.drawPolygon(_arrow_head(p0, p1, head))
        return

    if k == "line":
        if len(pts) < 2:
            return
        p.setPen(_pen(it))
        p.drawLine(pts[0], pts[-1])
        return

    if k == "leaf":
        path = leaf_path(it)
        if path is None:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(col))
        p.drawPath(path)
        return

    if k == "poly":
        if len(pts) < 2:
            return
        p.setPen(_pen(it))
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        p.drawPath(path)
        return

    if k == "pen":
        if len(pts) < 2:
            return
        p.setPen(_pen(it))
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        p.drawPath(path)
        return

    if k == "marker":
        if len(pts) < 2:
            return
        c = QColor(it["color"])
        c.setAlpha(90)
        pen = QPen(c)
        pen.setWidthF(max(6.0, it["w"] * 4))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        path = QPainterPath(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        p.drawPath(path)
        return

    if k == "text":
        text = it.get("text", "")
        if not text:
            return
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(int(it.get("size", 18)))
        f.setBold(bool(it.get("bold", False)))
        p.setFont(f)
        p.setPen(QPen(col))
        pos = pts[0]
        fm = QFontMetricsF(f)
        y = pos.y() + fm.ascent()
        for line in text.split("\n"):
            p.drawText(QPointF(pos.x(), y), line)
            y += fm.lineSpacing()
        return

    if k == "number":
        text = it.get("text", "1")
        size = max(16, int(it.get("size", 22)))
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(int(size * 0.62))
        f.setBold(True)
        p.setFont(f)
        r = float(size)
        center = pts[0]
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(col))
        p.drawEllipse(QRectF(center.x() - r, center.y() - r, r * 2, r * 2))
        p.setPen(QPen(QColor(255, 255, 255)))
        p.drawText(QRectF(center.x() - r, center.y() - r, r * 2, r * 2), Qt.AlignCenter, text)
        note = it.get("extra", {}).get("note") or ""
        if note:
            if len(note) > 24:
                note = note[:23] + "…"
            f2 = QFont("Microsoft YaHei UI")
            f2.setPixelSize(max(12, int(size * 0.58)))
            p.setFont(f2)
            fm = QFontMetricsF(f2)
            tw = fm.horizontalAdvance(note)
            th = fm.height()
            bx = center.x() + r + 6
            by = center.y() - th / 2
            nc = QColor(it.get("extra", {}).get("note_color") or it["color"])
            nc.setAlpha(it.get("alpha", 255))
            p.setPen(QPen(nc))
            p.setBrush(Qt.NoBrush)
            p.drawText(QRectF(bx, by, tw + 4, th), Qt.AlignLeft | Qt.AlignVCenter, note)
        return

    if k == "mosaic":
        if len(pts) < 2:
            return
        r = QRectF(pts[0], pts[-1]).normalized()
        pixelate(p, base, r, dpr, MOSAIC_BLOCK)
        return

    if k in ("automosaic", "mosaic_auto"):
        boxes = it.get("extra", {}).get("boxes", [])
        for b in boxes:
            pixelate(p, base, QRectF(b), dpr, MOSAIC_BLOCK)
        return

    if k == "retype":
        extra = it.get("extra", {})
        patch = extra.get("patch")
        rect = extra.get("rect")
        if patch is None or rect is None:
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.drawImage(QRectF(rect), patch)
        return

    if k == "watermark":
        text = it.get("text", "")
        if not text:
            return
        f = QFont("Microsoft YaHei UI")
        f.setPixelSize(int(it.get("size", 18)))
        p.setFont(f)
        c = QColor(it["color"])
        c.setAlpha(int(92 * it.get("alpha", 255) / 255))
        p.setPen(QPen(c))
        rect = it.get("extra", {}).get("rect")
        if rect is None:
            return
        step_x = max(80, int(it.get("size", 16) * len(text) * 0.9))
        step_y = max(60, int(it.get("size", 16) * 3.2))
        p.save()
        p.setClipRect(rect)
        y = rect.top()
        while y < rect.bottom() + step_y:
            x = rect.left()
            while x < rect.right() + step_x:
                p.drawText(QPointF(x, y), text)
                x += step_x
            y += step_y
        p.restore()
        return
