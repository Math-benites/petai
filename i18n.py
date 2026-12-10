"""i18n minimo do PETAI: so portugues (locales/pt.py).

locales/pt.py define:
    S            dicionario de textos da interface
    JOKES_DUO    dialogos Claude <-> Codex   [[(papel, texto, animacao), ...], ...]
    JOKES_SOLO   o mascote falando com o usuario [[(texto, animacao), ...], ...]
    QUIPS        comentarios curtos aleatorios
    SQUAD_QUIPS  comentarios enquanto há subagentes ativos
    MEET_QUIPS   cumprimentos quando os dois mascotes se encontram
"""
import importlib

_mod = None


def _load():
    global _mod
    if _mod is None:
        _mod = importlib.import_module("locales.pt")
    return _mod


def detect():
    return "pt"


def lang():
    return "pt"


def set_lang(_code=None):
    _load()


def t(key, *args, **kw):
    """Texto traduzido. Argumentos posicionais preenchem %s/%d, nomeados preenchem %(nome)s."""
    s = getattr(_load(), "S", {}).get(key) or key
    try:
        if kw:
            return s % kw
        if args:
            return s % args
    except (TypeError, ValueError, KeyError):
        pass
    return s


def _lst(name):
    return getattr(_load(), name, None) or []


def jokes_duo():
    return _lst("JOKES_DUO")


def jokes_solo():
    return _lst("JOKES_SOLO")


def quips():
    return _lst("QUIPS")


def squad_quips():
    return _lst("SQUAD_QUIPS")


def meet_quips():
    return _lst("MEET_QUIPS")


set_lang()
