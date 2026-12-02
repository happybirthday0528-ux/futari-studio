"""二重起動の防止（自動起動と手動起動が重なると、文字が2回入ってしまうため）。"""
import os
import sys
import tempfile

_keep = None  # 起動している間、持ち続ける（手放すと「起動していない」扱いになる）


def already_running(name="andfort_push_to_talk"):
    """すでに同じアプリが動いていれば True。"""
    global _keep
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        _keep = kernel32.CreateMutexW(None, False, name)
        return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    import fcntl

    _keep = open(os.path.join(tempfile.gettempdir(), name + ".lock"), "w")
    try:
        fcntl.flock(_keep, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return False
    except OSError:
        return True
