"""UI language. Strings are written in place as tr("русский", "English"), evaluated at
call time, so switching the language only needs the widgets to repaint or rebuild."""
from __future__ import annotations

import locale
import os
import sys

LANGUAGES = {"en": "English", "ru": "Русский"}
_lang = "en"


def system_language() -> str:
    if sys.platform == "win32":
        try:
            import ctypes
            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "ru" if lang_id & 0x3FF == 0x19 else "en"      # LANG_RUSSIAN
        except (AttributeError, OSError):
            pass
    names = [os.environ.get(v, "") for v in ("LC_ALL", "LC_MESSAGES", "LANG")]
    try:
        names.append(locale.getlocale()[0] or "")
    except ValueError:
        pass
    name = next((n for n in names if n and n not in ("C", "POSIX")), "")
    return "ru" if name.lower().startswith(("ru", "russian")) else "en"


def set_language(code: str) -> str:
    """'' or an unknown code picks the system language. Returns the active code."""
    global _lang
    _lang = code if code in LANGUAGES else system_language()
    return _lang


def language() -> str:
    return _lang


def tr(ru: str, en: str) -> str:
    return ru if _lang == "ru" else en
