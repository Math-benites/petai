"""Tiny i18n for PETAI. English is the default; the language is auto-detected from the Windows UI language
and can be overridden from the menu (saved as "lang" in the config) or with the PETAI_LANG environment variable.

Each language lives in locales/<code>.py and defines:
    S            dict of UI strings (keys below; missing keys fall back to English)
    JOKES_DUO    Claude <-> Codex dialogues   [[(role, text, anim), ...], ...]
    JOKES_SOLO   the mascot talking to the user [[(text, anim), (text, anim)], ...]
    QUIPS        short random remarks
    MEET_QUIPS   greetings when the two mascots meet
"""
import importlib
import os

LANGS = [("en", "English"), ("pt", "Português"), ("es", "Español"), ("fr", "Français"),
         ("de", "Deutsch"), ("zh", "简体中文"), ("ja", "日本語"), ("ru", "Русский")]
CODES = [c for c, _ in LANGS]

_cur = "en"
_mods = {}


def _load(code):
    if code not in _mods:
        try:
            _mods[code] = importlib.import_module("locales." + code)
        except Exception:  # noqa: BLE001  (missing/broken locale: fall back to English)
            _mods[code] = None
    return _mods[code]


def detect():
    """Language code from PETAI_LANG or the Windows UI language; 'en' when unsure/unsupported."""
    env = (os.environ.get("PETAI_LANG") or "").lower()
    if env[:2] in CODES:
        return env[:2]
    name = ""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(85)
        if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
            name = buf.value
    except Exception:  # noqa: BLE001
        pass
    if not name:
        try:
            import locale
            name = locale.getdefaultlocale()[0] or ""
        except Exception:  # noqa: BLE001
            name = ""
    code = name.replace("_", "-").lower()[:2]
    return code if code in CODES else "en"


def set_lang(code):
    global _cur
    _cur = code if code in CODES else "en"
    _load("en")
    _load(_cur)
    return _cur


def lang():
    return _cur


def t(key, *args, **kw):
    """Translated string. Positional args fill %s/%d, keyword args fill %(name)s."""
    cur, en = _load(_cur), _load("en")
    s = (getattr(cur, "S", {}).get(key) if cur else None) or (getattr(en, "S", {}).get(key) if en else None) or key
    try:
        if kw:
            return s % kw
        if args:
            return s % args
    except (TypeError, ValueError, KeyError):
        pass
    return s


def _lst(name):
    cur, en = _load(_cur), _load("en")
    return (getattr(cur, name, None) if cur else None) or (getattr(en, name, None) if en else None) or []


def jokes_duo():
    return _lst("JOKES_DUO")


def jokes_solo():
    return _lst("JOKES_SOLO")


def quips():
    return _lst("QUIPS")


def meet_quips():
    return _lst("MEET_QUIPS")


set_lang("en")
