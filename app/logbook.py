import time

_handle = None


def bind(handle):
    global _handle
    _handle = handle


def trace(msg):
    if _handle is None:
        return
    try:
        _handle.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
        _handle.flush()
    except Exception:
        pass
