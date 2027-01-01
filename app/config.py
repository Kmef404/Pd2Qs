import json
import os
import sys
from pathlib import Path

from .version_info import APP_VERSION, BUILD_SHA

APP_NAME = "Pd2QShot"
APP_TITLE = "Pd²Q摄"
LEGACY_NAME = "KkShot"

_OVERRIDE = None


def set_data_dir(path):
    global _OVERRIDE
    _OVERRIDE = Path(path)
    _OVERRIDE.mkdir(parents=True, exist_ok=True)


def _base_dir():
    return Path(os.environ.get("APPDATA") or str(Path.home()))


def _migrate():
    new = _base_dir() / APP_NAME
    if new.exists():
        return
    old = _base_dir() / LEGACY_NAME
    new.mkdir(parents=True, exist_ok=True)
    src = old / "config.json"
    if not src.exists():
        return
    try:
        raw = json.loads(src.read_text(encoding="utf-8"))
    except Exception:
        raw = {}
    for k in ("obs_path", "obs_port", "obs_password", "obs_exe", "record_mode"):
        raw.pop(k, None)
    pics = Path.home() / "Pictures" / LEGACY_NAME
    vids = Path.home() / "Videos" / LEGACY_NAME
    if "save_dir" not in raw and pics.is_dir():
        raw["save_dir"] = str(pics)
    if "record_dir" not in raw and vids.is_dir():
        raw["record_dir"] = str(vids)
    try:
        (new / "config.json").write_text(
            json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception:
        pass


def data_dir():
    if _OVERRIDE is not None:
        return _OVERRIDE
    p = _base_dir() / APP_NAME
    if not p.exists():
        _migrate()
    p.mkdir(parents=True, exist_ok=True)
    return p


def config_path():
    return data_dir() / "config.json"


def history_dir():
    p = data_dir() / "history"
    p.mkdir(parents=True, exist_ok=True)
    return p


def pin_dir():
    p = data_dir() / "pin"
    p.mkdir(parents=True, exist_ok=True)
    return p


def asset_path(name):
    if getattr(sys, "frozen", False):
        root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        root = Path(__file__).resolve().parent.parent
    return root / "assets" / name


def project_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent


DEFAULTS = {
    "hotkey_shot": "Ctrl+Alt+A",
    "hotkey_pin": "F3",
    "hotkey_record": "Ctrl+Alt+R",
    "hotkey_longshot": "Ctrl+Alt+L",
    "hotkey_ocr": "Ctrl+Alt+O",
    "hotkey_trans": "Ctrl+Alt+F",
    "hotkey_gif": "Ctrl+Alt+G",
    "hotkey_clear_pin": "Ctrl+Alt+X",
    "delay_shot": 0,
    "delay_record": 0,
    "delay_gif": 0,
    "gif_fps": 12,
    "gif_width": 800,
    "ball_enabled": True,
    "ball_top_style": "both",
    "ball_side": "",
    "ball_center": 0,
    "ball_pos": None,
    "save_dir": str(Path.home() / "Pictures" / APP_TITLE),
    "save_format": "png",
    "copy_after_save": True,
    "auto_window_detect": True,
    "magnifier": True,
    "magnifier_zoom": 8,
    "keep_history": 100,
    "watermark": "",
    "record_dir": str(Path.home() / "Videos" / APP_TITLE),
    "ffmpeg_path": "",
    "record_fps": 30,
    "record_quality": "high",
    "models_dir": "",
    "translate_to": "zh",
    "recent_cleared": 0,
    "close_to_tray": True,
    "save_ask": False,
    "line_width": 3,
    "font_size": 18,
    "color": "#FF3B30",
    "first_run": True,
    "auto_update": True,
    "update_api": "",
}


class Config:
    def __init__(self):
        self.data = dict(DEFAULTS)
        self.load()

    def load(self):
        p = config_path()
        if p.exists():
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                for k, v in raw.items():
                    self.data[k] = v
            except Exception:
                pass

    def save(self):
        try:
            config_path().write_text(
                json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass

    def __getitem__(self, key):
        return self.data.get(key, DEFAULTS.get(key))

    def __setitem__(self, key, value):
        self.data[key] = value
        self.save()

    def get(self, key, default=None):
        return self.data.get(key, DEFAULTS.get(key, default))

    def update(self, mapping):
        self.data.update(mapping)
        self.save()


CFG = Config()
