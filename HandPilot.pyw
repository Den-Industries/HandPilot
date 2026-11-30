"""Double-click launcher (no console window): starts HandPilot."""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)


def _report_crash() -> None:
    """Without a console a startup failure would be invisible: log it and tell the user."""
    import traceback
    text = traceback.format_exc()
    try:
        base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
        d = os.path.join(base, "HandPilot")
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "crash.log")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        if sys.platform == "win32":
            import ctypes
            try:
                from handpilot.config import Settings
                from handpilot.i18n import set_language, tr
                set_language(Settings.load().ui.language)
                head, more = tr("HandPilot не смог запуститься.", "HandPilot failed to start."), tr("Подробности", "Details")
            except Exception:
                head, more = "HandPilot failed to start.", "Details"
            ctypes.windll.user32.MessageBoxW(0, f"{head}\n\n{text[-700:]}\n\n{more}: {path}", "HandPilot", 0x10)
    except Exception:
        pass


try:
    from handpilot.__main__ import main
    code = main()
except SystemExit:
    raise
except BaseException:
    _report_crash()
    code = 1
sys.exit(code)
