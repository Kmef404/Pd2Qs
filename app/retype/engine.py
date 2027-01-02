import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtGui import QImage

FONT_DIR = os.path.join(os.environ.get("WINDIR") or r"C:\Windows", "Fonts")

FONTS = [
    ("msyh", "微软雅黑", ("msyh.ttc", "msyhbd.ttc")),
    ("simhei", "黑体", ("simhei.ttf", "simhei.ttf")),
    ("simsun", "宋体", ("simsun.ttc", "simsun.ttc")),
    ("simkai", "楷体", ("simkai.ttf", "simkai.ttf")),
    ("simfang", "仿宋", ("simfang.ttf", "simfang.ttf")),
    ("deng", "等线", ("Deng.ttf", "Dengb.ttf")),
    ("consola", "Consolas", ("consola.ttf", "consolab.ttf")),
]

_FONTS = {}


def font_choices():
    out = []
    for key, label, pair in FONTS:
        if os.path.exists(os.path.join(FONT_DIR, pair[0])):
            out.append((key, label))
    return out or [("msyh", "微软雅黑")]


def font_files(key, bold=False):
    for k, _label, pair in FONTS:
        if k == key:
            name = pair[1] if bold else pair[0]
            path = os.path.join(FONT_DIR, name)
            if os.path.exists(path):
                return path, False
            path = os.path.join(FONT_DIR, pair[0])
            if os.path.exists(path):
                return path, bool(bold)
            break
    return os.path.join(FONT_DIR, "msyh.ttc"), bool(bold)


def _font(path, size):
    key = (path, size)
    font = _FONTS.get(key)
    if font is None:
        try:
            font = ImageFont.truetype(path, size, index=0)
        except Exception:
            font = ImageFont.load_default()
        _FONTS[key] = font
    return font


def qimg_rgb(img):
    im = img.convertToFormat(QImage.Format_RGBA8888)
    w, h = im.width(), im.height()
    bpl = im.bytesPerLine()
    buf = bytes(im.constBits())
    arr = np.frombuffer(buf, dtype=np.uint8).reshape((h, bpl // 4, 4))
    return np.ascontiguousarray(arr[:, :w, :3])


def rgb_qimg(arr):
    a = np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))
    h, w = a.shape[:2]
    img = QImage(a.data, w, h, 3 * w, QImage.Format_RGB888)
    return img.copy()


def parse_color(text):
    s = (text or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return (0, 0, 0)
    try:
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except Exception:
        return (0, 0, 0)


def to_hex(rgb):
    return "#%02X%02X%02X" % tuple(int(max(0, min(255, v))) for v in rgb)


def _dilate(mask, r=1):
    if r <= 0:
        return mask.copy()
    h, w = mask.shape
    p = np.pad(mask, r, mode="edge")
    out = np.zeros((h, w), bool)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            out |= p[dy:dy + h, dx:dx + w]
    return out


def _blur(mask, r=1):
    h, w = mask.shape
    src = mask.astype(np.float32)
    if r <= 0:
        return src
    p = np.pad(src, r, mode="edge")
    acc = np.zeros((h, w), np.float32)
    n = 0
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            acc += p[dy:dy + h, dx:dx + w]
            n += 1
    return acc / float(max(1, n))


def _shrink_mask(mask, shrink=1):
    if shrink <= 0:
        return mask
    from PIL import ImageFilter

    k = int(shrink) * 2 + 1
    img = Image.fromarray((mask.astype(np.uint8)) * 255)
    img = img.filter(ImageFilter.MinFilter(k))
    return np.array(img) > 127


def _grow_mask(mask, grow=0):
    if grow <= 0:
        return mask
    from PIL import ImageFilter

    k = int(grow) * 2 + 1
    img = Image.fromarray((mask.astype(np.uint8)) * 255)
    img = img.filter(ImageFilter.MaxFilter(k))
    return np.array(img) > 127


def shape_mask(w, h, rect, shape="rect", lasso=None, grow=0):
    img = Image.new("L", (max(1, w), max(1, h)), 0)
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = [int(round(v)) for v in rect]
    x1 = max(x0 + 1, x1)
    y1 = max(y0 + 1, y1)
    if shape == "ellipse":
        d.ellipse([x0, y0, x1 - 1, y1 - 1], fill=255)
    elif shape == "round":
        r = max(2, int(min(x1 - x0, y1 - y0) * 0.18))
        d.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=r, fill=255)
    elif shape == "lasso" and lasso and len(lasso) >= 3:
        d.polygon([(float(p[0]), float(p[1])) for p in lasso], fill=255)
    else:
        d.rectangle([x0, y0, x1 - 1, y1 - 1], fill=255)
    mask = np.array(img) > 127
    return _grow_mask(mask, grow)


def layout_text(text, font_key="msyh", size=24, bold=False, tracking=0.0, max_w=0.0):
    path, faux = font_files(font_key, bold)
    font = _font(path, max(6, int(round(size))))
    track_px = float(tracking) * max(6, int(round(size)))
    out = []
    for para in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not para:
            out.append("")
            continue
        cur = ""
        cur_w = 0.0
        brk = -1
        for ch in para:
            cw = font.getlength(ch) + track_px
            if cur and max_w > 4 and cur_w + cw > max_w:
                if brk > 0:
                    out.append(cur[:brk].rstrip())
                    cur = cur[brk:].lstrip()
                    brk = -1
                else:
                    out.append(cur)
                    cur = ""
                cur_w = sum(font.getlength(c) + track_px for c in cur)
            cur += ch
            cur_w += cw
            if ch == " ":
                brk = len(cur)
        out.append(cur.rstrip())
    while len(out) > 1 and not out[-1]:
        out.pop()
    return out or [""]


def _interp(win, mask, axis):
    if axis == 1:
        img = win
        mk = mask
    else:
        img = win.transpose(1, 0, 2)
        mk = mask.T
    h, w = mk.shape
    res = img.copy()
    valid = np.zeros((h, w), bool)
    idx = np.arange(w, dtype=np.float32)
    for y in range(h):
        row = mk[y]
        if not row.any():
            continue
        keep = ~row
        if not keep.any():
            continue
        vx = idx[keep]
        valid[y] = row
        for c in range(3):
            res[y, :, c] = np.interp(idx, vx, img[y, keep, c])
    if axis == 0:
        res = res.transpose(1, 0, 2)
        valid = valid.T
    return res, valid


def _edge_fill(win, mask):
    h, w = mask.shape
    img = win.astype(np.float32)
    known = ~mask
    if not known.any():
        return np.zeros_like(img)
    big = 1e5

    up_v = img.copy()
    up_d = np.where(known, 0.0, big).astype(np.float32)
    for y in range(1, h):
        rk = known[y]
        mk = ~rk
        up_v[y, mk] = up_v[y - 1, mk]
        up_d[y, mk] = up_d[y - 1, mk] + 1.0
        up_d[y, rk] = 0.0

    dn_v = img.copy()
    dn_d = np.where(known, 0.0, big).astype(np.float32)
    for y in range(h - 2, -1, -1):
        rk = known[y]
        mk = ~rk
        dn_v[y, mk] = dn_v[y + 1, mk]
        dn_d[y, mk] = dn_d[y + 1, mk] + 1.0
        dn_d[y, rk] = 0.0

    lf_v = img.copy()
    lf_d = np.where(known, 0.0, big).astype(np.float32)
    for x in range(1, w):
        ck = known[:, x]
        mk = ~ck
        lf_v[mk, x] = lf_v[mk, x - 1]
        lf_d[mk, x] = lf_d[mk, x - 1] + 1.0
        lf_d[ck, x] = 0.0

    rt_v = img.copy()
    rt_d = np.where(known, 0.0, big).astype(np.float32)
    for x in range(w - 2, -1, -1):
        ck = known[:, x]
        mk = ~ck
        rt_v[mk, x] = rt_v[mk, x + 1]
        rt_d[mk, x] = rt_d[mk, x + 1] + 1.0
        rt_d[ck, x] = 0.0

    def merged(a, da, b, db):
        s = da + db
        ok = (s < big) & (s > 0)
        sf = np.where(ok, s, 1.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            val = (np.where(ok, db, 0.0)[..., None] * a + np.where(ok, da, 0.0)[..., None] * b) / sf[
                ..., None
            ]
            wgt = np.where(ok, 1.0 / sf, 0.0)
        val = np.where(ok[..., None], val, 0.0)
        return val, ok, wgt

    vv, okv, wv = merged(up_v, up_d, dn_v, dn_d)
    hv, okh, wh = merged(lf_v, lf_d, rt_v, rt_d)
    tot = wv + wh
    use_v = mask & okv & (wh <= 0)
    use_h = mask & okh & (wv <= 0)
    both = mask & okv & okh & (tot > 0)
    out = img.copy()
    out[use_v] = vv[use_v]
    out[use_h] = hv[use_h]
    if both.any():
        t = np.where(both, tot, 1.0)[..., None]
        out[both] = ((vv * wv[..., None] + hv * wh[..., None]) / t)[both]
    rest = mask & ~okv & ~okh
    if rest.any():
        out[rest] = np.median(img[known], axis=0)
    return out


def _relax(filled, mask, iters=None, band=6):
    if not mask.any():
        return filled
    band_mask = mask & ~_shrink_mask(mask, max(1, int(band)))
    if not band_mask.any():
        band_mask = mask
    ys, xs = np.nonzero(band_mask)
    y0 = max(0, int(ys.min()) - 5)
    y1 = min(mask.shape[0], int(ys.max()) + 6)
    x0 = max(0, int(xs.min()) - 5)
    x1 = min(mask.shape[1], int(xs.max()) + 6)
    sub = filled[y0:y1, x0:x1].copy()
    m = band_mask[y0:y1, x0:x1]
    if sub.shape[0] < 3 or sub.shape[1] < 3:
        return filled
    if iters is None:
        iters = int(max(16, min(40, 9.0e5 / max(1.0, float(band_mask.sum())))))
    for _ in range(max(2, int(iters))):
        nb = (
            np.roll(sub, 1, 0) + np.roll(sub, -1, 0) + np.roll(sub, 1, 1) + np.roll(sub, -1, 1)
        ) * 0.25
        sub[m] = nb[m]
    out = filled.copy()
    out[y0:y1, x0:x1] = sub
    return out


def _fill(win, mask, hard=False):
    h, w = mask.shape
    out = win.copy()
    if not mask.any():
        return out
    md = _dilate(mask, 3)
    ring = out[~md]
    filled = None
    if ring.shape[0] >= 40:
        med = np.median(ring, axis=0)
        dev = np.abs(ring - med).max(axis=1)
        sel = dev <= 10
        if float(sel.mean()) >= 0.88 and float(ring[sel].std(axis=0).max()) <= 4.5:
            filled = np.empty_like(out)
            filled[:] = med
    if filled is None:
        filled = _relax(_edge_fill(out, md), md)
    if hard:
        out[md] = filled[md]
        return out
    a = _blur(md.astype(np.float32), 1)[..., None]
    return out * (1.0 - a) + filled * a


def render_text_layer(text, font_key="msyh", size=24, color=(0, 0, 0), bold=False,
                      tracking=0.0, align="left"):
    path, faux = font_files(font_key, bold)
    size = max(6, int(round(size)))
    font = _font(path, size)
    stroke = max(1, int(round(size * 0.03))) if faux else 0
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not "".join(lines).strip():
        return None
    track_px = float(tracking) * size
    widths = []
    for line in lines:
        widths.append(sum(font.getlength(ch) for ch in line) + track_px * max(0, len(line) - 1))
    maxw = max(widths) if widths else 0.0
    asc, desc = font.getmetrics()
    lh = (asc + desc) * 1.02
    pad = size
    cw = int(max(8, maxw + 2 * pad + 2 * stroke + 6))
    chh = int(max(8, lh * len(lines) + 2 * pad + 2 * stroke + 6))
    canvas = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    fill = tuple(int(v) for v in color) + (255,)
    for i, line in enumerate(lines):
        if align == "center":
            x = pad + (maxw - widths[i]) / 2.0
        elif align == "right":
            x = pad + (maxw - widths[i])
        else:
            x = pad
        y = pad + i * lh
        for ch in line:
            if not ch.isspace():
                d.text((x, y), ch, font=font, fill=fill, stroke_width=stroke, stroke_fill=fill)
            x += font.getlength(ch) + track_px
    bb = canvas.getbbox()
    if bb is None:
        return None
    return canvas.crop(bb)


def analyze_region(rgb, rect):
    h, w = rgb.shape[:2]
    x0 = max(0, int(rect[0]))
    y0 = max(0, int(rect[1]))
    x1 = min(w, int(rect[2]))
    y1 = min(h, int(rect[3]))
    if x1 - x0 < 3 or y1 - y0 < 3:
        return {}
    sub = rgb[y0:y1, x0:x1].astype(np.float32)
    bh, bw = sub.shape[:2]
    b = max(1, min(3, bh // 6, bw // 6))
    ring = np.concatenate([
        sub[0:b, :, :].reshape(-1, 3),
        sub[bh - b:, :, :].reshape(-1, 3),
        sub[:, 0:b, :].reshape(-1, 3),
        sub[:, bw - b:, :].reshape(-1, 3),
    ])
    bg = np.median(ring, axis=0)
    diff = np.abs(sub - bg).max(axis=2)
    ink = diff > 26
    if int(ink.sum()) < 12:
        return {
            "bg": to_hex(bg),
            "ink_box": None,
            "size_px": int(max(6, round((y1 - y0) * 0.78))),
            "color": "#333333",
            "bold": False,
            "density": 0.0,
            "ink_w": x1 - x0,
        }
    ys, xs = np.nonzero(ink)
    ix0, ix1 = x0 + int(xs.min()), x0 + int(xs.max()) + 1
    iy0, iy1 = y0 + int(ys.min()), y0 + int(ys.max()) + 1
    dev = diff[ink]
    thr = float(np.percentile(dev, 72))
    strong = ink & (diff >= thr)
    core = _shrink_mask(ink, 1)
    if int(core.sum()) >= 6:
        col = np.median(sub[core], axis=0)
    else:
        col = np.median(sub[strong], axis=0)
    ih = max(1, iy1 - iy0)
    iw = max(1, ix1 - ix0)
    density = float(ink.sum()) / float(ih * iw)
    rows_ink = ink.any(axis=1)
    bands = []
    start = None
    for yy in range(bh):
        if rows_ink[yy] and start is None:
            start = yy
        elif not rows_ink[yy] and start is not None:
            if yy - start >= 3:
                bands.append((start, yy))
            start = None
    if start is not None and bh - start >= 3:
        bands.append((start, bh))
    lines_n = max(1, len(bands))
    heights = [float(b1 - b0) for b0, b1 in bands]
    line_h = float(np.median(heights)) if heights else float(ih)
    return {
        "bg": to_hex(bg),
        "ink_box": (ix0, iy0, ix1, iy1),
        "size_px": int(max(6, round(max(1.0, line_h) / 0.97))),
        "color": to_hex(col),
        "bold": density > 0.555,
        "density": density,
        "ink_w": iw,
        "lines": lines_n,
    }


def _norm_mask(mask, hh=56, ww=160):
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return None
    sub = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    img = Image.fromarray((sub.astype(np.uint8)) * 255)
    img = img.resize((ww, hh), Image.LANCZOS)
    return np.array(img) > 96


def _iou(a, b):
    if a is None or b is None:
        return 0.0
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    if union <= 0:
        return 0.0
    return float(inter) / float(union)


_CJK_CACHE = {}


def _cjk_capable(key):
    if key in _CJK_CACHE:
        return _CJK_CACHE[key]
    ok = False
    try:
        m1 = render_text_layer("中", key, 40, (0, 0, 0), False, 0.0, "left")
        m2 = render_text_layer("田", key, 40, (0, 0, 0), False, 0.0, "left")
        a = _norm_mask(np.array(m1)[..., 3] > 60)
        b = _norm_mask(np.array(m2)[..., 3] > 60)
        ok = bool(a is not None and b is not None and _iou(a, b) < 0.92)
    except Exception:
        ok = False
    _CJK_CACHE[key] = ok
    return ok


def _has_cjk(text):
    for ch in text or "":
        if "\u4e00" <= ch <= "\u9fff":
            return True
    return False


def match_font(rgb, rect, text):
    t = (text or "").strip()
    if not t:
        return None
    h, w = rgb.shape[:2]
    x0 = max(0, int(rect[0]))
    y0 = max(0, int(rect[1]))
    x1 = min(w, int(rect[2]))
    y1 = min(h, int(rect[3]))
    if x1 - x0 < 6 or y1 - y0 < 6:
        return None
    sub = rgb[y0:y1, x0:x1].astype(np.float32)
    bh, bw = sub.shape[:2]
    b = max(1, min(3, bh // 8, bw // 8))
    ring = np.concatenate([
        sub[0:b, :, :].reshape(-1, 3),
        sub[bh - b:, :, :].reshape(-1, 3),
        sub[:, 0:b, :].reshape(-1, 3),
        sub[:, bw - b:, :].reshape(-1, 3),
    ])
    bg = np.median(ring, axis=0)
    diff = np.abs(sub - bg).max(axis=2)
    ink = diff > 26
    if int(ink.sum()) < 40:
        return None
    target = _norm_mask(ink)
    if target is None:
        return None
    first = t.split("\n")[0].strip() or t.strip()
    size = max(8, int(round(float(y1 - y0) / max(1, len(t.split("\n"))) * 0.98)))
    sizes = []
    for k in (1.0, 0.9, 1.08, 0.82, 1.16):
        v = max(8, int(round(size * k)))
        if v not in sizes:
            sizes.append(v)
    best = None
    best_reg = None
    need_cjk = _has_cjk(first)
    for key, _label in font_choices():
        if need_cjk and not _cjk_capable(key):
            continue
        for bold in (False, True):
            for sz in sizes:
                try:
                    layer = render_text_layer(first, key, sz, (0, 0, 0), bold, 0.0, "left")
                except Exception:
                    layer = None
                if layer is None:
                    continue
                cand = _norm_mask(np.array(layer)[..., 3] > 60)
                score = _iou(target, cand)
                if best is None or score > best[0]:
                    best = (score, key, bold)
                if not bold and (best_reg is None or score > best_reg[0]):
                    best_reg = (score, key)
    if best is None:
        return None
    font_key = best[1]
    use_bold = bool(best[2])
    if use_bold and best_reg is not None and best[0] < best_reg[0] + 0.04:
        font_key = best_reg[1]
        use_bold = False
    return {"font": font_key, "bold": use_bold, "score": float(max(best[0], best_reg[0] if best_reg else 0.0))}


def ink_area(win, box, thr=26):
    h, w = win.shape[:2]
    x0 = max(0, int(box[0]))
    y0 = max(0, int(box[1]))
    x1 = min(w, int(box[2]))
    y1 = min(h, int(box[3]))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None, 0.0
    sub = win[y0:y1, x0:x1].astype(np.float32)
    bh, bw = sub.shape[:2]
    b = max(1, min(3, bh // 8, bw // 8))
    ring = np.concatenate([
        sub[0:b, :, :].reshape(-1, 3),
        sub[bh - b:, :, :].reshape(-1, 3),
        sub[:, 0:b, :].reshape(-1, 3),
        sub[:, bw - b:, :].reshape(-1, 3),
    ])
    bg = np.median(ring, axis=0)
    diff = np.abs(sub - bg).max(axis=2)
    ink = diff > thr
    ratio = float(ink.sum()) / float(bh * bw)
    return ink, ratio


def _ink_of(layer):
    if layer is None:
        return None
    m = np.array(layer)[..., 3]
    ys, xs = np.nonzero(m > 24)
    if ys.size == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())


def _native_size(text, key, bold, tracking, target_h, target_w, align):
    guess = max(6, int(round(float(target_h))))
    best = None
    for sz in range(max(6, guess - 4), guess + 6):
        layer = render_text_layer(text, key, sz, (0, 0, 0), bold, tracking, align)
        ib = _ink_of(layer)
        if ib is None:
            continue
        h = ib[3] - ib[1] + 1
        w = ib[2] - ib[0] + 1
        cost = abs(h - target_h) * 3.0 + abs(w - target_w) * 0.2
        if best is None or cost < best[0]:
            best = (cost, sz)
    return best[1] if best else guess


def _draw_text(base, target, text, params, win_size):
    text = (text or "").strip("\n")
    if not text.strip():
        return base
    tx0, ty0, tx1, ty1 = target
    tw = max(4, tx1 - tx0)
    th = max(4, ty1 - ty0)
    font_key = params.get("font") or "msyh"
    color = parse_color(params.get("color") or "#000000")
    bold = bool(params.get("bold"))
    tracking = float(params.get("tracking") or 0.0)
    align = params.get("align") or "left"
    anchor = params.get("anchor") or "center"
    wrap_w = float(params.get("wrap_w") or 0.0)
    size_px = int(params.get("size_px") or 0)
    lines = text.split("\n")
    auto = size_px <= 0
    if auto:
        size_px = max(6, int(round(th / float(max(1, len(lines))))))
    if wrap_w > 8:
        lines = layout_text(text, font_key, size_px, bold, tracking, wrap_w)
        if not "\n".join(lines).strip():
            return base
    W, H = win_size
    dx = float(params.get("dx") or 0)
    dy = float(params.get("dy") or 0)
    ink_h = float(params.get("ink_h") or 0)
    ref_h = ink_h if ink_h > 4 else float(th)
    single = len(lines) == 1 and wrap_w <= 8
    if single:
        size_px = _native_size("\n".join(lines), font_key, bold, tracking, int(round(ref_h)), int(round(tw)), align)
        layer = render_text_layer("\n".join(lines), font_key, size_px, color, bold, tracking, align)
        if layer is None:
            return base
        ib = _ink_of(layer)
        if ib is None:
            return base
        pad = 2
        cx0 = max(0, ib[0] - pad)
        cy0 = max(0, ib[1] - pad)
        cx1 = min(layer.width, ib[2] + 1 + pad)
        cy1 = min(layer.height, ib[3] + 1 + pad)
        px = int(round(tx0 - (ib[0] - cx0) + dx))
        py = int(round(ty0 - (ib[1] - cy0) + dy))
        layer = layer.crop((cx0, cy0, cx1, cy1))
    else:
        if auto:
            size_px = _native_size("\n".join(lines), font_key, bold, tracking, int(round(ref_h / max(1, len(lines)))), int(round(tw)), align)
        layer = render_text_layer("\n".join(lines), font_key, size_px, color, bold, tracking, align)
        if layer is None:
            return base
        lw0 = layer.width
        lh0 = layer.height
        if lh0 > ref_h * 1.02 and ref_h > 4:
            sc = ref_h / float(lh0)
            layer = layer.resize((max(1, int(round(lw0 * sc))), max(1, int(round(lh0 * sc)))), Image.LANCZOS)
        if layer.width > max(4, W - 2):
            sc = (W - 2) / float(max(1, layer.width))
            layer = layer.resize((max(1, int(round(layer.width * sc))), max(1, int(round(layer.height * sc)))), Image.LANCZOS)
        lw, lh = layer.size
        if align == "center":
            px = tx0 + (tw - lw) / 2.0
        elif align == "right":
            px = tx1 - lw
        else:
            px = tx0
        if anchor == "bottom":
            py = ty1 - lh
        elif anchor == "top":
            py = ty0
        else:
            py = ty0 + (th - lh) / 2.0
        px = int(round(px + dx))
        py = int(round(py + dy))
    lw, lh = layer.size
    canvas = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).convert("RGBA")
    if px < 0:
        layer = layer.crop((-px, 0, lw, lh))
        lw = layer.width
        px = 0
    if py < 0:
        layer = layer.crop((0, -py, lw, lh))
        lh = layer.height
        py = 0
    if px + lw > canvas.width:
        lw = canvas.width - px
        layer = layer.crop((0, 0, max(1, lw), layer.height))
    if py + lh > canvas.height:
        lh = canvas.height - py
        layer = layer.crop((0, 0, layer.width, max(1, lh)))
    if layer.width < 1 or layer.height < 1:
        return base
    canvas.alpha_composite(layer, (px, py))
    return np.asarray(canvas.convert("RGB")).astype(np.float32)


def line_box(rgb, rect, grow=0.45):
    h, w = rgb.shape[:2]
    x0 = max(0, int(rect[0]))
    y0 = max(0, int(rect[1]))
    x1 = min(w, int(rect[2]))
    y1 = min(h, int(rect[3]))
    if x1 - x0 < 4 or y1 - y0 < 3:
        return (x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))
    ch = max(2, y1 - y0)
    gy = int(round(ch * grow))
    sx0 = max(0, x0 - 4)
    sx1 = min(w, x1 + 4)
    gy0 = max(0, y0 - gy)
    gy1 = min(h, y1 + gy)
    sub = rgb[gy0:gy1, sx0:sx1].astype(np.float32)
    bh, bw = sub.shape[:2]
    if bh < 4 or bw < 4:
        return (x0, y0, x1, y1)
    b = max(1, min(3, bh // 8, bw // 8))
    ring = np.concatenate([
        sub[0:b, :, :].reshape(-1, 3),
        sub[bh - b:, :, :].reshape(-1, 3),
        sub[:, 0:b, :].reshape(-1, 3),
        sub[:, bw - b:, :].reshape(-1, 3),
    ])
    bg = np.median(ring, axis=0)
    ink = np.abs(sub - bg).max(axis=2) > 22
    if not ink.any():
        return (x0, y0, x1, y1)
    rows = ink.any(axis=1)
    cy = max(0, min(bh - 1, (y0 + y1) // 2 - gy0))
    if not rows[cy]:
        idx = np.flatnonzero(rows)
        if idx.size == 0:
            return (x0, y0, x1, y1)
        cy = int(idx[int(np.argmin(np.abs(idx - cy)))])
    a = cy
    while a > 0 and rows[a - 1]:
        a -= 1
    e = cy
    while e + 1 < bh and rows[e + 1]:
        e += 1
    band = ink[a:e + 1]
    cols = band.any(axis=0)
    if not cols.any():
        return (x0, y0, x1, y1)
    cidx = np.flatnonzero(cols)
    nx0 = sx0 + int(cidx.min())
    nx1 = sx0 + int(cidx.max()) + 1
    ny0 = gy0 + a
    ny1 = gy0 + e + 1
    nx0 = max(0, min(nx0, x1))
    return (nx0, ny0, max(nx0 + 1, min(w, nx1)), max(ny0 + 1, min(h, ny1)))


def _match_weight(out, base, orig, target, params):
    col = np.array(parse_color(params.get("color") or "#000000"), dtype=np.float32)
    h, w = out.shape[:2]
    x0 = max(0, int(target[0]))
    y0 = max(0, int(target[1]))
    x1 = min(w, int(target[2]))
    y1 = min(h, int(target[3]))
    if x1 - x0 < 4 or y1 - y0 < 4:
        return out
    b = base[y0:y1, x0:x1].astype(np.float32)
    o = orig[y0:y1, x0:x1].astype(np.float32)
    n = out[y0:y1, x0:x1]
    bg = np.median(b.reshape(-1, 3), axis=0)
    denom = float(max(1.0, float(np.abs(col - bg).max())))
    a_orig = float(np.clip(np.abs(o - bg).max(axis=2) / denom, 0.0, 1.0).mean())
    dn = np.abs(n - b).max(axis=2)
    a_new = float(np.clip(dn / denom, 0.0, 1.0).mean())
    if a_new < 0.01 or a_orig < 0.01:
        return out
    gain = float(np.clip(a_orig / a_new, 0.84, 1.18))
    if abs(gain - 1.0) < 0.03:
        return out
    sel = (dn > 1.0)[:, :, None]
    out[y0:y1, x0:x1] = np.where(sel, b + (n - b) * gain, n)
    return out


def _match_grain(out, win, mask):
    try:
        a = win
        b = np.zeros_like(a)
        b[1:-1, 1:-1] = (
            a[:-2, :-2] + a[:-2, 1:-1] + a[:-2, 2:]
            + a[1:-1, :-2] + a[1:-1, 1:-1] + a[1:-1, 2:]
            + a[2:, :-2] + a[2:, 1:-1] + a[2:, 2:]
        ) / 9.0
        resid = a[1:-1, 1:-1] - b[1:-1, 1:-1]
        sel = ~mask[1:-1, 1:-1]
        if sel.sum() < 60:
            return out
        sd = float(np.std(resid[sel]))
        if sd < 1.4:
            return out
        sd = min(sd, 11.0)
        noise = np.random.normal(0.0, sd * 0.85, out.shape).astype(np.float32)
        return out + noise
    except Exception:
        return out


def make_patch(rgb, rect, shape="rect", lasso=None, text="", params=None, ink_box=None, hard=False,
               grow=0, place=None, wrap_w=None):
    params = dict(params or {})
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = [int(round(v)) for v in rect]
    x0 = max(0, min(w - 2, x0))
    y0 = max(0, min(h - 2, y0))
    x1 = max(x0 + 1, min(w, x1))
    y1 = max(y0 + 1, min(h, y1))
    pad = int(max(6, min(30, 0.12 * max(x1 - x0, y1 - y0))))
    ax0, ay0, ax1, ay1 = x0 - pad, y0 - pad, x1 + pad + int((x1 - x0) * 0.55) + pad, y1 + pad
    ib = None
    if ink_box:
        ix0, iy0, ix1, iy1 = [int(round(v)) for v in ink_box]
        if ix0 < x1 + pad * 2 and ix1 > x0 - pad * 2 and iy0 < y1 + pad * 2 and iy1 > y0 - pad * 2:
            ib = (ix0, iy0, ix1, iy1)
            ax0 = min(ax0, ix0 - 2)
            ay0 = min(ay0, iy0 - 2)
            ax1 = max(ax1, ix1 + 2)
            ay1 = max(ay1, iy1 + 2)
    pb = None
    if place:
        pb = [int(round(v)) for v in place]
        pb[2] = max(pb[0] + 2, pb[2])
        pb[3] = max(pb[1] + 2, pb[3])
        ax0 = min(ax0, pb[0] - 2)
        ay0 = min(ay0, pb[1] - 2)
        ax1 = max(ax1, pb[2] + 2)
        ay1 = max(ay1, pb[3] + 2)
    wx0, wy0 = max(0, ax0), max(0, ay0)
    wx1, wy1 = min(w, ax1), min(h, max(ay1, ay0 + 2))
    win = rgb[wy0:wy1, wx0:wx1].astype(np.float32)
    sub = (x0 - wx0, y0 - wy0, x1 - wx0, y1 - wy0)
    lasso_local = None
    if lasso:
        lasso_local = [(float(p[0]) - wx0, float(p[1]) - wy0) for p in lasso]
    mask = shape_mask(wx1 - wx0, wy1 - wy0, sub, shape, lasso_local, grow)
    erase = mask
    tight = None
    if ib is not None and not lasso:
        mx0 = max(0, int(ib[0]) - wx0 - 1)
        my0 = max(0, int(ib[1]) - wy0 - 1)
        mx1 = min(wx1 - wx0, int(ib[2]) - wx0 + 2)
        my1 = min(wy1 - wy0, int(ib[3]) - wy0 + 2)
        if mx1 - mx0 > 3 and my1 - my0 > 3:
            ink, ratio = ink_area(win, (mx0, my0, mx1, my1))
            if ink is not None and 0.004 <= ratio <= 0.72 and ink.sum() >= 12:
                spot = np.zeros(mask.shape, bool)
                spot[my0:my1, mx0:mx1] = ink
                erase = mask & _grow_mask(spot, 2)
                if erase.sum() >= 12:
                    ys, xs = np.nonzero(ink)
                    tight = (
                        mx0 + int(xs.min()),
                        my0 + int(ys.min()),
                        mx0 + int(xs.max()) + 1,
                        my0 + int(ys.max()) + 1,
                    )
                else:
                    erase = mask
            else:
                box = np.zeros(mask.shape, bool)
                box[my0:my1, mx0:mx1] = True
                erase = mask & box
    if tight is not None:
        params["ink_h"] = float(tight[3] - tight[1])
        params["ink_w"] = float(tight[2] - tight[0])
    filled = _fill(win, erase, hard)
    target = sub
    if ib is not None:
        target = (
            max(0, int(ib[0]) - wx0),
            max(0, int(ib[1]) - wy0),
            min(wx1 - wx0, int(ib[2]) - wx0),
            min(wy1 - wy0, int(ib[3]) - wy0),
        )
        if target[2] - target[0] < 4 or target[3] - target[1] < 4:
            target = sub
    if pb is not None:
        pt = (
            max(0, pb[0] - wx0),
            max(0, pb[1] - wy0),
            min(wx1 - wx0, pb[2] - wx0),
            min(wy1 - wy0, pb[3] - wy0),
        )
        if pt[2] - pt[0] >= 4 and pt[3] - pt[1] >= 4:
            target = pt
    elif tight is not None:
        target = (
            max(0, tight[0]),
            max(0, tight[1]),
            min(wx1 - wx0, tight[2]),
            min(wy1 - wy0, tight[3]),
        )
        if target[2] - target[0] < 4 or target[3] - target[1] < 4:
            target = sub
    if wrap_w:
        params["wrap_w"] = float(wrap_w)
    out = _draw_text(filled, target, text, params, (wx1 - wx0, wy1 - wy0))
    if (text or "").strip():
        try:
            out = _match_weight(out, filled, win, target, params)
        except Exception:
            pass
        try:
            out = _match_grain(out, win, erase)
        except Exception:
            pass
    return np.clip(out, 0, 255).astype(np.uint8), (wx0, wy0, wx1, wy1)
