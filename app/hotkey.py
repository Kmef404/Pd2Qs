import ctypes
import threading
from ctypes import wintypes

from PySide6.QtCore import QObject, Signal

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

VK_NAMES = {
    "PRINTSCREEN": 0x2C, "PRTSC": 0x2C, "SCROLLLOCK": 0x91, "PAUSE": 0x13,
    "INSERT": 0x2D, "INS": 0x2D, "DELETE": 0x2E, "DEL": 0x2E,
    "HOME": 0x24, "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22,
    "LEFT": 0x25, "UP": 0x26, "RIGHT": 0x27, "DOWN": 0x28,
    "SPACE": 0x20, "ENTER": 0x0D, "RETURN": 0x0D, "TAB": 0x09,
    "ESC": 0x1B, "ESCAPE": 0x1B, "BACKSPACE": 0x08,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC,
    ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF,
}

MOD_NAMES = {
    "CTRL": MOD_CONTROL, "CONTROL": MOD_CONTROL, "ALT": MOD_ALT,
    "SHIFT": MOD_SHIFT, "WIN": MOD_WIN, "META": MOD_WIN, "SUPER": MOD_WIN,
}

DISPLAY = {MOD_CONTROL: "Ctrl", MOD_ALT: "Alt", MOD_SHIFT: "Shift", MOD_WIN: "Win"}


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", wintypes.POINT),
    ]


def parse_sequence(seq):
    if not seq:
        return 0, 0
    parts = [p.strip().upper() for p in str(seq).replace("-", "+").split("+") if p.strip()]
    mods = 0
    key = None
    for p in parts:
        if p in MOD_NAMES:
            mods |= MOD_NAMES[p]
        else:
            key = p
    if key is None:
        return 0, 0
    vk = 0
    if len(key) == 1 and key.isalnum():
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        vk = 0x70 + int(key[1:]) - 1
    elif key.startswith("NUM") and key[3:].isdigit():
        vk = 0x60 + int(key[3:])
    elif key in VK_NAMES:
        vk = VK_NAMES[key]
    else:
        return 0, 0
    return mods, vk


def format_sequence(seq):
    mods, vk = parse_sequence(seq)
    if not vk:
        return str(seq or "")
    names = []
    for bit in (MOD_CONTROL, MOD_ALT, MOD_SHIFT, MOD_WIN):
        if mods & bit:
            names.append(DISPLAY[bit])
    if 0x41 <= vk <= 0x5A:
        names.append(chr(vk))
    elif 0x30 <= vk <= 0x39:
        names.append(chr(vk))
    elif 0x70 <= vk <= 0x87:
        names.append("F%d" % (vk - 0x70 + 1))
    else:
        label = None
        for k, v in VK_NAMES.items():
            if v == vk and len(k) > 2:
                label = k.title()
                break
        names.append(label or ("VK_%02X" % vk))
    return "+".join(names)


class HotkeyManager(QObject):
    triggered = Signal(str)
    failed = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread = None
        self._tid = 0
        self._seq_map = {}

    def start(self, mapping):
        self.stop()
        if not mapping:
            return
        self._thread = threading.Thread(target=self._run, args=(dict(mapping),), daemon=True)
        self._thread.start()

    def _run(self, mapping):
        self._tid = int(kernel32.GetCurrentThreadId())
        table = {}
        failed = []
        hid = 0x4200
        for name, seq in mapping.items():
            mods, vk = parse_sequence(seq)
            if not vk:
                failed.append(str(seq))
                continue
            if user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                table[hid] = name
                self._seq_map[name] = hid
            else:
                failed.append(str(seq))
            hid += 1
        if failed:
            self.failed.emit(failed)
        msg = MSG()
        while True:
            ret = int(user32.GetMessageW(ctypes.byref(msg), None, 0, 0))
            if ret <= 0:
                break
            if msg.message == WM_HOTKEY:
                name = table.get(int(msg.wParam))
                if name:
                    self.triggered.emit(name)
        for h in table:
            user32.UnregisterHotKey(None, h)
        self._seq_map.clear()

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            self._tid = 0

    def unregister_all(self):
        self.stop()
