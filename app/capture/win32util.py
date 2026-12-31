import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

GA_ROOT = 2
GA_PARENT = 1
GW_HWNDNEXT = 2
GW_CHILD = 5
GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_VISIBLE = 0x10000000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
SW_SHOWNOACTIVATE = 4
DWMWA_CLOAKED = 14


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def get_cursor_pos():
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _rect_of(hwnd):
    r = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return None
    return (r.left, r.top, r.right - r.left, r.bottom - r.top)


def _class_of(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _title_of(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _exstyle(hwnd):
    return user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF


def _is_cloaked(hwnd):
    try:
        val = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd), ctypes.c_uint(DWMWA_CLOAKED),
            ctypes.byref(val), ctypes.sizeof(val))
        return bool(val.value)
    except Exception:
        return False


def _visible(hwnd):
    if not user32.IsWindowVisible(hwnd):
        return False
    ex = _exstyle(hwnd)
    if ex & WS_EX_TRANSPARENT:
        return False
    if _is_cloaked(hwnd):
        return False
    return True


def _contains(rect, x, y):
    l, t, w, h = rect
    return l <= x < l + w and t <= y < t + h


def top_window_at(x, y, exclude=()):
    hwnd = user32.GetTopWindow(None)
    guard = 0
    while hwnd and guard < 5000:
        guard += 1
        if hwnd in exclude:
            hwnd = user32.GetWindow(hwnd, GW_HWNDNEXT)
            continue
        if _visible(hwnd):
            r = _rect_of(hwnd)
            if r and r[2] > 0 and r[3] > 0 and _contains(r, x, y):
                return hwnd
        hwnd = user32.GetWindow(hwnd, GW_HWNDNEXT)
    return None


def deepest_child(hwnd, x, y, depth=0):
    if depth > 8:
        return hwnd
    pt = POINT(x, y)
    child = user32.ChildWindowFromPointEx(
        hwnd, pt, 0x0001 | 0x0002)
    if not child or child == hwnd:
        return hwnd
    r = _rect_of(child)
    if not r or r[2] < 8 or r[3] < 8:
        return hwnd
    if not _visible(child):
        return hwnd
    return deepest_child(child, x, y, depth + 1)


def window_at(x, y, exclude=()):
    root = top_window_at(x, y, exclude)
    if not root:
        return None
    cls = _class_of(root)
    if cls in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return None
    target = deepest_child(root, x, y)
    r = _rect_of(target)
    if not r or r[2] < 16 or r[3] < 16:
        target = root
        r = _rect_of(root)
    if not r:
        return None
    return {
        "hwnd": target,
        "root": root,
        "rect": r,
        "class": _class_of(target),
        "title": _title_of(root),
    }


def hide_from_capture(hwnd, flag):
    try:
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if flag:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)
        else:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_NOACTIVATE)
    except Exception:
        pass


def set_topmost(hwnd, on=True):
    try:
        user32.SetWindowPos(hwnd, -1 if on else -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
    except Exception:
        pass


def set_click_through(hwnd, on=True):
    if not hwnd:
        return
    try:
        ex = user32.GetWindowLongW(int(hwnd), GWL_EXSTYLE) & 0xFFFFFFFF
        if on:
            ex = ex | WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            ex = ex & ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(int(hwnd), GWL_EXSTYLE, ex)
        user32.SetWindowPos(int(hwnd), 0, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0020)
    except Exception:
        pass


def client_rect_screen(hwnd):
    r = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, r.right - r.left, r.bottom - r.top)


WM_MOUSEWHEEL = 0x020A
WM_VSCROLL = 0x0115
SB_LINEDOWN = 1
SB_LINEUP = 0

try:
    user32.PostMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostMessageW.restype = wintypes.BOOL
    user32.SendMessageW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.SendMessageW.restype = wintypes.LPARAM
except Exception:
    pass


def post_wheel(hwnd, x, y, delta):
    if not hwnd:
        return False
    try:
        wparam = ((delta & 0xFFFF) << 16) & 0xFFFFFFFF
        lparam = (((y & 0xFFFF) << 16) | (x & 0xFFFF)) & 0xFFFFFFFF
        user32.PostMessageW(wintypes.HWND(hwnd), WM_MOUSEWHEEL, wparam, lparam)
        return True
    except Exception:
        return False


def send_wheel(hwnd, x, y, delta):
    if not hwnd:
        return False
    try:
        wparam = ((delta & 0xFFFF) << 16) & 0xFFFFFFFF
        lparam = (((y & 0xFFFF) << 16) | (x & 0xFFFF)) & 0xFFFFFFFF
        user32.SendMessageW(wintypes.HWND(hwnd), WM_MOUSEWHEEL, wparam, lparam)
        return True
    except Exception:
        return False


def scroll_v(hwnd, code, times=1):
    if not hwnd:
        return False
    try:
        for _ in range(int(times)):
            user32.SendMessageW(wintypes.HWND(hwnd), WM_VSCROLL, code, 0)
        return True
    except Exception:
        return False

