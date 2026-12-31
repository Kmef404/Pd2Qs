import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "Pd2QShot"


def launch_command():
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return '"%s" --tray' % exe
    entry = Path(__file__).resolve().parent.parent / "main.py"
    return '"%s" "%s" --tray' % (exe, entry)


def is_enabled():
    try:
        import winreg
    except Exception:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except OSError:
        return False


def enable():
    try:
        import winreg
    except Exception:
        return False
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE
        ) as k:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
    except OSError:
        return False
    return is_enabled()


def disable():
    try:
        import winreg
    except Exception:
        return not is_enabled()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
    except FileNotFoundError:
        pass
    except OSError:
        pass
    return not is_enabled()


def apply_state(want):
    ok = enable() if want else disable()
    return ok and is_enabled() == bool(want)
